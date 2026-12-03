import hashlib
import hmac
import re
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models, transaction
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Address, ChannelIdentity, ConsumerSession, DeletionRequest, IdentityRequest


def error(code, status, message=None):
    return Response({"code": code, "message": message or code, "request_id": uuid.uuid4().hex}, status=status)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def address_data(address):
    return {"id": str(address.pk), "recipient": address.recipient, "phone": address.phone,
            "region_code": address.region_code, "detail": address.detail,
            "is_default": address.is_default, "version": address.version}


def validate_address(data, *, partial=False):
    allowed = {"recipient", "phone", "region_code", "detail", "is_default"}
    if not isinstance(data, dict) or set(data) - allowed or (not partial and set(data) != allowed):
        return None
    out = {}
    for field, limit in (("recipient", 100), ("region_code", 20), ("detail", 500)):
        if field in data:
            value = data[field]
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
                return None
            out[field] = value.strip()
    if "phone" in data:
        phone = data["phone"]
        if not isinstance(phone, str) or not re.fullmatch(r"1[3-9]\d{9}", phone.strip()):
            return None
        out["phone"] = "+86" + phone.strip()
    if "is_default" in data:
        if not isinstance(data["is_default"], bool):
            return None
        out["is_default"] = data["is_default"]
    return out


class ConsumerTokenAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        if not header.startswith("Bearer "):
            raise AuthenticationFailed("Invalid bearer token")
        token = header[7:]
        if len(token) != 64 or not re.fullmatch(r"[0-9a-f]{64}", token):
            raise AuthenticationFailed("Invalid bearer token")
        session = ConsumerSession.objects.select_related("user").filter(
            token_hash=digest(token), revoked_at__isnull=True, expires_at__gt=timezone.now(),
            user__is_active=True,
        ).first()
        if not session:
            raise AuthenticationFailed("Expired or invalid session")
        return session.user, session


class ConsumerView(APIView):
    authentication_classes = [ConsumerTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if response.status_code == 401:
            return error("AUTH_REQUIRED", 401)
        return response


class WechatSessionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if not isinstance(request.data, dict) or set(request.data) != {"code"} or not isinstance(request.data["code"], str):
            return error("INVALID_INPUT", 422)
        code = request.data["code"]
        key = request.headers.get("Idempotency-Key", "")
        if not 1 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            return error("INVALID_INPUT", 422)
        # Local adapter is deliberately unavailable outside development.
        if settings.APP_ENV != "development" or not code.startswith("local:") or not 1 <= len(code[6:]) <= 100:
            return error("IDENTITY_UNVERIFIED", 503)
        appid = "local-miniapp"
        openid = code[6:]
        subject = digest(appid + ":" + openid)
        request_digest = digest(code)
        token = hmac.new(settings.SECRET_KEY.encode(), f"consumer:{subject}:{key}".encode(), hashlib.sha256).hexdigest()
        with transaction.atomic():
            record, created = IdentityRequest.objects.select_for_update().get_or_create(
                subject=subject, operation="login", key=key,
                defaults={"digest": request_digest, "result_id": "pending"},
            )
            if record.digest != request_digest:
                return error("IDEMPOTENCY_CONFLICT", 409)
            identity = ChannelIdentity.objects.select_related("user").filter(
                channel="wechat", appid=appid, openid=openid).first()
            if identity is None:
                user, _ = get_user_model().objects.get_or_create(
                    username="wx_" + subject, defaults={"password": "!"})
                identity, _ = ChannelIdentity.objects.get_or_create(
                    channel="wechat", appid=appid, openid=openid, defaults={"user": user})
            user = identity.user
            if not user.is_active:
                return error("AUTH_REQUIRED", 401)
            expires_at = timezone.now() + timedelta(hours=24)
            session, _ = ConsumerSession.objects.get_or_create(
                token_hash=digest(token), defaults={"user": user, "expires_at": expires_at})
            if record.result_id == "pending":
                record.result_id = str(session.pk)
                record.save(update_fields=["result_id"])
        return Response({"data": {"access_token": token, "expires_at": session.expires_at.isoformat(),
                                  "user": {"id": str(user.pk), "status": "ACTIVE"}}, "request_id": uuid.uuid4().hex}, status=201)


class MeView(ConsumerView):
    def get(self, request):
        return Response({"data": {"id": str(request.user.pk), "status": "ACTIVE"}, "request_id": uuid.uuid4().hex})


class AddressListView(ConsumerView):
    def get(self, request):
        try:
            page = int(request.query_params.get("page", "1"))
            size = int(request.query_params.get("page_size", "20"))
        except ValueError:
            return error("INVALID_INPUT", 422)
        if not 1 <= page or not 1 <= size <= 100:
            return error("INVALID_INPUT", 422)
        rows = Address.objects.filter(user=request.user, deleted_at__isnull=True).order_by("-is_default", "id")
        start = (page - 1) * size
        chunk = list(rows[start:start + size + 1])
        return Response({"data": {"items": [address_data(a) for a in chunk[:size]],
                                  "page": page, "has_next": len(chunk) > size}, "request_id": uuid.uuid4().hex})

    def post(self, request):
        values = validate_address(request.data)
        key = request.headers.get("Idempotency-Key", "")
        if values is None or not 1 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            return error("INVALID_INPUT", 422)
        payload_digest = digest(repr(sorted(values.items())))
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            record = IdentityRequest.objects.select_for_update().filter(
                subject=str(user.pk), operation="address.create", key=key).first()
            if record:
                if record.digest != payload_digest:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                address = Address.objects.filter(pk=record.result_id, user=user).first()
                if address:
                    return Response({"data": address_data(address), "request_id": uuid.uuid4().hex}, status=201)
            if values["is_default"]:
                Address.objects.filter(user=user, deleted_at__isnull=True, is_default=True).update(is_default=False, version=models.F("version") + 1)
            address = Address.objects.create(user=user, **values)
            IdentityRequest.objects.create(subject=str(user.pk), operation="address.create", key=key,
                                           digest=payload_digest, result_id=str(address.pk))
        return Response({"data": address_data(address), "request_id": uuid.uuid4().hex}, status=201)


class AddressDetailView(ConsumerView):
    def get(self, request, id):
        address = Address.objects.filter(pk=id, user=request.user, deleted_at__isnull=True).first()
        return Response({"data": address_data(address), "request_id": uuid.uuid4().hex}) if address else error("NOT_FOUND", 404)

    def patch(self, request, id):
        if not isinstance(request.data, dict):
            return error("INVALID_INPUT", 422)
        data = dict(request.data)
        version = data.pop("version", None)
        values = validate_address(data, partial=True)
        if not isinstance(version, int) or values is None or not values:
            return error("INVALID_INPUT", 422)
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            address = Address.objects.select_for_update().filter(pk=id, user=user, deleted_at__isnull=True).first()
            if not address:
                return error("NOT_FOUND", 404)
            if address.version != version:
                return error("VERSION_CONFLICT", 409)
            if values.get("is_default"):
                Address.objects.filter(user=user, deleted_at__isnull=True, is_default=True).exclude(pk=id).update(is_default=False, version=models.F("version") + 1)
            for field, value in values.items():
                setattr(address, field, value)
            address.version += 1
            address.save()
        return Response({"data": address_data(address), "request_id": uuid.uuid4().hex})

    def delete(self, request, id):
        try:
            version = int(request.query_params.get("version", ""))
        except ValueError:
            return error("INVALID_INPUT", 422)
        key = request.headers.get("Idempotency-Key", "")
        if not 1 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            return error("INVALID_INPUT", 422)
        payload_digest = digest(f"{id}:{version}")
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            record = IdentityRequest.objects.select_for_update().filter(
                subject=str(user.pk), operation="address.delete", key=key).first()
            if record:
                return Response(status=204) if record.digest == payload_digest else error("IDEMPOTENCY_CONFLICT", 409)
            address = Address.objects.select_for_update().filter(pk=id, user=user, deleted_at__isnull=True).first()
            if not address:
                return error("NOT_FOUND", 404)
            if address.version != version:
                return error("VERSION_CONFLICT", 409)
            address.deleted_at = timezone.now()
            address.is_default = False
            address.version += 1
            address.save()
            IdentityRequest.objects.create(subject=str(user.pk), operation="address.delete", key=key,
                                           digest=payload_digest, result_id=str(address.pk))
        return Response(status=204)


class AddressDefaultView(ConsumerView):
    def put(self, request, id):
        if not isinstance(request.data, dict) or set(request.data) != {"version"} or not isinstance(request.data["version"], int):
            return error("INVALID_INPUT", 422)
        key = request.headers.get("Idempotency-Key", "")
        if not 1 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            return error("INVALID_INPUT", 422)
        payload_digest = digest(f"{id}:{request.data['version']}")
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            record = IdentityRequest.objects.select_for_update().filter(
                subject=str(user.pk), operation="address.default", key=key).first()
            if record:
                if record.digest != payload_digest:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                existing = Address.objects.filter(pk=record.result_id, user=user, deleted_at__isnull=True).first()
                return Response({"data": address_data(existing), "request_id": uuid.uuid4().hex}) if existing else error("NOT_FOUND", 404)
            address = Address.objects.select_for_update().filter(pk=id, user=user, deleted_at__isnull=True).first()
            if not address:
                return error("NOT_FOUND", 404)
            if address.version != request.data["version"]:
                return error("VERSION_CONFLICT", 409)
            Address.objects.filter(user=user, deleted_at__isnull=True, is_default=True).exclude(pk=id).update(is_default=False, version=models.F("version") + 1)
            address.is_default = True
            address.version += 1
            address.save()
            IdentityRequest.objects.create(subject=str(user.pk), operation="address.default", key=key,
                                           digest=payload_digest, result_id=str(address.pk))
        return Response({"data": address_data(address), "request_id": uuid.uuid4().hex})


def deletion_data(item):
    return {"id": str(item.pk), "status": item.status,
            "blocking_reasons": item.blocking_reasons, "next_action": item.next_action,
            "updated_at": item.updated_at.isoformat()}


class DeletionRequestView(ConsumerView):
    def post(self, request):
        if not isinstance(request.data, dict) or set(request.data) - {"reason"}:
            return error("INVALID_INPUT", 422)
        reason = request.data.get("reason", "")
        key = request.headers.get("Idempotency-Key", "")
        if not isinstance(reason, str) or len(reason) > 500 or not 1 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            return error("INVALID_INPUT", 422)
        payload_digest = digest(reason)
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            existing = IdentityRequest.objects.select_for_update().filter(
                subject=str(user.pk), operation="deletion.request", key=key).first()
            if existing:
                if existing.digest != payload_digest:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                item = DeletionRequest.objects.get(pk=existing.result_id, user=user)
                return Response({"data": deletion_data(item), "request_id": uuid.uuid4().hex}, status=202)
            if DeletionRequest.objects.filter(user=user, status__in=["RECEIVED", "PENDING_OBLIGATIONS"]).exists():
                return error("OPEN_REQUEST_EXISTS", 409)
            item = DeletionRequest.objects.create(
                user=user, request_key=key, reason=reason,
                status="PENDING_OBLIGATIONS", blocking_reasons=["OBLIGATION_CHECK_PENDING"],
                next_action="等待未结事项核验",
            )
            IdentityRequest.objects.create(subject=str(user.pk), operation="deletion.request", key=key,
                                           digest=payload_digest, result_id=str(item.pk))
        return Response({"data": deletion_data(item), "request_id": uuid.uuid4().hex}, status=202)


class DeletionRequestDetailView(ConsumerView):
    def get(self, request, id):
        item = DeletionRequest.objects.filter(pk=id, user=request.user).first()
        return Response({"data": deletion_data(item), "request_id": uuid.uuid4().hex}) if item else error("NOT_FOUND", 404)


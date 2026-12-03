"""Shared consumer phone authentication; local SMS is never exposed by HTTP."""
import hashlib
import hmac
import re
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .api import ConsumerTokenAuthentication, error
from .models import ConsumerSession, IdentityRequest, PhoneCode, PhoneIdentity


def secret_digest(value):
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def local_code(challenge_id):
    return f"{int(secret_digest(f'phone-code:{challenge_id}')[:12], 16) % 1000000:06d}"


def normalized(phone):
    if not isinstance(phone, str) or not re.fullmatch(r"1[3-9][0-9]{9}", phone):
        return None
    return "+86" + phone


def key_for(request):
    key = request.headers.get("Idempotency-Key", "")
    return key if 1 <= len(key) <= 128 and key.isascii() and key.isprintable() else None


def lock_phone(phone):
    # All code and credential mutations take the same transaction-scoped lock.
    if connection.vendor == "postgresql":
        number = int(secret_digest(phone)[:16], 16)
        if number >= 2**63:
            number -= 2**64
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [number])


def session_response(user, token, session):
    return Response({"data": {"access_token": token, "expires_at": session.expires_at.isoformat(),
                              "user": {"id": str(user.pk), "status": "ACTIVE"}},
                     "request_id": uuid.uuid4().hex}, status=201)


def create_session(user, subject, operation, key, request_hash):
    token = secret_digest(f"consumer-phone:{subject}:{operation}:{key}")
    record, _ = IdentityRequest.objects.select_for_update().get_or_create(
        subject=subject, operation=operation, key=key,
        defaults={"digest": request_hash, "result_id": "pending"})
    if record.digest != request_hash:
        return error("IDEMPOTENCY_CONFLICT", 409)
    if record.result_id != "pending":
        session = ConsumerSession.objects.filter(pk=record.result_id, user=user,
            revoked_at__isnull=True, expires_at__gt=timezone.now()).first()
        return session_response(user, token, session) if session else error("AUTH_REQUIRED", 401)
    session = ConsumerSession.objects.create(user=user, token_hash=hashlib.sha256(token.encode()).hexdigest(),
                                            expires_at=timezone.now() + timedelta(hours=24))
    record.result_id = str(session.pk)
    record.save(update_fields=["result_id"])
    return session_response(user, token, session)


class PhoneCodeView(APIView):
    authentication_classes = [ConsumerTokenAuthentication]
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        if not isinstance(data, dict) or set(data) != {"phone", "purpose"}:
            return error("INVALID_INPUT", 422)
        phone, purpose, key = normalized(data["phone"]), data["purpose"], key_for(request)
        if not phone or purpose not in ("LOGIN", "SET_PASSWORD") or not key:
            return error("INVALID_INPUT", 422)
        if purpose == "SET_PASSWORD":
            if not request.user or not request.user.is_authenticated or not PhoneIdentity.objects.filter(
                    user=request.user, normalized_phone=phone).exists():
                return error("AUTH_REQUIRED", 401)
        if settings.APP_ENV != "development":
            return error("SMS_UNAVAILABLE", 503)
        subject = secret_digest(phone)
        source = secret_digest(request.META.get("REMOTE_ADDR", ""))
        device = secret_digest(request.headers.get("X-Device-Id", ""))
        now = timezone.now()
        with transaction.atomic():
            lock_phone(phone)
            request_hash = secret_digest(f"send:{purpose}:{phone}")
            record = IdentityRequest.objects.filter(subject=subject, operation="phone_code", key=key).first()
            if record:
                if record.digest != request_hash:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                challenge = PhoneCode.objects.get(challenge_id=record.result_id)
                return Response({"data": {"retry_after_seconds": max(0, 60-int((now-challenge.created_at).total_seconds())),
                                          "expires_in_seconds": max(0, int((challenge.expires_at-now).total_seconds()))},
                                 "request_id": uuid.uuid4().hex}, status=202)
            recent = PhoneCode.objects.filter(created_at__gt=now-timedelta(minutes=10))
            if (recent.filter(phone_hash=subject, created_at__gt=now-timedelta(seconds=60)).exists()
                    or recent.filter(phone_hash=subject).count() >= 5
                    or recent.filter(source_hash=source).count() >= 20
                    or recent.filter(device_hash=device).count() >= 20):
                return error("RATE_LIMITED", 429)
            PhoneCode.objects.filter(phone_hash=subject, purpose=purpose,
                consumed_at__isnull=True).update(delivery_state="FAILED")
            challenge_id = uuid.uuid4()
            challenge = PhoneCode.objects.create(challenge_id=challenge_id, phone_hash=subject,
                purpose=purpose, code_hash=secret_digest(f"{challenge_id}:{local_code(challenge_id)}"),
                expires_at=now+timedelta(minutes=5), source_hash=source, device_hash=device,
                delivery_state="SENT")
            IdentityRequest.objects.create(subject=subject, operation="phone_code", key=key,
                digest=request_hash, result_id=str(challenge_id))
        return Response({"data": {"retry_after_seconds": 60, "expires_in_seconds": 300},
                         "request_id": uuid.uuid4().hex}, status=202)


def consume_code(phone, purpose, code):
    challenge = PhoneCode.objects.select_for_update().filter(phone_hash=secret_digest(phone),
        purpose=purpose, consumed_at__isnull=True).order_by("-created_at", "-id").first()
    if not challenge or challenge.delivery_state != "SENT" or challenge.expires_at <= timezone.now() or challenge.attempts >= 5:
        return False
    if not hmac.compare_digest(challenge.code_hash, secret_digest(f"{challenge.challenge_id}:{code}")):
        challenge.attempts += 1
        challenge.save(update_fields=["attempts"])
        return False
    challenge.consumed_at = timezone.now()
    challenge.save(update_fields=["consumed_at"])
    return True


class PhoneSessionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        if not isinstance(data, dict) or set(data) != {"phone", "code"}:
            return error("INVALID_INPUT", 422)
        phone, code, key = normalized(data["phone"]), data["code"], key_for(request)
        if not phone or not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code) or not key:
            return error("INVALID_INPUT", 422)
        subject = secret_digest(phone)
        request_hash = secret_digest(f"login-code:{phone}:{code}")
        with transaction.atomic():
            lock_phone(phone)
            record = IdentityRequest.objects.filter(subject=subject, operation="phone_login", key=key).first()
            if record:
                if record.digest != request_hash:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                identity = PhoneIdentity.objects.select_related("user").get(normalized_phone=phone)
                return create_session(identity.user, subject, "phone_login", key, request_hash)
            if not consume_code(phone, "LOGIN", code):
                return error("INVALID_CODE", 401)
            identity = PhoneIdentity.objects.select_related("user").filter(normalized_phone=phone).first()
            if identity is None:
                user = get_user_model().objects.create_user(username="phone_" + subject)
                identity = PhoneIdentity.objects.create(user=user, normalized_phone=phone)
            if not identity.user.is_active:
                return error("AUTH_REQUIRED", 401)
            return create_session(identity.user, subject, "phone_login", key, request_hash)


class PhonePasswordSessionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        if not isinstance(data, dict) or set(data) != {"phone", "password"}:
            return error("INVALID_INPUT", 422)
        phone, password, key = normalized(data["phone"]), data["password"], key_for(request)
        if not phone or not isinstance(password, str) or not 8 <= len(password) <= 128 or not key:
            return error("INVALID_INPUT", 422)
        subject = secret_digest(phone)
        source = secret_digest(request.META.get("REMOTE_ADDR", ""))
        now = timezone.now()
        request_hash = secret_digest(f"password-login:{phone}:{password}")
        with transaction.atomic():
            lock_phone(phone)
            record = IdentityRequest.objects.filter(subject=subject,
                operation="phone_password_login", key=key).first()
            if record and record.digest != request_hash:
                return error("IDEMPOTENCY_CONFLICT", 409)
            failures = PhoneCode.objects.filter(purpose="PASSWORD_FAILURE", created_at__gt=now-timedelta(minutes=10))
            if failures.filter(phone_hash=subject).count() >= 5 or failures.filter(source_hash=source).count() >= 20:
                return error("RATE_LIMITED", 429)
            identity = PhoneIdentity.objects.select_related("user").filter(normalized_phone=phone).first()
            if not identity or not identity.password_hash or not identity.user.is_active or not check_password(password, identity.password_hash):
                PhoneCode.objects.create(challenge_id=uuid.uuid4(), phone_hash=subject, purpose="PASSWORD_FAILURE",
                    code_hash="", expires_at=now+timedelta(minutes=10), source_hash=source,
                    device_hash=secret_digest(""), delivery_state="FAILED")
                return error("INVALID_CREDENTIALS", 401)
            return create_session(identity.user, subject, "phone_password_login", key, request_hash)


class PhonePasswordView(APIView):
    authentication_classes = [ConsumerTokenAuthentication]
    permission_classes = [AllowAny]

    def put(self, request):
        if not request.user or not request.user.is_authenticated:
            return error("AUTH_REQUIRED", 401)
        data = request.data
        if not isinstance(data, dict) or set(data) != {"code", "password"}:
            return error("INVALID_INPUT", 422)
        code, password, key = data["code"], data["password"], key_for(request)
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code) or not isinstance(password, str) or not 8 <= len(password) <= 128 or not key:
            return error("INVALID_INPUT", 422)
        identity = PhoneIdentity.objects.filter(user=request.user).first()
        if not identity:
            return error("AUTH_REQUIRED", 401)
        subject = secret_digest(identity.normalized_phone)
        request_hash = secret_digest(f"password-set:{identity.normalized_phone}:{code}:{password}")
        with transaction.atomic():
            lock_phone(identity.normalized_phone)
            record = IdentityRequest.objects.filter(subject=subject, operation="password_set", key=key).first()
            if record:
                return Response(status=204) if record.digest == request_hash else error("IDEMPOTENCY_CONFLICT", 409)
            if not consume_code(identity.normalized_phone, "SET_PASSWORD", code):
                return error("INVALID_CODE", 401)
            identity.password_hash = make_password(password)
            identity.save(update_fields=["password_hash"])
            ConsumerSession.objects.filter(user=request.user, revoked_at__isnull=True).exclude(
                pk=request.auth.pk).update(revoked_at=timezone.now())
            IdentityRequest.objects.create(subject=subject, operation="password_set", key=key,
                digest=request_hash, result_id=str(identity.pk))
        return Response(status=204)


class PhoneSessionRevokeView(APIView):
    authentication_classes = [ConsumerTokenAuthentication]
    permission_classes = [AllowAny]

    def post(self, request):
        if not request.user or not request.user.is_authenticated or not request.auth:
            return error("AUTH_REQUIRED", 401)
        with transaction.atomic():
            ConsumerSession.objects.select_for_update().filter(pk=request.auth.pk,
                revoked_at__isnull=True).update(revoked_at=timezone.now())
        return Response(status=204)

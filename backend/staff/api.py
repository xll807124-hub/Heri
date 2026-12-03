import hashlib
import hmac
import json
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from foundation.models import AuditEntry, EmployeeGrant
from foundation.permissions import check_employee_permission
from identity.api import digest, error

from .models import LoginThrottle, StaffRequest, StaffSession


DUMMY_PASSWORD = make_password("staff-no-such-account")


def valid_key(request):
    key = request.headers.get("Idempotency-Key", "")
    return key if 1 <= len(key) <= 128 and key.isascii() and key.isprintable() else None


class StaffTokenAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        if not header.startswith("Bearer ") or len(header[7:]) != 64:
            raise AuthenticationFailed("Invalid staff bearer")
        session = StaffSession.objects.select_related("employee").filter(
            token_hash=digest(header[7:]), revoked_at__isnull=True, expires_at__gt=timezone.now(),
            employee__is_active=True, employee__is_staff=True,
        ).first()
        if not session or session.credential_hash != digest(session.employee.password):
            raise AuthenticationFailed("Expired staff session")
        return session.employee, session


class StaffView(APIView):
    authentication_classes = [StaffTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        return error("AUTH_REQUIRED", 401) if response.status_code == 401 else response


class StaffSessionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if not isinstance(request.data, dict) or set(request.data) != {"account", "password"}:
            return error("INVALID_INPUT", 422)
        account, password = request.data["account"], request.data["password"]
        key = valid_key(request)
        if not isinstance(account, str) or not isinstance(password, str) or not 1 <= len(account) <= 150 or not 1 <= len(password) <= 1024 or not key:
            return error("INVALID_INPUT", 422)
        account_hash = digest(account.casefold())
        now = timezone.now()
        with transaction.atomic():
            throttle, _ = LoginThrottle.objects.select_for_update().get_or_create(
                account_hash=account_hash, defaults={"window_started_at": now})
            if throttle.locked_until and throttle.locked_until > now:
                return error("RATE_LIMITED", 429)
            employee = get_user_model().objects.filter(username=account, is_staff=True, is_active=True).first()
            accepted = check_password(password, employee.password if employee else DUMMY_PASSWORD)
            if not employee or not accepted:
                if now - throttle.window_started_at > timedelta(minutes=15):
                    throttle.failures = 0
                    throttle.window_started_at = now
                throttle.failures += 1
                if throttle.failures >= 5:
                    throttle.locked_until = now + timedelta(minutes=15)
                throttle.save()
                return error("INVALID_CREDENTIALS", 401, "账号或密码错误")
            throttle.failures = 0
            throttle.locked_until = None
            throttle.window_started_at = now
            throttle.save()
            token = hmac.new(settings.SECRET_KEY.encode(),
                             f"staff:{employee.pk}:{digest(employee.password)}:{key}".encode(),
                             hashlib.sha256).hexdigest()
            session, _ = StaffSession.objects.get_or_create(
                token_hash=digest(token), defaults={"employee": employee,
                                                   "credential_hash": digest(employee.password),
                                                   "expires_at": now + timedelta(hours=8)})
        return Response({"data": {"access_token": token, "expires_at": session.expires_at.isoformat(),
                                  "employee": {"id": str(employee.pk)}}, "request_id": uuid.uuid4().hex}, status=201)


class StaffMeView(StaffView):
    def get(self, request):
        grants = EmployeeGrant.objects.filter(employee=request.user, active=True).order_by("id")
        return Response({"data": {"id": str(request.user.pk), "permissions": [
            {"id": str(g.pk), "code": g.permission_code, "resource_type": g.resource_type,
             "resource_id": g.resource_id, "active": g.active, "version": g.version} for g in grants
        ]}, "request_id": uuid.uuid4().hex})


class StaffGrantView(StaffView):
    def put(self, request, id):
        if not isinstance(request.data, dict) or set(request.data) != {"active", "version"}:
            return error("INVALID_INPUT", 422)
        active, version = request.data["active"], request.data["version"]
        key = valid_key(request)
        if not isinstance(active, bool) or type(version) is not int or version < 1 or not key:
            return error("INVALID_INPUT", 422)
        payload_digest = digest(f"{id}:{active}:{version}")
        with transaction.atomic():
            permission_version = check_employee_permission(request.user, "staff.grant.manage", "employee_grant", str(id))
            if permission_version is None:
                return error("PERMISSION_DENIED", 403)
            existing = StaffRequest.objects.select_for_update().filter(
                employee=request.user, operation="grant.update", key=key).first()
            if existing:
                if existing.digest != payload_digest:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                grant = EmployeeGrant.objects.filter(pk=existing.result_id).first()
                if grant:
                    return Response({"data": grant_data(grant), "request_id": uuid.uuid4().hex})
            grant = EmployeeGrant.objects.select_for_update().filter(pk=id).first()
            if not grant:
                return error("NOT_FOUND", 404)
            if grant.version != version:
                return error("VERSION_CONFLICT", 409)
            grant.active = active
            grant.version += 1
            grant.save(update_fields=["active", "version", "updated_at"])
            StaffRequest.objects.create(employee=request.user, operation="grant.update", key=key,
                                        digest=payload_digest, result_id=str(grant.pk))
            AuditEntry.objects.create(actor_type="employee", actor_id=str(request.user.pk),
                                      action="staff.grant.update", resource_type="employee_grant",
                                      resource_id=str(grant.pk), authorization_version=permission_version,
                                      decision="allow", reason_code=None, created_at=timezone.now())
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO transaction_outbox
                    (event_id,source_module,source_id,source_version,event_type,business_key,payload)
                    VALUES (%s,'staff',%s,%s,'staff.grant.changed',%s,%s::jsonb)""",
                    [str(uuid.uuid4()), str(grant.pk), grant.version,
                     f"grant:{grant.pk}:{grant.version}", json.dumps({"active": grant.active})])
        return Response({"data": grant_data(grant), "request_id": uuid.uuid4().hex})


def grant_data(grant):
    return {"id": str(grant.pk), "code": grant.permission_code,
            "resource_type": grant.resource_type, "resource_id": grant.resource_id,
            "active": grant.active, "version": grant.version}


class StaffAuditView(StaffView):
    def get(self, request):
        try:
            page = int(request.query_params.get("page", "1"))
            size = int(request.query_params.get("page_size", "20"))
        except ValueError:
            return error("INVALID_INPUT", 422)
        if page < 1 or not 1 <= size <= 100:
            return error("INVALID_INPUT", 422)
        if any(len(request.query_params.get(name, "")) > 100 for name in ("actor_id", "action")):
            return error("INVALID_INPUT", 422)
        with transaction.atomic():
            if check_employee_permission(request.user, "audit.read", "audit", "*") is None:
                return error("PERMISSION_DENIED", 403)
            rows = AuditEntry.objects.order_by("-id")
            if "actor_id" in request.query_params:
                rows = rows.filter(actor_id=request.query_params["actor_id"])
            if "action" in request.query_params:
                rows = rows.filter(action=request.query_params["action"])
            start = (page - 1) * size
            chunk = list(rows[start:start + size + 1])
            result = [{"id": str(row.pk), "actor_type": row.actor_type,
                       "actor_id": row.actor_id, "action": row.action,
                       "decision": row.decision, "created_at": row.created_at.isoformat()} for row in chunk[:size]]
        return Response({"data": {"items": result, "page": page,
                                  "has_next": len(chunk) > size}, "request_id": uuid.uuid4().hex})


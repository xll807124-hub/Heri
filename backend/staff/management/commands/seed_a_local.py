import json
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from foundation.models import EmployeeGrant


class Command(BaseCommand):
    help = "Create isolated A-slice local test accounts and scoped grants."

    def handle(self, *args, **options):
        if settings.APP_ENV != "development":
            raise CommandError("seed_a_local is only available in development")
        users = get_user_model()
        if users.objects.filter(username__in=["a_admin", "a_auditor"]).exists():
            raise CommandError("A test accounts already exist; refusing to overwrite passwords or grants")

        password_admin = secrets.token_urlsafe(24)
        password_auditor = secrets.token_urlsafe(24)
        target = Path(settings.BASE_DIR) / ".local" / "a-test-accounts.json"
        target.parent.mkdir(mode=0o700, exist_ok=True)
        payload = {
            "environment": "development-only",
            "base_url": "http://127.0.0.1:8080/api/v1",
            "staff": {
                "admin": {"account": "a_admin", "password": password_admin},
                "auditor": {"account": "a_auditor", "password": password_auditor},
            },
            "consumer": {"wechat_code": "local:a-consumer", "note": "Development adapter; no consumer password"},
        }
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise CommandError("Credentials file already exists; refusing to overwrite it") from exc
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
            with transaction.atomic():
                admin = users.objects.create_user("a_admin", password=password_admin, is_staff=True)
                auditor = users.objects.create_user("a_auditor", password=password_auditor, is_staff=True)
                for employee, code, resource_type in (
                    (admin, "staff.grant.manage", "employee_grant"),
                    (admin, "audit.read", "audit"),
                    (auditor, "audit.read", "audit"),
                ):
                    EmployeeGrant.objects.create(employee=employee, permission_code=code,
                                                 resource_type=resource_type, resource_id="*")
        except Exception:
            target.unlink(missing_ok=True)
            raise
        self.stdout.write(f"A local fixture created; credentials: {target}")

import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from foundation.models import EmployeeGrant


class Command(BaseCommand):
    help = "Create the first local development staff administrator from environment variables."

    def handle(self, *args, **options):
        if settings.APP_ENV != "development":
            raise CommandError("bootstrap_staff is only available in development")
        account = os.getenv("STAFF_BOOTSTRAP_ACCOUNT", "")
        password = os.getenv("STAFF_BOOTSTRAP_PASSWORD", "")
        if not 1 <= len(account) <= 150 or len(password) < 12:
            raise CommandError("Set STAFF_BOOTSTRAP_ACCOUNT and a password of at least 12 characters")
        with transaction.atomic():
            if get_user_model().objects.filter(username=account).exists():
                raise CommandError("staff account already exists; use a controlled password reset")
            employee = get_user_model().objects.create_user(
                username=account, password=password, is_staff=True)
            for code in ("staff.grant.manage", "audit.read"):
                EmployeeGrant.objects.create(
                    employee=employee, permission_code=code,
                    resource_type="employee_grant" if code == "staff.grant.manage" else "audit",
                    resource_id="*",
                )
        self.stdout.write("Local development staff administrator created")

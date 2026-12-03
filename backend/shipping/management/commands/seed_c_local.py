"""One-time development fixture for C pickup management views."""
import json
import os
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.public import sku_exists
from shipping.operations import save_point


class Command(BaseCommand):
    help = "Create one active and one inactive local pickup point for a B fixture SKU."

    def handle(self, *args, **options):
        if settings.APP_ENV != "development":
            raise CommandError("seed_c_local is development-only")
        source = Path(settings.BASE_DIR) / ".local" / "b-test-account.json"
        if not source.exists():
            raise CommandError("B local fixture is required first")
        fixture = json.loads(source.read_text(encoding="utf-8"))
        sku_id = str(fixture["sku_id"])
        if not sku_exists(sku_id):
            raise CommandError("B fixture SKU no longer exists")
        user = get_user_model().objects.get(username=fixture["account"], is_staff=True, is_active=True)
        target = Path(settings.BASE_DIR) / ".local" / "c-test-fixture.json"
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise CommandError("C fixture already exists; refusing to duplicate") from exc
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream, transaction.atomic():
                hours = {str(day): [["09:00", "18:00"]] for day in range(7)}
                base = {"hours": hours, "contact": "本地联调", "eligible_sku_ids": [sku_id]}
                active = save_point(user, {**base, "address": "本地联调自提点 A", "active": True})
                inactive = save_point(user, {**base, "address": "本地联调停用点 B", "active": False})
                if not active or not inactive:
                    raise CommandError("C fixture employee lacks pickup write grant")
                json.dump({"environment": "development-only", "sku_id": sku_id,
                           "active_point_id": active.pk, "inactive_point_id": inactive.pk}, stream,
                          ensure_ascii=False, indent=2)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        self.stdout.write(f"C local fixture created; IDs: {target}")

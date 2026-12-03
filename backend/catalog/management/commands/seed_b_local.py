"""One-time development fixture for B catalog and downstream C page checks."""
import json
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from foundation.models import EmployeeGrant
from inventory.operations import receive, availability
from shipping.operations import has_common_delivery_region, save_template
from catalog.api import _event
from catalog.models import Category, Product, Sku, SkuPriceVersion


class Command(BaseCommand):
    help = "Create one controlled local B employee and a published product fixture."

    def handle(self, *args, **options):
        if settings.APP_ENV != "development":
            raise CommandError("seed_b_local is development-only")
        if get_user_model().objects.filter(username="b_editor_local").exists():
            raise CommandError("B fixture account already exists; refusing to overwrite")
        target = Path(settings.BASE_DIR) / ".local" / "b-test-account.json"
        target.parent.mkdir(mode=0o700, exist_ok=True)
        password = secrets.token_urlsafe(24)
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise CommandError("B credential file already exists; refusing to overwrite") from exc
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream, transaction.atomic():
                user = get_user_model().objects.create_user("b_editor_local", password=password, is_staff=True)
                for code in ("catalog.read", "catalog.write", "catalog.cost.read", "catalog.cost.write",
                             "catalog.qualification.read", "content.read", "content.write", "inventory.read",
                             "inventory.write", "shipping.config.read", "shipping.config.write",
                             "pickup.config.read", "pickup.config.write"):
                    EmployeeGrant.objects.create(employee=user, permission_code=code, resource_type="*", resource_id="*")
                category = Category.objects.create(title="本地演示分类", slug="local-demo-category", visible=True)
                product = Product.objects.create(category=category, title="本地演示商品", images=["https://images.example.test/local-demo.jpg"],
                                                 description="仅供本地联调", after_sale_summary="本地联调示例")
                sku = Sku.objects.create(product=product, sku_code="LOCAL-DEMO-1", spec="标准", price_fen=1000, cost_fen=500)
                SkuPriceVersion.objects.create(sku=sku, version=1, price_fen=1000, cost_fen=500)
                second_sku = Sku.objects.create(product=product, sku_code="LOCAL-DEMO-2", spec="加量", price_fen=1500, cost_fen=700)
                SkuPriceVersion.objects.create(sku=second_sku, version=1, price_fen=1500, cost_fen=700)
                receive(str(sku.pk), 5, f"seed-b-local:{sku.pk}", 0, user)
                template = save_template(user, {"regions": ["110000"], "base_fen": 500,
                                                "free_threshold_fen": 5000, "eligible_sku_ids": [str(sku.pk), str(second_sku.pk)]})
                if availability(str(sku.pk))["available"] < 1 or not has_common_delivery_region([str(sku.pk), str(second_sku.pk)]):
                    raise CommandError("B fixture cannot satisfy publish prerequisites")
                product.status = "PUBLISHED"
                product.published_at = timezone.now()
                product.version = 2
                product.save(update_fields=["status", "published_at", "version"])
                _event("product", product.pk, product.version)
                json.dump({"environment": "development-only", "base_url": "http://127.0.0.1:8080/api/v1",
                           "account": user.username, "password": password, "category_id": category.pk,
                           "product_id": product.pk, "sku_id": sku.pk, "second_sku_id": second_sku.pk,
                           "template_id": template.pk,
                           "region_code": "110000"}, stream, ensure_ascii=False, indent=2)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        self.stdout.write(f"B local fixture created; credentials and IDs: {target}")

"""Idempotent development-only storefront display fixtures."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.api import _event
from catalog.models import Category, HomeConfig, Product, Sku, SkuPriceVersion
from inventory.operations import receive
from shipping.operations import save_template


SHOWCASE = (
    ("静物陶瓷花器", "vase", "釉面与自然曲线，让一束花成为空间的呼吸。", 16800),
    ("暮光桌灯", "lamp", "柔和的光线，为夜晚留一处安静角落。", 32900),
    ("弧线休闲椅", "chair", "克制的轮廓与温暖材质，让坐下成为一种享受。", 89900),
)


class Command(BaseCommand):
    help = "Seed three visual showcase products into the local development database."

    def handle(self, *args, **options):
        if settings.APP_ENV != "development":
            raise CommandError("Development only")
        employee = get_user_model().objects.filter(username="b_editor_local", is_staff=True).first()
        if employee is None:
            raise CommandError("Run seed_b_local first; controlled editor is missing")
        with transaction.atomic():
            category, _ = Category.objects.get_or_create(slug="showcase-home", parent=None, defaults={
                "title": "居家美学", "visible": True, "sort_order": 10})
            ids, sku_ids = [], []
            for title, slug, description, price in SHOWCASE:
                image = f"https://images.example.test/showcase-{slug}.jpg"
                product, created = Product.objects.get_or_create(
                    category=category, title=title,
                    defaults={"images": [image], "description": description,
                              "after_sale_summary": "具体售后规则以正式订单政策为准。",
                              "status": "PUBLISHED", "published_at": timezone.now(), "version": 2})
                sku, sku_created = Sku.objects.get_or_create(sku_code=f"SHOWCASE-{slug.upper()}", defaults={
                    "product": product, "spec": "经典款", "price_fen": price,
                    "cost_fen": price // 2, "image_url": image})
                if sku.product_id != product.pk:
                    raise CommandError("Showcase SKU belongs to another product")
                if sku_created:
                    SkuPriceVersion.objects.create(sku=sku, version=1, price_fen=price, cost_fen=price // 2)
                    receive(str(sku.pk), 12, f"showcase-seed:{sku.pk}", 0, employee)
                if created:
                    _event("product", product.pk, product.version)
                ids.append(product.pk); sku_ids.append(str(sku.pk))
            if not HomeConfig.objects.filter(pk=1, featured_product_ids__contains=ids).exists():
                home, _ = HomeConfig.objects.get_or_create(pk=1)
                home.featured_product_ids = ids
                home.version += 1
                home.save(update_fields=["featured_product_ids", "version"])
                _event("home", home.pk, home.version)
            if not Product.objects.filter(pk=ids[0], status="PUBLISHED").exists():
                raise CommandError("Showcase product is not published")
            if not __import__("shipping.models", fromlist=["ShippingTemplate"]).ShippingTemplate.objects.filter(
                    regions__contains=["310000"], eligible_sku_ids__contains=sku_ids).exists():
                save_template(employee, {"regions": ["310000"], "base_fen": 900,
                                         "free_threshold_fen": 50000, "eligible_sku_ids": sku_ids})
        self.stdout.write(self.style.SUCCESS("Storefront showcase fixtures ready: 3 products"))

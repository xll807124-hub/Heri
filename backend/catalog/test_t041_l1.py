"""Independent B L1 cases for ordering and home visibility boundaries."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Category, HomeConfig, Product, Sku


class T041IndependentL1(TestCase):
    def setUp(self):
        self.client = APIClient()
        category = Category.objects.create(slug="t041", title="T041", visible=True)
        now = timezone.now()
        self.old = Product.objects.create(
            category=category, title="T041 old", images=["https://images.example.test/old.jpg"],
            description="", after_sale_summary="", status="PUBLISHED", published_at=now - timedelta(days=2),
        )
        self.new = Product.objects.create(
            category=category, title="T041 new", images=["https://images.example.test/new.jpg"],
            description="", after_sale_summary="", status="PUBLISHED", published_at=now - timedelta(days=1),
        )
        Sku.objects.create(product=self.old, sku_code="T041-OLD", spec="one", price_fen=2000, cost_fen=100)
        Sku.objects.create(product=self.new, sku_code="T041-NEW", spec="one", price_fen=1000, cost_fen=100)

    def test_order_and_page_with_two_distinct_products(self):
        expected = {
            "price_asc": [self.new.pk, self.old.pk],
            "price_desc": [self.old.pk, self.new.pk],
            "newest": [self.new.pk, self.old.pk],
        }
        for sort, ids in expected.items():
            response = self.client.get("/api/v1/products", {"sort": sort, "q": "T041"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual([int(x["id"]) for x in response.data["data"]["items"]], ids)
            page = self.client.get("/api/v1/products", {"sort": sort, "q": "T041", "page_size": 1})
            self.assertEqual(int(page.data["data"]["items"][0]["id"]), ids[0])
            self.assertTrue(page.data["data"]["has_next"])

    def test_home_future_expired_and_unpublished_targets(self):
        now = timezone.now()
        def banner(product, start, end):
            return {"image_url": "https://images.example.test/banner.jpg", "target_type": "product",
                    "target_id": product.pk, "starts_at": start.isoformat(), "ends_at": end.isoformat()}
        HomeConfig.objects.create(
            pk=1, version=1, featured_product_ids=[self.old.pk, self.new.pk],
            banners=[
                banner(self.old, now - timedelta(days=1), now + timedelta(days=1)),
                banner(self.new, now + timedelta(days=1), now + timedelta(days=2)),
                banner(self.new, now - timedelta(days=2), now - timedelta(days=1)),
            ],
        )
        data = self.client.get("/api/v1/home").data["data"]
        self.assertEqual(len(data["banners"]), 1)
        self.assertEqual(len(data["featured_products"]), 2)
        self.old.status = "UNPUBLISHED"
        self.old.save(update_fields=["status"])
        data = self.client.get("/api/v1/home").data["data"]
        self.assertEqual(data["banners"], [])
        self.assertEqual([int(x["id"]) for x in data["featured_products"]], [self.new.pk])

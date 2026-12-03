from concurrent.futures import ThreadPoolExecutor
from threading import Event

from django.db import close_old_connections, connections, transaction
from django.test import TestCase, TransactionTestCase

from .models import Category, Product, Sku
from .public import sku_trade_snapshot


class SkuTradeSnapshotTests(TestCase):
    def setUp(self):
        category = Category.objects.create(slug="snapshot", title="Snapshot")
        self.product = Product.objects.create(category=category, title="商品", status="PUBLISHED")
        self.sku = Sku.objects.create(product=self.product, sku_code="SNAPSHOT", spec="盒",
                                      price_fen=100, cost_fen=10)

    def test_published_price_version_and_unavailable_reasons(self):
        key = self.sku.pk
        with self.assertNumQueries(1):
            initial = sku_trade_snapshot(key)
        self.assertEqual(initial, {
            "sku_id": str(key), "price_fen": 100, "price_version": 1,
            "sku_active": True, "product_status": "PUBLISHED", "orderable": True, "reason": None,
        })
        self.sku.price_fen = 200
        self.sku.price_version = 2
        self.sku.save(update_fields=["price_fen", "price_version"])
        repriced = sku_trade_snapshot(key)
        self.assertEqual((repriced["price_fen"], repriced["price_version"]), (200, 2))
        self.product.status = "UNPUBLISHED"
        self.product.save(update_fields=["status"])
        hidden = sku_trade_snapshot(key)
        self.assertEqual(hidden["reason"], "PRODUCT_NOT_PUBLISHED")
        self.assertIsNone(hidden["price_fen"])
        self.product.status = "PUBLISHED"
        self.product.save(update_fields=["status"])
        self.sku.active = False
        self.sku.save(update_fields=["active"])
        self.assertEqual(sku_trade_snapshot(key)["reason"], "SKU_INACTIVE")
        self.assertIsNone(sku_trade_snapshot(key)["price_version"])
        self.assertEqual(sku_trade_snapshot("bad")["reason"], "INVALID_SKU_ID")
        self.assertEqual(sku_trade_snapshot(999999)["reason"], "SKU_NOT_FOUND")


class SkuTradeSnapshotConcurrencyTests(TransactionTestCase):
    def test_price_and_version_are_from_one_committed_snapshot(self):
        category = Category.objects.create(slug="snapshot-concurrent", title="Snapshot")
        product = Product.objects.create(category=category, title="商品", status="PUBLISHED")
        sku = Sku.objects.create(product=product, sku_code="SNAPSHOT-CONCURRENT", spec="盒",
                                 price_fen=100, cost_fen=10)
        ready = Event()

        def writer():
            close_old_connections()
            try:
                ready.wait(timeout=5)
                for version in range(2, 22):
                    with transaction.atomic():
                        Sku.objects.filter(pk=sku.pk).update(price_fen=version * 100, price_version=version)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(writer)
            ready.set()
            for _ in range(100):
                snapshot = sku_trade_snapshot(sku.pk)
                self.assertEqual(snapshot["price_fen"], snapshot["price_version"] * 100)
            future.result(timeout=10)
        self.assertEqual(sku_trade_snapshot(sku.pk)["price_version"], 21)

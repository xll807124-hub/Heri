from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from foundation.models import EmployeeGrant
from inventory.operations import receive
from shipping.models import DeliveryRegion, ShippingTemplate
from .models import Category, Product, Sku, SkuPriceVersion
from django.utils import timezone
from datetime import timedelta


class CatalogApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("catalog-editor", password="test-password", is_staff=True)
        EmployeeGrant.objects.create(employee=self.user, permission_code="catalog.write", resource_type="*", resource_id="*")
        EmployeeGrant.objects.create(employee=self.user, permission_code="catalog.cost.write", resource_type="*", resource_id="*")
        EmployeeGrant.objects.create(employee=self.user, permission_code="inventory.write", resource_type="sku", resource_id="*")
        self.client = APIClient()
        token = self.client.post("/api/v1/staff/sessions", {"account": "catalog-editor", "password": "test-password"}, format="json", HTTP_IDEMPOTENCY_KEY="login").data["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)

    def post(self, path, data, key):
        return self.client.post(path, data, format="json", HTTP_IDEMPOTENCY_KEY=key)

    def patch(self, path, data, key):
        return self.client.patch(path, data, format="json", HTTP_IDEMPOTENCY_KEY=key)

    def test_t040_search_home_replay_and_revoke(self):
        category = Category.objects.create(title="饮品", slug="drink", visible=True)
        product = Product.objects.create(category=category, title="绿茶", images=["https://images.example.test/tea.jpg"], description="清香", after_sale_summary="联系运营", status="PUBLISHED", published_at=timezone.now())
        Sku.objects.create(product=product, sku_code="GREEN", spec="盒", price_fen=1000, cost_fen=100)
        self.assertEqual(self.client.get("/api/v1/products", {"q": "绿", "page_size": 1}).data["data"]["items"][0]["title"], "绿茶")
        self.assertEqual(self.client.get("/api/v1/products", {"page_size": 101}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/home").data["data"]["config_version"], 0)
        self.assertEqual(self.client.get("/api/v1/staff/home").status_code, 403)
        payload = {"version": 0, "banners": [{"image_url": "https://images.example.test/tea.jpg", "target_type": "product", "target_id": product.pk, "starts_at": (timezone.now() - timedelta(days=1)).isoformat(), "ends_at": (timezone.now() + timedelta(days=1)).isoformat()}], "featured_product_ids": [product.pk]}
        self.assertEqual(self.client.put("/api/v1/staff/home", payload, format="json", HTTP_IDEMPOTENCY_KEY="home").status_code, 403)
        EmployeeGrant.objects.create(employee=self.user, permission_code="content.write", resource_type="*", resource_id="*")
        EmployeeGrant.objects.create(employee=self.user, permission_code="content.read", resource_type="*", resource_id="*")
        self.assertEqual(self.client.put("/api/v1/staff/home", {**payload, "banners": [{**payload["banners"][0], "starts_at": "bad"}]}, format="json", HTTP_IDEMPOTENCY_KEY="invalid").status_code, 422)
        self.assertEqual(self.client.put("/api/v1/staff/home", payload, format="json", HTTP_IDEMPOTENCY_KEY="home").status_code, 200)
        self.assertEqual(self.client.put("/api/v1/staff/home", payload, format="json", HTTP_IDEMPOTENCY_KEY="home").data["data"]["config_version"], 1)
        self.assertEqual(self.client.put("/api/v1/staff/home", {**payload, "featured_product_ids": []}, format="json", HTTP_IDEMPOTENCY_KEY="home").status_code, 409)
        self.assertEqual(len(self.client.get("/api/v1/home").data["data"]["banners"]), 1)
        EmployeeGrant.objects.filter(employee=self.user, permission_code="content.write").update(active=False)
        self.assertEqual(self.client.put("/api/v1/staff/home", payload, format="json", HTTP_IDEMPOTENCY_KEY="home").status_code, 403)
        product.status = "UNPUBLISHED"
        product.save()
        self.assertEqual(self.client.get("/api/v1/products").data["data"]["items"], [])
        self.assertEqual(self.client.get("/api/v1/home").data["data"]["banners"], [])
        raw = self.client.get("/api/v1/staff/home")
        self.assertEqual(raw.status_code, 200)
        self.assertEqual(raw.data["data"]["config_version"], 1)
        self.assertEqual(len(raw.data["data"]["banners"]), 1)
        EmployeeGrant.objects.filter(employee=self.user, permission_code="content.read").update(active=False)
        self.assertEqual(self.client.get("/api/v1/staff/home").status_code, 403)

    def test_staff_catalog_reads_drafts_and_masks_sensitive_fields(self):
        category = Category.objects.create(title="草稿类", slug="draft", visible=False)
        product = Product.objects.create(category=category, title="草稿", images=[], description="内部说明", after_sale_summary="联系运营", qualification_refs=["secret-ref"])
        Sku.objects.create(product=product, sku_code="DRAFT-1", spec="盒", price_fen=1000, cost_fen=500)
        self.assertEqual(self.client.get("/api/v1/staff/products").status_code, 403)
        EmployeeGrant.objects.create(employee=self.user, permission_code="catalog.read", resource_type="*", resource_id="*")
        listed = self.client.get("/api/v1/staff/products")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["data"]["items"][0]["status"], "DRAFT")
        self.assertEqual(self.client.get("/api/v1/staff/products", {"page_size": 101}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/staff/categories").data["data"]["items"][0]["version"], 1)
        detail = self.client.get(f"/api/v1/staff/products/{product.pk}").data["data"]
        self.assertEqual(detail["skus"][0]["price_fen"], 1000)
        self.assertNotIn("cost_fen", detail["skus"][0])
        self.assertNotIn("qualification_refs", detail)
        EmployeeGrant.objects.create(employee=self.user, permission_code="catalog.cost.read", resource_type="*", resource_id="*")
        EmployeeGrant.objects.create(employee=self.user, permission_code="catalog.qualification.read", resource_type="*", resource_id="*")
        detail = self.client.get(f"/api/v1/staff/products/{product.pk}").data["data"]
        self.assertEqual(detail["skus"][0]["cost_fen"], 500)
        self.assertEqual(detail["qualification_refs"], ["secret-ref"])
        self.assertEqual(self.client.get(f"/api/v1/products/{product.pk}").status_code, 404)
        EmployeeGrant.objects.filter(employee=self.user, permission_code="catalog.read").update(active=False)
        self.assertEqual(self.client.get(f"/api/v1/staff/products/{product.pk}").status_code, 403)

    def test_catalog_card_uses_lowest_currently_orderable_sku(self):
        category = Category.objects.create(title="可售价", slug="sale-price", visible=True)
        product = Product.objects.create(category=category, title="双规格", images=["https://images.example.test/sku.jpg"],
                                         description="", after_sale_summary="联系运营", status="PUBLISHED", published_at=timezone.now())
        cheap = Sku.objects.create(product=product, sku_code="CHEAP-ZERO", spec="小", price_fen=500, cost_fen=100)
        expensive = Sku.objects.create(product=product, sku_code="EXPENSIVE-STOCK", spec="大", price_fen=1000, cost_fen=200)
        receive(str(expensive.pk), 2, "expensive-only", 0, self.user)
        template = ShippingTemplate.objects.create(regions=["110000"], eligible_sku_ids=[str(cheap.pk), str(expensive.pk)], base_fen=500, free_threshold_fen=5000)
        DeliveryRegion.objects.create(region_code="110000", template=template)
        card = self.client.get("/api/v1/products").data["data"]["items"][0]
        self.assertEqual(card["min_price_fen"], 1000)
        self.assertTrue(card["orderable"])

    def test_lifecycle_idempotency_price_and_history(self):
        cat = self.post("/api/v1/staff/categories", {"title": "饮品", "visible": True}, "cat")
        self.assertEqual(cat.status_code, 201, cat.data)
        self.assertEqual(self.post("/api/v1/staff/categories", {"title": "饮品", "visible": True}, "cat").status_code, 200)
        self.assertEqual(self.post("/api/v1/staff/categories", {"title": "别的", "visible": True}, "cat").status_code, 409)
        payload = {"category_id": int(cat.data["data"]["id"]), "title": "茶", "images": ["https://images.example.test/tea.jpg"],
                   "description": "测试", "after_sale_summary": "七天内联系", "skus": [{"sku_code": "TEA-1", "spec": "一盒", "price_fen": 1000, "cost_fen": 500}]}
        product = self.post("/api/v1/staff/products", payload, "product")
        self.assertEqual(product.status_code, 201, product.data)
        pid = product.data["data"]["id"]
        self.assertEqual(self.post(f"/api/v1/staff/products/{pid}/publish", {"version": 1}, "pub-fail").status_code, 409)
        sku = Sku.objects.get(sku_code="TEA-1")
        receive(str(sku.pk), 2, "warehouse-1", 0, self.user)
        template = ShippingTemplate.objects.create(regions=["CN-11"], eligible_sku_ids=[str(sku.pk)], base_fen=500, free_threshold_fen=5000)
        DeliveryRegion.objects.create(region_code="CN-11", template=template)
        published = self.post(f"/api/v1/staff/products/{pid}/publish", {"version": 1}, "pub")
        self.assertEqual(published.status_code, 200, published.data)
        self.assertEqual(self.client.get(f"/api/v1/products/{pid}").data["data"]["skus"][0]["orderable"], True)
        self.assertEqual(self.post(f"/api/v1/staff/products/{pid}/publish", {"version": 1}, "stale").status_code, 409)
        changed = self.patch(f"/api/v1/staff/products/{pid}", {"version": 2, "skus": [{"sku_code": "TEA-1", "spec": "一盒", "price_fen": 1200, "cost_fen": 500}]}, "price")
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(list(SkuPriceVersion.objects.filter(sku=sku).values_list("price_fen", flat=True)), [1000, 1200])
        self.assertEqual(self.post(f"/api/v1/staff/products/{pid}/unpublish", {"version": 3}, "down").status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/products/{pid}").status_code, 404)
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM payment_fact")
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_qualification_permission_and_replay_after_revoke(self):
        cat = self.post("/api/v1/staff/categories", {"title": "资质类", "visible": True, "requires_qualification": True}, "cat")
        pid = self.post("/api/v1/staff/products", {"category_id": int(cat.data["data"]["id"]), "title": "商品", "images": ["https://images.example.test/a.jpg"], "description": "", "after_sale_summary": "联系运营", "qualification_refs": ["evidence-1"], "skus": [{"sku_code": "Q-1", "spec": "标准", "price_fen": 100, "cost_fen": 10}]}, "product").data["data"]["id"]
        self.assertEqual(self.patch(f"/api/v1/staff/products/{pid}", {"version": 1, "qualifications_verified": True}, "verify").status_code, 403)
        EmployeeGrant.objects.create(employee=self.user, permission_code="catalog.qualification.verify", resource_type="*", resource_id="*")
        self.assertEqual(self.patch(f"/api/v1/staff/products/{pid}", {"version": 1, "qualifications_verified": True}, "verify2").status_code, 200)
        EmployeeGrant.objects.filter(employee=self.user, permission_code="catalog.write").update(active=False)
        self.assertEqual(self.post("/api/v1/staff/categories", {"title": "资质类", "visible": True, "requires_qualification": True}, "cat").status_code, 403)

    def test_invalid_image_and_category_cycle(self):
        self.assertEqual(self.post("/api/v1/staff/categories", {"title": "坏", "image_url": "http://evil.test/a"}, "bad").status_code, 422)
        root = self.post("/api/v1/staff/categories", {"title": "根", "visible": True}, "root").data["data"]["id"]
        child = self.post("/api/v1/staff/categories", {"title": "子", "parent_id": int(root), "visible": True}, "child").data["data"]["id"]
        self.assertEqual(self.patch(f"/api/v1/staff/categories/{root}", {"version": 1, "parent_id": int(child)}, "cycle").status_code, 422)
        self.assertIsNone(Category.objects.get(pk=root).parent_id)
        self.assertEqual(Product.objects.count(), 0)


class CatalogConcurrencyTests(TransactionTestCase):
    def test_staff_home_read_outside_testcase_transaction(self):
        user = get_user_model().objects.create_user("home-reader", password="test-password", is_staff=True)
        EmployeeGrant.objects.create(employee=user, permission_code="content.read", resource_type="*", resource_id="*")
        client = APIClient()
        client.force_authenticate(user=user)
        self.assertEqual(client.get("/api/v1/staff/home", HTTP_HOST="localhost").data["data"]["config_version"], 0)

    def test_staff_read_outside_testcase_transaction(self):
        user = get_user_model().objects.create_user("reader", password="test-password", is_staff=True)
        EmployeeGrant.objects.create(employee=user, permission_code="catalog.read", resource_type="*", resource_id="*")
        client = APIClient()
        client.force_authenticate(user=user)
        self.assertEqual(client.get("/api/v1/staff/products", HTTP_HOST="localhost").status_code, 200)

    def test_same_version_only_one_update_commits(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections, connections

        user = get_user_model().objects.create_user("race", password="test-password", is_staff=True)
        EmployeeGrant.objects.create(employee=user, permission_code="catalog.write", resource_type="*", resource_id="*")
        category = Category.objects.create(title="测试", slug="test", visible=True)

        def update(key):
            close_old_connections()
            client = APIClient()
            token = client.post("/api/v1/staff/sessions", {"account": "race", "password": "test-password"}, format="json", HTTP_IDEMPOTENCY_KEY="login-" + key).data["data"]["access_token"]
            client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
            result = client.patch(f"/api/v1/staff/categories/{category.pk}", {"version": 1, "title": "改" + key}, format="json", HTTP_IDEMPOTENCY_KEY="edit-" + key)
            connections.close_all()
            return result.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(update, ("a", "b")))
        self.assertEqual(codes, [200, 409])
        self.assertEqual(Category.objects.get(pk=category.pk).version, 2)

from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from foundation.models import AuditEntry, EmployeeGrant

from .models import DeliveryRegion, PickupPoint, PickupPointVersion, ShippingTemplate, ShippingTemplateVersion
from .operations import ShippingConflict, eligible_points, quote_shipping, region_eligibility, save_point, save_template


TEMPLATE = {"regions": ["110000"], "base_fen": 1200, "free_threshold_fen": 5000,
            "eligible_sku_ids": ["fixture:sku-1"]}
POINT = {"address": "测试路 1 号", "hours": {"0": [["09:00", "18:00"]]},
         "contact": "13800138000", "eligible_sku_ids": ["fixture:sku-1"], "active": True}


class ShippingApiTests(TestCase):
    def setUp(self):
        self.employee = get_user_model().objects.create_user("shipping", password="safe-test-password", is_staff=True)
        self.template_grant = EmployeeGrant.objects.create(
            employee=self.employee, permission_code="shipping.config.write",
            resource_type="shipping_template", resource_id="*")
        self.point_grant = EmployeeGrant.objects.create(
            employee=self.employee, permission_code="pickup.config.write",
            resource_type="pickup_point", resource_id="*")
        self.client = APIClient()
        login = self.client.post("/api/v1/staff/sessions", {"account": "shipping",
                                 "password": "safe-test-password"}, format="json", HTTP_IDEMPOTENCY_KEY="login")
        self.assertEqual(login.status_code, 201)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + login.data["data"]["access_token"])

    def test_staff_reads_template_and_inactive_point_with_current_grants(self):
        template = self.client.post("/api/v1/staff/shipping/templates", TEMPLATE, format="json", HTTP_IDEMPOTENCY_KEY="t-read")
        point = self.client.post("/api/v1/staff/pickup-points", {**POINT, "active": False}, format="json", HTTP_IDEMPOTENCY_KEY="p-read")
        self.assertEqual(template.status_code, 201)
        self.assertEqual(point.status_code, 201)
        self.assertEqual(self.client.get("/api/v1/staff/shipping/templates").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/staff/pickup-points").status_code, 403)
        template_read = EmployeeGrant.objects.create(employee=self.employee, permission_code="shipping.config.read", resource_type="*", resource_id="*")
        point_read = EmployeeGrant.objects.create(employee=self.employee, permission_code="pickup.config.read", resource_type="*", resource_id="*")
        t = self.client.get(f"/api/v1/staff/shipping/templates/{template.data['data']['id']}")
        self.assertEqual(t.data["data"]["base_fen"], TEMPLATE["base_fen"])
        self.assertEqual(self.client.get("/api/v1/staff/shipping/templates", {"page_size": 101}).status_code, 422)
        p = self.client.get(f"/api/v1/staff/pickup-points/{point.data['data']['id']}")
        self.assertFalse(p.data["data"]["active"])
        self.assertEqual(len(self.client.get("/api/v1/staff/pickup-points").data["data"]["items"]), 1)
        self.assertEqual(self.client.get("/api/v1/pickup-points", {"sku_ids": "fixture:sku-1"}).data["data"]["items"], [])
        template_read.active = False
        template_read.save(update_fields=["active"])
        point_read.active = False
        point_read.save(update_fields=["active"])
        self.assertEqual(self.client.get("/api/v1/staff/shipping/templates").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/staff/pickup-points").status_code, 403)

    @override_settings(SHIPPING_FIXTURE_PRICES_FEN={"fixture:sku-1": 2000})
    def test_template_idempotency_region_and_quote_boundaries(self):
        first = self.client.post("/api/v1/staff/shipping/templates", TEMPLATE,
                                 format="json", HTTP_IDEMPOTENCY_KEY="template-1")
        self.assertEqual(first.status_code, 201, first.data)
        template_id = first.data["data"]["id"]
        again = self.client.post("/api/v1/staff/shipping/templates", TEMPLATE,
                                 format="json", HTTP_IDEMPOTENCY_KEY="template-1")
        self.assertEqual(again.data["data"], first.data["data"])
        self.assertEqual(ShippingTemplate.objects.count(), 1)
        self.assertEqual(ShippingTemplateVersion.objects.count(), 1)
        self.assertEqual(self.client.post("/api/v1/staff/shipping/templates", {**TEMPLATE, "base_fen": 100},
                                          format="json", HTTP_IDEMPOTENCY_KEY="template-1").status_code, 409)
        self.assertEqual(self.client.post("/api/v1/staff/shipping/templates", TEMPLATE,
                                          format="json", HTTP_IDEMPOTENCY_KEY="template-2").status_code, 409)
        eligible = self.client.get("/api/v1/shipping/regions/110000/availability?sku_ids=fixture:sku-1")
        self.assertEqual(eligible.status_code, 200)
        self.assertTrue(eligible.data["data"]["eligible"])
        self.assertFalse(self.client.get("/api/v1/shipping/regions/120000/availability?sku_ids=fixture:sku-1").data["data"]["eligible"])
        unavailable = self.client.post("/api/v1/shipping/quotes", {"region_code": "120000", "sku_items": [
            {"sku_id": "fixture:sku-1", "quantity": 1}]}, format="json")
        self.assertEqual(unavailable.status_code, 422)
        self.assertEqual(unavailable.data["code"], "NO_COMMON_FULFILLMENT")
        self.assertEqual(self.client.post("/api/v1/shipping/quotes", {"region_code": "110000", "sku_items": [
            {"sku_id": "fixture:sku-1", "quantity": 2}]}, format="json").data["data"]["shipping_fen"], 1200)
        self.assertEqual(self.client.post("/api/v1/shipping/quotes", {"region_code": "110000", "sku_items": [
            {"sku_id": "fixture:sku-1", "quantity": 3}]}, format="json").data["data"]["shipping_fen"], 0)
        update = self.client.put(f"/api/v1/staff/shipping/templates/{template_id}",
                                 {**TEMPLATE, "version": 1, "base_fen": 1500},
                                 format="json", HTTP_IDEMPOTENCY_KEY="template-update")
        self.assertEqual(update.status_code, 200, update.data)
        self.assertEqual(update.data["data"]["version"], 2)
        self.assertEqual(self.client.put(f"/api/v1/staff/shipping/templates/{template_id}",
                                         {**TEMPLATE, "version": 1}, format="json",
                                         HTTP_IDEMPOTENCY_KEY="stale-update").status_code, 409)
        self.assertEqual(ShippingTemplateVersion.objects.count(), 2)
        self.assertEqual(ShippingTemplateVersion.objects.get(template_id=template_id, version=1).snapshot["base_fen"], 1200)
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM transaction_outbox WHERE source_module='shipping' AND event_type='shipping.template.changed'")
            self.assertEqual(cursor.fetchone()[0], 2)

    def test_point_hours_inactive_and_revoked_staff(self):
        first = self.client.post("/api/v1/staff/pickup-points", POINT,
                                 format="json", HTTP_IDEMPOTENCY_KEY="point-1")
        self.assertEqual(first.status_code, 201, first.data)
        point_id = first.data["data"]["id"]
        open_at = datetime(2026, 11, 30, 10, tzinfo=ZoneInfo("Asia/Shanghai"))
        closed_at = datetime(2026, 11, 30, 20, tzinfo=ZoneInfo("Asia/Shanghai"))
        self.assertEqual([str(p.pk) for p in eligible_points(["fixture:sku-1"], open_at)], [point_id])
        self.assertEqual(eligible_points(["fixture:sku-1"], closed_at), [])
        listed = self.client.get("/api/v1/pickup-points?sku_ids=fixture:sku-1&at=2026-11-30T10:00:00%2B08:00")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]["items"]), 1)
        changed = self.client.put(f"/api/v1/staff/pickup-points/{point_id}",
                                  {**POINT, "version": 1, "active": False},
                                  format="json", HTTP_IDEMPOTENCY_KEY="point-disable")
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(eligible_points(["fixture:sku-1"], open_at), [])
        self.assertEqual(PickupPointVersion.objects.count(), 2)
        self.assertTrue(PickupPointVersion.objects.get(point_id=point_id, version=1).snapshot["active"])
        self.point_grant.active = False
        self.point_grant.save()
        self.assertEqual(self.client.post("/api/v1/staff/pickup-points", POINT,
                                          format="json", HTTP_IDEMPOTENCY_KEY="point-1").status_code, 403)
        self.assertGreater(AuditEntry.objects.filter(actor_id=str(self.employee.pk), decision="deny").count(), 0)

    def test_missing_catalog_price_cannot_become_free_shipping(self):
        save_template(self.employee, TEMPLATE)
        response = self.client.post("/api/v1/shipping/quotes", {"region_code": "110000",
            "sku_items": [{"sku_id": "fixture:sku-1", "quantity": 1}]}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "CATALOG_PRICE_UNAVAILABLE")
        self.assertEqual(DeliveryRegion.objects.count(), 1)
        with self.assertRaises(ShippingConflict):
            quote_shipping("110000", [{"sku_id": "fixture:sku-1", "quantity": 1}], lambda _: None)

    def test_event_failure_rolls_back_template_and_region(self):
        from unittest.mock import patch

        with patch("shipping.operations._event", side_effect=RuntimeError("outbox unavailable")):
            with self.assertRaises(RuntimeError):
                save_template(self.employee, TEMPLATE)
        self.assertEqual(ShippingTemplate.objects.count(), 0)
        self.assertEqual(ShippingTemplateVersion.objects.count(), 0)
        self.assertEqual(DeliveryRegion.objects.count(), 0)
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM payment_fact")
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute("SELECT count(*) FROM invoice_dispatch")
            self.assertEqual(cursor.fetchone()[0], 0)


class ShippingConcurrencyTests(TransactionTestCase):
    def test_staff_config_read_outside_testcase_transaction(self):
        user = get_user_model().objects.create_user("shipping-reader", password="test-password", is_staff=True)
        EmployeeGrant.objects.create(employee=user, permission_code="shipping.config.read", resource_type="*", resource_id="*")
        client = APIClient()
        client.force_authenticate(user=user)
        self.assertEqual(client.get("/api/v1/staff/shipping/templates", HTTP_HOST="localhost").status_code, 200)

    def test_parallel_template_update_uses_current_version(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections

        employee = get_user_model().objects.create_user("shipping", is_staff=True)
        EmployeeGrant.objects.create(employee=employee, permission_code="shipping.config.write",
                                     resource_type="shipping_template", resource_id="*")
        template = save_template(employee, TEMPLATE)

        def update(index):
            close_old_connections()
            try:
                save_template(employee, {**TEMPLATE, "base_fen": 1000 + index},
                              template_id=template.pk, expected_version=1)
                return "ok"
            except ShippingConflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(update, [1, 2]))
        self.assertEqual(results, ["conflict", "ok"])
        self.assertEqual(ShippingTemplate.objects.get(pk=template.pk).version, 2)
        self.assertEqual(ShippingTemplateVersion.objects.filter(template=template).count(), 2)

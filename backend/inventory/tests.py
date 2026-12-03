from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from foundation.models import AuditEntry, EmployeeGrant

from .models import InventoryBalance, InventoryLedger, InventoryReservation
from .operations import InventoryConflict, adjust, availability, confirm, receive, release, reserve


class InventoryOperationTests(TestCase):
    def setUp(self):
        self.employee = get_user_model().objects.create_user("stock", password="unused", is_staff=True)
        EmployeeGrant.objects.create(employee=self.employee, permission_code="inventory.write",
                                     resource_type="sku", resource_id="*")

    def test_receipt_reserve_confirm_and_replay(self):
        first = receive("sku-1", 2, "receipt-1", 0, self.employee)
        self.assertEqual(receive("sku-1", 2, "receipt-1", 0, self.employee).pk, first.pk)
        with self.assertRaises(InventoryConflict):
            receive("sku-1", 3, "receipt-1", 0, self.employee)
        reservation = reserve("sku-1", 1, "order-1", "key-1")
        self.assertEqual(reserve("sku-1", 1, "order-1", "key-1").pk, reservation.pk)
        with self.assertRaises(InventoryConflict):
            reserve("sku-1", 2, "order-1", "key-1")
        self.assertEqual(availability("sku-1")["available"], 1)
        confirmed = confirm(reservation.pk, "trusted-payment-1")
        self.assertEqual(confirm(reservation.pk, "trusted-payment-1").pk, confirmed.pk)
        self.assertEqual(InventoryBalance.objects.get(sku_id="sku-1").on_hand, 1)
        self.assertEqual(InventoryBalance.objects.get(sku_id="sku-1").reserved, 0)
        with self.assertRaises(InventoryConflict):
            release(reservation.pk, "trusted-close-1")
        self.assertEqual(InventoryLedger.objects.filter(sku_id="sku-1").count(), 3)
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM transaction_outbox WHERE source_module='inventory' AND source_id='sku-1'")
            self.assertEqual(cursor.fetchone()[0], 3)

    def test_adjust_cannot_consume_reservation_and_close_releases(self):
        receive("sku-1", 2, "receipt-1", 0, self.employee)
        reservation = reserve("sku-1", 2, "order-1", "key-1")
        with self.assertRaises(InventoryConflict):
            adjust("sku-1", -1, "盘点", "approval-1", 3, self.employee)
        self.assertEqual(InventoryBalance.objects.get(sku_id="sku-1").on_hand, 2)
        release(reservation.pk, "trusted-close-1")
        ledger = adjust("sku-1", -1, "盘点", "approval-1", 4, self.employee)
        self.assertEqual(ledger.delta_on_hand, -1)
        self.assertEqual(InventoryBalance.objects.get(sku_id="sku-1").on_hand, 1)
        self.assertEqual(InventoryReservation.objects.get(pk=reservation.pk).state, "RELEASED")

    def test_denied_employee_does_not_mutate_but_audit_persists(self):
        other = get_user_model().objects.create_user("other", is_staff=True)
        self.assertIsNone(receive("sku-1", 1, "receipt-denied", 0, other))
        self.assertEqual(InventoryBalance.objects.count(), 0)
        self.assertEqual(AuditEntry.objects.filter(actor_id=str(other.pk), decision="deny").count(), 1)

    def test_unknown_terminal_and_failed_event_roll_back_inventory(self):
        from unittest.mock import patch

        receive("sku-1", 1, "receipt-1", 0, self.employee)
        reservation = reserve("sku-1", 1, "order-1", "key-1")
        with self.assertRaises(ValueError):
            confirm(reservation.pk, "")
        with self.assertRaises(ValueError):
            release(reservation.pk, "")
        self.assertEqual(InventoryReservation.objects.get(pk=reservation.pk).state, "RESERVED")
        with patch("inventory.operations._append", side_effect=RuntimeError("outbox unavailable")):
            with self.assertRaises(RuntimeError):
                confirm(reservation.pk, "trusted-payment-1")
        balance = InventoryBalance.objects.get(sku_id="sku-1")
        self.assertEqual((balance.on_hand, balance.reserved), (1, 1))
        self.assertEqual(InventoryReservation.objects.get(pk=reservation.pk).state, "RESERVED")
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM payment_fact")
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute("SELECT count(*) FROM invoice_dispatch")
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_staff_receipt_http_idempotency_permission_and_fixture_boundary(self):
        client = APIClient()
        self.employee.set_password("safe-test-password")
        self.employee.save()
        token = client.post("/api/v1/staff/sessions", {"account": "stock", "password": "safe-test-password"},
                            format="json", HTTP_IDEMPOTENCY_KEY="login").data["data"]["access_token"]
        client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        payload = {"sku_id": "fixture:sku-1", "quantity": 1,
                   "source_ref": "warehouse-1", "version": 0}
        first = client.post("/api/v1/staff/inventory/receipts", payload,
                            format="json", HTTP_IDEMPOTENCY_KEY="receipt-1")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(client.post("/api/v1/staff/inventory/receipts", payload,
                                     format="json", HTTP_IDEMPOTENCY_KEY="receipt-1").status_code, 201)
        self.assertEqual(client.post("/api/v1/staff/inventory/receipts", {**payload, "quantity": 2},
                                     format="json", HTTP_IDEMPOTENCY_KEY="receipt-1").status_code, 409)
        self.assertEqual(client.post("/api/v1/staff/inventory/receipts", {**payload, "sku_id": "real-sku"},
                                     format="json", HTTP_IDEMPOTENCY_KEY="receipt-2").status_code, 409)
        self.assertEqual(client.get("/api/v1/inventory/skus/fixture:sku-1/availability").data["data"]["available"], 1)
        self.assertEqual(InventoryLedger.objects.filter(kind="receipt").count(), 1)
        EmployeeGrant.objects.filter(employee=self.employee, permission_code="inventory.write").update(active=False)
        self.assertEqual(client.post("/api/v1/staff/inventory/receipts", payload,
                                     format="json", HTTP_IDEMPOTENCY_KEY="receipt-1").status_code, 403)


class InventoryConcurrencyTests(TransactionTestCase):
    def test_last_unit_only_one_order_reserves(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections

        employee = get_user_model().objects.create_user("stock", is_staff=True)
        EmployeeGrant.objects.create(employee=employee, permission_code="inventory.write",
                                     resource_type="sku", resource_id="*")
        receive("sku-1", 1, "receipt-1", 0, employee)

        def try_reserve(index):
            close_old_connections()
            try:
                reserve("sku-1", 1, f"order-{index}", f"key-{index}")
                return "ok"
            except InventoryConflict:
                return "insufficient"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(try_reserve, [1, 2]))
        self.assertEqual(results, ["insufficient", "ok"])
        self.assertEqual(InventoryBalance.objects.get(sku_id="sku-1").reserved, 1)
        self.assertEqual(InventoryReservation.objects.count(), 1)

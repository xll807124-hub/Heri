from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase

from .models import AuditEntry, EmployeeGrant
from .permissions import check_employee_permission, check_resource_owner, revoke_employee_permission


class FoundationTests(TestCase):
    def setUp(self):
        self.employee = get_user_model().objects.create_user(
            username="worker", password="unused", is_staff=True,
        )

    def test_grant_scope_and_revocation_invalidate_old_session(self):
        grant = EmployeeGrant.objects.create(
            employee=self.employee, permission_code="refund.approve",
            resource_type="refund", resource_id="r1",
        )
        with transaction.atomic():
            self.assertEqual(check_employee_permission(self.employee, "refund.approve", "refund", "r1"), 1)
            self.assertIsNone(check_employee_permission(self.employee, "refund.approve", "refund", "r2"))
        self.assertEqual(AuditEntry.objects.filter(decision="allow").count(), 1)
        self.assertEqual(AuditEntry.objects.filter(decision="deny").count(), 1)
        self.assertEqual(revoke_employee_permission(grant.id), 2)
        with transaction.atomic():
            self.assertIsNone(check_employee_permission(self.employee, "refund.approve", "refund", "r1"))
        self.assertEqual(AuditEntry.objects.filter(decision="deny").count(), 2)

    def test_grant_scope_unique(self):
        EmployeeGrant.objects.create(employee=self.employee, permission_code="invoice.issue")
        with self.assertRaises(IntegrityError):
            EmployeeGrant.objects.create(employee=self.employee, permission_code="invoice.issue")

    def test_consumer_cannot_read_other_owner(self):
        other = get_user_model().objects.create_user(username="other")
        with transaction.atomic():
            self.assertTrue(check_resource_owner(self.employee, self.employee.pk, "order", "o1"))
            self.assertFalse(check_resource_owner(self.employee, other.pk, "order", "o2"))
        self.assertEqual(AuditEntry.objects.filter(actor_type="consumer", decision="deny").count(), 1)


class MigratedConstraintTests(TestCase):
    def test_one_order_unit_cannot_restore_through_two_paths(self):
        unit_id = "00000000-0000-0000-0000-000000000060"
        with connection.cursor() as cursor:
            cursor.execute("""INSERT INTO inventory_restore
                (id,order_item_id,restore_path,quantity)
                VALUES (%s,%s,'unpaid_release',1)""",
                ["00000000-0000-0000-0000-000000000061", unit_id])
        with self.assertRaises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO inventory_restore
                    (id,order_item_id,restore_path,quantity)
                    VALUES (%s,%s,'sold_not_handed_over',1)""",
                    ["00000000-0000-0000-0000-000000000062", unit_id])
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM inventory_restore WHERE order_item_id=%s", [unit_id])
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_outbox_allows_new_version_but_rejects_same_action(self):
        with connection.cursor() as cursor:
            for event_id, version, business_key in [
                ("00000000-0000-0000-0000-000000000070", 1, "change-1"),
                ("00000000-0000-0000-0000-000000000071", 2, "change-2"),
            ]:
                cursor.execute("""INSERT INTO transaction_outbox
                    (event_id,source_module,source_id,source_version,event_type,business_key,payload)
                    VALUES (%s,'inventory','sku-1',%s,'inventory.changed',%s,'{}'::jsonb)""",
                    [event_id, version, business_key])
        with self.assertRaises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO transaction_outbox
                    (event_id,source_module,source_id,source_version,event_type,business_key,payload)
                    VALUES (%s,'inventory','sku-1',3,'inventory.changed','change-1','{}'::jsonb)""",
                    ["00000000-0000-0000-0000-000000000072"])
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM transaction_outbox WHERE source_id='sku-1'")
            self.assertEqual(cursor.fetchone()[0], 2)

    def test_actual_migration_rejects_second_payment_intent_for_order(self):
        order_id = "00000000-0000-0000-0000-000000000010"
        with connection.cursor() as cursor:
            cursor.execute("""INSERT INTO payment_intent
                (id,order_id,channel,merchant_trade_no,request_sha256,amount_fen,state)
                VALUES (%s,%s,'wechat','trade-1',%s,100,'unqualified')""",
                ["00000000-0000-0000-0000-000000000011", order_id, "a" * 64])
        with self.assertRaises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO payment_intent
                    (id,order_id,channel,merchant_trade_no,request_sha256,amount_fen,state)
                    VALUES (%s,%s,'wechat','trade-2',%s,100,'unqualified')""",
                    ["00000000-0000-0000-0000-000000000012", order_id, "b" * 64])
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM payment_intent WHERE order_id = %s", [order_id])
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_actual_migration_rejects_duplicate_event_and_second_live_refund(self):
        with connection.cursor() as cursor:
            cursor.execute("""INSERT INTO transaction_outbox
                (event_id, source_module, source_id, source_version, event_type, business_key, payload)
                VALUES (%s, 'payment', 'intent-1', 1, 'payment.confirmed', 'trade-1', '{}'::jsonb)""",
                ["00000000-0000-0000-0000-000000000050"])
            cursor.execute("""INSERT INTO transaction_inbox (consumer,event_id,source_version)
                VALUES ('invoice',%s,1)""", ["00000000-0000-0000-0000-000000000050"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO transaction_inbox (consumer,event_id,source_version)
                    VALUES ('invoice',%s,1)""", ["00000000-0000-0000-0000-000000000050"])
        with connection.cursor() as cursor:
            cursor.execute("""INSERT INTO refund_obligation
                (id,order_id,kind,source_id,approved_fen,target_fen)
                VALUES (%s,%s,'original_shipping',%s,250,250)""",
                ["00000000-0000-0000-0000-000000000020", "00000000-0000-0000-0000-000000000010", "00000000-0000-0000-0000-000000000030"])
            cursor.execute("""INSERT INTO refund_attempt
                (id,obligation_id,channel,merchant_refund_no,request_sha256,amount_fen,state)
                VALUES (%s,%s,'wechat','refund-1',%s,100,'verifying')""",
                ["00000000-0000-0000-0000-000000000040", "00000000-0000-0000-0000-000000000020", "b" * 64])
        with self.assertRaises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO refund_attempt
                    (id,obligation_id,channel,merchant_refund_no,request_sha256,amount_fen,state)
                    VALUES (%s,%s,'wechat','refund-2',%s,50,'unqualified')""",
                    ["00000000-0000-0000-0000-000000000041", "00000000-0000-0000-0000-000000000020", "b" * 64])


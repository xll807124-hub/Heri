from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from foundation.models import AuditEntry, EmployeeGrant

from .models import StaffSession


class StaffApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = get_user_model().objects.create_user(
            username="manager", password="safe-test-password", is_staff=True)
        self.worker = get_user_model().objects.create_user(
            username="worker", password="safe-test-password", is_staff=True)
        self.manage = EmployeeGrant.objects.create(
            employee=self.admin, permission_code="staff.grant.manage",
            resource_type="employee_grant", resource_id="*")
        self.target = EmployeeGrant.objects.create(employee=self.worker, permission_code="inventory.adjust")

    def login(self, account="manager", password="safe-test-password", key="login"):
        return self.client.post("/api/v1/staff/sessions", {"account": account, "password": password},
                                format="json", HTTP_IDEMPOTENCY_KEY=key)

    def test_login_current_permission_revocation_and_replay(self):
        bad = self.login(password="wrong")
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(bad.data["code"], "INVALID_CREDENTIALS")
        valid = self.login()
        self.assertEqual(valid.status_code, 201, valid.data)
        self.assertEqual(self.login().data["data"]["access_token"], valid.data["data"]["access_token"])
        self.assertEqual(StaffSession.objects.count(), 1)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + valid.data["data"]["access_token"])
        self.assertEqual(self.client.get("/api/v1/staff/me").status_code, 200)
        path = f"/api/v1/staff/grants/{self.target.pk}"
        changed = self.client.put(path, {"active": False, "version": 1},
                                  format="json", HTTP_IDEMPOTENCY_KEY="revoke-1")
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["data"]["version"], 2)
        self.assertEqual(self.client.put(path, {"active": False, "version": 1},
                                         format="json", HTTP_IDEMPOTENCY_KEY="revoke-1").status_code, 200)
        self.assertEqual(self.client.put(path, {"active": True, "version": 1},
                                         format="json", HTTP_IDEMPOTENCY_KEY="revoke-1").status_code, 409)
        self.assertEqual(self.client.put(path, {"active": True, "version": 1},
                                         format="json", HTTP_IDEMPOTENCY_KEY="revoke-2").status_code, 409)
        self.assertFalse(EmployeeGrant.objects.get(pk=self.target.pk).active)
        self.assertEqual(AuditEntry.objects.filter(action="staff.grant.update", decision="allow").count(), 1)
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM transaction_outbox WHERE event_type='staff.grant.changed' AND source_id=%s", [str(self.target.pk)])
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_revoke_manager_denies_old_session_and_audits(self):
        token = self.login().data["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(self.client.put(f"/api/v1/staff/grants/{self.manage.pk}",
                                         {"active": False, "version": 1}, format="json",
                                         HTTP_IDEMPOTENCY_KEY="self-revoke").status_code, 200)
        denied = self.client.put(f"/api/v1/staff/grants/{self.target.pk}",
                                 {"active": False, "version": 1}, format="json",
                                 HTTP_IDEMPOTENCY_KEY="next")
        self.assertEqual(denied.status_code, 403)
        self.assertTrue(EmployeeGrant.objects.get(pk=self.target.pk).active)
        self.assertGreater(AuditEntry.objects.filter(decision="deny").count(), 0)

    def test_password_reset_invalidates_session_and_failed_login_locks(self):
        token = self.login().data["data"]["access_token"]
        self.admin.set_password("new-test-password")
        self.admin.save()
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(self.client.get("/api/v1/staff/me").status_code, 401)
        self.client.credentials()
        for i in range(5):
            self.assertEqual(self.login(account="missing", password="wrong", key=f"wrong-{i}").status_code, 401)
        self.assertEqual(self.login(account="missing", password="wrong", key="sixth").status_code, 429)

    def test_audit_requires_current_permission(self):
        token = self.login().data["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(self.client.get("/api/v1/staff/audit").status_code, 403)
        EmployeeGrant.objects.create(employee=self.admin, permission_code="audit.read",
                                     resource_type="audit", resource_id="*")
        response = self.client.get("/api/v1/staff/audit?page_size=5")
        self.assertEqual(response.status_code, 200)
        self.assertGreater(AuditEntry.objects.filter(action="audit.read", decision="allow").count(), 0)

    def test_local_bootstrap_rejects_production(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from django.test import override_settings

        with override_settings(APP_ENV="production"), self.assertRaises(CommandError):
            call_command("bootstrap_staff")


class StaffGrantConcurrencyTests(TransactionTestCase):
    def test_parallel_old_version_only_one_grant_transition(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections, connections

        admin = get_user_model().objects.create_user("manager", password="safe-test-password", is_staff=True)
        worker = get_user_model().objects.create_user("worker", password="safe-test-password", is_staff=True)
        EmployeeGrant.objects.create(employee=admin, permission_code="staff.grant.manage",
                                     resource_type="employee_grant", resource_id="*")
        target = EmployeeGrant.objects.create(employee=worker, permission_code="inventory.adjust")
        login = APIClient().post("/api/v1/staff/sessions", {"account": "manager",
                             "password": "safe-test-password"}, format="json", HTTP_IDEMPOTENCY_KEY="login")
        self.assertEqual(login.status_code, 201)
        token = login.data["data"]["access_token"]

        def revoke(index):
            close_old_connections()
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
            result = client.put(f"/api/v1/staff/grants/{target.pk}", {"active": False, "version": 1},
                                format="json", HTTP_IDEMPOTENCY_KEY=f"revoke-{index}")
            code = result.status_code
            connections.close_all()
            return code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(revoke, [1, 2]))
        self.assertEqual(codes, [200, 409])
        self.assertEqual(EmployeeGrant.objects.get(pk=target.pk).version, 2)

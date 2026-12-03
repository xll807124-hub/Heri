from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from io import StringIO

from django.test import TestCase, TransactionTestCase, override_settings
from django.db import connections
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from .models import ConsumerSession, PhoneCode, PhoneIdentity
from .phone import local_code


class PhoneLoginTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.phone = "13800138000"

    def send(self, purpose="LOGIN", key="send-1"):
        response = self.client.post("/api/v1/auth/phone/codes", {"phone": self.phone, "purpose": purpose},
                                    format="json", HTTP_IDEMPOTENCY_KEY=key)
        return response

    def latest_code(self):
        return local_code(PhoneCode.objects.latest("id").challenge_id)

    def login(self, code, key="login-1"):
        return self.client.post("/api/v1/auth/phone/sessions", {"phone": self.phone, "code": code},
                                format="json", HTTP_IDEMPOTENCY_KEY=key)

    def test_code_login_replay_and_same_user_password(self):
        self.assertEqual(self.send().status_code, 202)
        code = self.latest_code()
        first = self.login(code)
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(self.login(code).data["data"]["access_token"], first.data["data"]["access_token"])
        self.assertEqual(self.login("111111" if code != "111111" else "222222").status_code, 409)
        self.assertEqual(self.login(code, "other").status_code, 401)
        self.assertEqual(PhoneIdentity.objects.count(), 1)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + first.data["data"]["access_token"])
        PhoneCode.objects.update(created_at=timezone.now()-timedelta(seconds=61))
        self.assertEqual(self.send("SET_PASSWORD", "set-code").status_code, 202)
        new_code = self.latest_code()
        response = self.client.put("/api/v1/me/password", {"code": new_code, "password": "safe-password-123"},
                                   format="json", HTTP_IDEMPOTENCY_KEY="password-1")
        self.assertEqual(response.status_code, 204, getattr(response, "data", None))
        self.assertEqual(self.client.put("/api/v1/me/password", {"code": new_code, "password": "safe-password-123"},
                        format="json", HTTP_IDEMPOTENCY_KEY="password-1").status_code, 204)
        self.client.credentials()
        password = self.client.post("/api/v1/auth/phone/password-sessions",
            {"phone": self.phone, "password": "safe-password-123"}, format="json", HTTP_IDEMPOTENCY_KEY="pass-login")
        self.assertEqual(password.status_code, 201, password.data)
        self.assertEqual(self.client.post("/api/v1/auth/phone/password-sessions",
            {"phone": self.phone, "password": "other-password-123"}, format="json", HTTP_IDEMPOTENCY_KEY="pass-login").status_code, 409)
        self.assertEqual(password.data["data"]["user"]["id"], first.data["data"]["user"]["id"])
        self.assertEqual(ConsumerSession.objects.count(), 2)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + password.data["data"]["access_token"])
        self.assertEqual(self.client.post("/api/v1/auth/phone/sessions/revoke").status_code, 204)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)

    def test_wrong_code_limit_expiry_and_send_rate(self):
        self.assertEqual(self.send().status_code, 202)
        self.assertEqual(self.send().status_code, 202)
        self.assertEqual(PhoneCode.objects.count(), 1)
        self.assertEqual(self.send(key="send-2").status_code, 429)
        wrong = "000000" if self.latest_code() != "000000" else "111111"
        for i in range(5):
            self.assertEqual(self.login(wrong, f"wrong-{i}").status_code, 401)
        self.assertEqual(PhoneCode.objects.get().attempts, 5)
        self.assertEqual(self.login(self.latest_code(), "late").status_code, 401)
        PhoneCode.objects.update(attempts=0, expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.login(self.latest_code(), "expired").status_code, 401)

    def test_password_failure_is_uniform_and_limited(self):
        for i in range(5):
            response = self.client.post("/api/v1/auth/phone/password-sessions",
                {"phone": self.phone, "password": "wrong-password"}, format="json", HTTP_IDEMPOTENCY_KEY=f"bad-{i}")
            self.assertEqual((response.status_code, response.data["code"]), (401, "INVALID_CREDENTIALS"))
        self.assertEqual(self.client.post("/api/v1/auth/phone/password-sessions",
            {"phone": self.phone, "password": "wrong-password"}, format="json", HTTP_IDEMPOTENCY_KEY="bad-6").status_code, 429)

    @override_settings(APP_ENV="production")
    def test_production_sms_refuses_local_adapter(self):
        self.assertEqual(self.send().status_code, 503)
        self.assertEqual(PhoneCode.objects.count(), 0)

    def test_wrong_owner_cannot_request_password_code(self):
        self.assertEqual(self.send("SET_PASSWORD").status_code, 401)
        self.assertEqual(PhoneCode.objects.count(), 0)

    def test_unknown_delivery_cannot_be_used_as_verified_identity(self):
        self.assertEqual(self.send().status_code, 202)
        code = self.latest_code()
        PhoneCode.objects.update(delivery_state="UNKNOWN")
        self.assertEqual(self.login(code).status_code, 401)
        self.assertEqual(PhoneIdentity.objects.count(), 0)

    def test_local_adapter_inspection_only_in_development(self):
        self.assertEqual(self.send().status_code, 202)
        output = StringIO()
        call_command("show_local_phone_code", self.phone, stdout=output)
        self.assertEqual(output.getvalue().strip(), self.latest_code())
        with override_settings(APP_ENV="production"):
            with self.assertRaisesMessage(Exception, "disabled outside development"):
                call_command("show_local_phone_code", self.phone, stdout=StringIO())


class PhoneConcurrencyTests(TransactionTestCase):
    def test_one_code_two_login_keys(self):
        client = APIClient()
        response = client.post("/api/v1/auth/phone/codes", {"phone": "13800138001", "purpose": "LOGIN"},
            format="json", HTTP_IDEMPOTENCY_KEY="concurrent-send")
        self.assertEqual(response.status_code, 202)
        code = local_code(PhoneCode.objects.get().challenge_id)

        def login(key):
            try:
                return APIClient().post("/api/v1/auth/phone/sessions", {"phone": "13800138001", "code": code},
                    format="json", HTTP_IDEMPOTENCY_KEY=key).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(login, ["one", "two"]))
        self.assertEqual(sorted(results), [201, 401])
        self.assertEqual(PhoneIdentity.objects.count(), 1)
        self.assertEqual(ConsumerSession.objects.count(), 1)

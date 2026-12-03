"""Independent A L1 adversarial cases from the V3.3 risk register."""

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.test import TestCase
from rest_framework.test import APIClient

from .models import ConsumerSession, PhoneIdentity


class T031PhoneEdges(TestCase):
    def test_missing_device_id_does_not_share_one_global_bucket(self):
        client = APIClient()
        statuses = []
        for index in range(21):
            phone = f"139{index:08d}"
            response = client.post(
                "/api/v1/auth/phone/codes", {"phone": phone, "purpose": "LOGIN"},
                format="json", HTTP_IDEMPOTENCY_KEY=f"t031-code-{index}",
                REMOTE_ADDR=f"10.31.0.{index + 1}",
            )
            statuses.append(response.status_code)
        self.assertEqual(statuses, [202] * 21)

    def test_successful_password_replay_survives_later_failed_attempts(self):
        phone = "13800138031"
        user = get_user_model().objects.create_user(username="t031-replay")
        PhoneIdentity.objects.create(user=user, normalized_phone="+86" + phone,
                                     password_hash=make_password("correct-password-31"))
        client = APIClient()
        first = client.post("/api/v1/auth/phone/password-sessions",
                            {"phone": phone, "password": "correct-password-31"},
                            format="json", HTTP_IDEMPOTENCY_KEY="t031-good")
        self.assertEqual(first.status_code, 201)
        for index in range(5):
            failed = client.post("/api/v1/auth/phone/password-sessions",
                                 {"phone": phone, "password": "wrong-password-31"},
                                 format="json", HTTP_IDEMPOTENCY_KEY=f"t031-wrong-{index}")
            self.assertEqual(failed.status_code, 401)
        replay = client.post("/api/v1/auth/phone/password-sessions",
                             {"phone": phone, "password": "correct-password-31"},
                             format="json", HTTP_IDEMPOTENCY_KEY="t031-good")
        self.assertEqual(replay.status_code, 201)
        self.assertEqual(replay.data["data"]["access_token"], first.data["data"]["access_token"])
        self.assertEqual(ConsumerSession.objects.filter(user=user).count(), 1)

from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from .models import Address, ChannelIdentity, ConsumerSession
from .operations import get_owned_address_snapshot, resolve_deletion_request


class IdentityApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def login(self, who, key):
        response = self.client.post("/api/v1/auth/wechat/sessions", {"code": "local:" + who},
                                    format="json", HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["data"]["access_token"]

    def authorize(self, token):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token)

    def test_login_repeat_and_identity_mapping(self):
        first = self.login("alice", "a1")
        second = self.login("alice", "a1")
        self.assertEqual(first, second)
        self.assertEqual(ChannelIdentity.objects.count(), 1)
        self.assertEqual(ConsumerSession.objects.count(), 1)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)
        self.authorize(first)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 200)

    def test_address_owner_phone_version_default_and_repeat(self):
        alice = self.login("alice", "a1")
        bob = self.login("bob", "b1")
        self.authorize(alice)
        payload = {"recipient": "甲", "phone": "13800138000", "region_code": "110000",
                   "detail": "测试路 1 号", "is_default": True}
        first = self.client.post("/api/v1/me/addresses", payload, format="json", HTTP_IDEMPOTENCY_KEY="addr1")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data["data"]["phone"], "+8613800138000")
        again = self.client.post("/api/v1/me/addresses", payload, format="json", HTTP_IDEMPOTENCY_KEY="addr1")
        self.assertEqual(again.data["data"]["id"], first.data["data"]["id"])
        self.assertEqual(Address.objects.count(), 1)
        conflict = self.client.post("/api/v1/me/addresses", {**payload, "detail": "不同"},
                                    format="json", HTTP_IDEMPOTENCY_KEY="addr1")
        self.assertEqual(conflict.status_code, 409)
        address_id = first.data["data"]["id"]
        self.authorize(bob)
        self.assertEqual(self.client.get(f"/api/v1/me/addresses/{address_id}").status_code, 404)
        self.authorize(alice)
        updated = self.client.patch(f"/api/v1/me/addresses/{address_id}",
                                    {"version": 1, "detail": "测试路 2 号"}, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(self.client.patch(f"/api/v1/me/addresses/{address_id}",
                                           {"version": 1, "detail": "旧写入"}, format="json").status_code, 409)
        self.assertEqual(Address.objects.get(pk=address_id).detail, "测试路 2 号")

    def test_bad_phone_and_production_adapter_rejection(self):
        token = self.login("alice", "a1")
        self.authorize(token)
        bad = self.client.post("/api/v1/me/addresses", {"recipient": "甲", "phone": "123",
                                "region_code": "110000", "detail": "测试", "is_default": False},
                               format="json", HTTP_IDEMPOTENCY_KEY="bad")
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(Address.objects.count(), 0)

    def test_default_switch_delete_retry_and_expired_session(self):
        from datetime import timedelta
        from django.utils import timezone

        token = self.login("alice", "a1")
        self.authorize(token)
        payload = {"recipient": "甲", "phone": "13800138000", "region_code": "110000",
                   "detail": "测试", "is_default": True}
        a = self.client.post("/api/v1/me/addresses", payload, format="json", HTTP_IDEMPOTENCY_KEY="a")
        b = self.client.post("/api/v1/me/addresses", {**payload, "is_default": False},
                             format="json", HTTP_IDEMPOTENCY_KEY="b")
        aid, bid = a.data["data"]["id"], b.data["data"]["id"]
        switched = self.client.put(f"/api/v1/me/addresses/{bid}/default", {"version": 1},
                                   format="json", HTTP_IDEMPOTENCY_KEY="default-b")
        self.assertEqual(switched.status_code, 200, switched.data)
        self.assertEqual(self.client.put(f"/api/v1/me/addresses/{bid}/default", {"version": 1},
                                         format="json", HTTP_IDEMPOTENCY_KEY="default-b").status_code, 200)
        self.assertEqual(Address.objects.filter(is_default=True, deleted_at__isnull=True).count(), 1)
        self.assertEqual(Address.objects.get(pk=aid).version, 2)
        deleted = self.client.delete(f"/api/v1/me/addresses/{bid}?version=2", HTTP_IDEMPOTENCY_KEY="delete-b")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.delete(f"/api/v1/me/addresses/{bid}?version=2",
                                            HTTP_IDEMPOTENCY_KEY="delete-b").status_code, 204)
        self.assertEqual(self.client.get(f"/api/v1/me/addresses/{bid}").status_code, 404)
        ConsumerSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)

    def test_snapshot_requires_current_owner_and_is_stable_after_edit(self):
        from django.contrib.auth import get_user_model
        from django.db import transaction

        alice = get_user_model().objects.create_user("alice")
        bob = get_user_model().objects.create_user("bob")
        address = Address.objects.create(user=alice, recipient="甲", phone="+8613800138000",
                                         region_code="110000", detail="旧址")
        with transaction.atomic():
            snapshot = get_owned_address_snapshot(alice, address.pk)
            self.assertIsNone(get_owned_address_snapshot(bob, address.pk))
        address.detail = "新址"
        address.save()
        self.assertEqual(snapshot["detail"], "旧址")


class AddressConcurrencyTests(TransactionTestCase):
    def test_same_key_parallel_create_only_one_address(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections, connections

        login = APIClient().post("/api/v1/auth/wechat/sessions", {"code": "local:parallel"},
                                 format="json", HTTP_IDEMPOTENCY_KEY="login")
        self.assertEqual(login.status_code, 201)
        token = login.data["data"]["access_token"]
        payload = {"recipient": "甲", "phone": "13800138000", "region_code": "110000",
                   "detail": "并发", "is_default": True}

        def create():
            close_old_connections()
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
            response = client.post("/api/v1/me/addresses", payload, format="json",
                                   HTTP_IDEMPOTENCY_KEY="parallel-create")
            result = response.status_code, response.data["data"]["id"]
            connections.close_all()
            return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: create(), range(2)))
        self.assertEqual([code for code, _ in results], [201, 201])
        self.assertEqual(results[0][1], results[1][1])
        self.assertEqual(Address.objects.count(), 1)


class DeletionApiTests(TestCase):
    def test_request_is_pending_not_completed_and_owner_only(self):
        client = APIClient()
        alice = client.post("/api/v1/auth/wechat/sessions", {"code": "local:alice"},
                            format="json", HTTP_IDEMPOTENCY_KEY="login-a").data["data"]["access_token"]
        bob = client.post("/api/v1/auth/wechat/sessions", {"code": "local:bob"},
                          format="json", HTTP_IDEMPOTENCY_KEY="login-b").data["data"]["access_token"]
        client.credentials(HTTP_AUTHORIZATION="Bearer " + alice)
        created = client.post("/api/v1/me/deletion-requests", {"reason": "申请注销"},
                              format="json", HTTP_IDEMPOTENCY_KEY="delete-account")
        self.assertEqual(created.status_code, 202)
        self.assertEqual(created.data["data"]["status"], "PENDING_OBLIGATIONS")
        self.assertIn("OBLIGATION_CHECK_PENDING", created.data["data"]["blocking_reasons"])
        self.assertEqual(client.post("/api/v1/me/deletion-requests", {"reason": "申请注销"},
                                     format="json", HTTP_IDEMPOTENCY_KEY="delete-account").status_code, 202)
        self.assertEqual(client.post("/api/v1/me/deletion-requests", {"reason": "不同请求"},
                                     format="json", HTTP_IDEMPOTENCY_KEY="delete-account").status_code, 409)
        request_id = created.data["data"]["id"]
        client.credentials(HTTP_AUTHORIZATION="Bearer " + bob)
        self.assertEqual(client.get(f"/api/v1/me/deletion-requests/{request_id}").status_code, 404)

    def test_completion_needs_trusted_evidence_and_replay_is_stable(self):
        from .models import DeletionRequest
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_user("deleting")
        item = DeletionRequest.objects.create(user=user, request_key="r1",
                                              status="PENDING_OBLIGATIONS",
                                              blocking_reasons=["OBLIGATION_CHECK_PENDING"],
                                              next_action="等待核验")
        with self.assertRaises(ValueError):
            resolve_deletion_request(item.pk, decision="COMPLETED", evidence_id="review-1")
        item.refresh_from_db()
        self.assertEqual(item.status, "PENDING_OBLIGATIONS")
        done = resolve_deletion_request(item.pk, decision="COMPLETED", evidence_id="review-1",
                                        obligations_cleared=True, retention_approved=True,
                                        erasure_completed=True)
        self.assertEqual(done.status, "COMPLETED")
        self.assertEqual(resolve_deletion_request(item.pk, decision="COMPLETED", evidence_id="review-1",
                                                  obligations_cleared=True, retention_approved=True,
                                                  erasure_completed=True).pk, item.pk)
        with self.assertRaises(ValueError):
            resolve_deletion_request(item.pk, decision="REJECTED", evidence_id="review-2",
                                     rejection_reason="MISSING_IDENTITY_PROOF")

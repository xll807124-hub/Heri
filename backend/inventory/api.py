import hashlib
import json
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from foundation.permissions import check_employee_permission
from catalog.public import sku_exists
from identity.api import error
from staff.api import StaffView, valid_key

from .models import InventoryBalance, InventoryLedger, InventoryRequest
from .operations import InventoryConflict, adjust, availability, receive


def ledger_response(ledger):
    balance = InventoryBalance.objects.get(sku_id=ledger.sku_id)
    return {"data": {"ledger_id": str(ledger.pk), "balance": balance.on_hand,
                     "reserved": balance.reserved, "version": balance.version},
            "request_id": uuid.uuid4().hex}


class AvailabilityView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, sku_id):
        if len(sku_id) > 100:
            return error("INVALID_INPUT", 422)
        return Response({"data": availability(sku_id), "request_id": uuid.uuid4().hex})


class StaffInventoryView(StaffView):
    def get(self, request, sku_id):
        with transaction.atomic():
            if check_employee_permission(request.user, "inventory.read", "sku", sku_id) is None:
                return error("PERMISSION_DENIED", 403)
            info = availability(sku_id)
            ledgers = list(InventoryLedger.objects.filter(sku_id=sku_id).order_by("-id")[:20])
        info["recent_ledger"] = [{"id": str(row.pk), "kind": row.kind,
                                  "delta_on_hand": row.delta_on_hand,
                                  "delta_reserved": row.delta_reserved} for row in ledgers]
        return Response({"data": info, "request_id": uuid.uuid4().hex})


class StaffInventoryMutationView(StaffView):
    operation = None

    def post(self, request):
        if not isinstance(request.data, dict):
            return error("INVALID_INPUT", 422)
        key = valid_key(request)
        data = request.data
        if not key:
            return error("INVALID_INPUT", 422)
        if self.operation == "receipt":
            required = {"sku_id", "quantity", "source_ref", "version"}
            if set(data) != required or type(data.get("quantity")) is not int or data["quantity"] <= 0 or type(data.get("version")) is not int:
                return error("INVALID_INPUT", 422)
            reference = data["source_ref"]
        else:
            required = {"sku_id", "delta", "reason", "approved_ref", "version"}
            if set(data) != required or type(data.get("delta")) is not int or data["delta"] == 0 or type(data.get("version")) is not int:
                return error("INVALID_INPUT", 422)
            reference = data["approved_ref"]
            if not isinstance(data["reason"], str) or not 1 <= len(data["reason"]) <= 200:
                return error("INVALID_INPUT", 422)
        sku_id = data["sku_id"]
        if not isinstance(sku_id, str) or not 1 <= len(sku_id) <= 100 or not isinstance(reference, str) or not 1 <= len(reference) <= 200:
            return error("INVALID_INPUT", 422)
        # The catalog writer does not exist yet. Only marked local fixtures may
        # enter through HTTP; real SKU writes wait for catalog lookup integration.
        if not sku_exists(sku_id) and not (settings.APP_ENV == "development" and sku_id.startswith("fixture:")):
            return error("SKU_VALIDATION_UNAVAILABLE", 409)
        payload_digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if check_employee_permission(request.user, "inventory.write", "sku", sku_id) is None:
                return error("PERMISSION_DENIED", 403)
            prior = InventoryRequest.objects.select_for_update().filter(
                actor_id=str(request.user.pk), operation=self.operation, key=key).first()
            if prior:
                if prior.digest != payload_digest:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                ledger = InventoryLedger.objects.get(pk=prior.result_id)
                return Response(ledger_response(ledger), status=201)
            try:
                if self.operation == "receipt":
                    ledger = receive(sku_id, data["quantity"], reference, data["version"], request.user)
                else:
                    ledger = adjust(sku_id, data["delta"], data["reason"], reference,
                                    data["version"], request.user)
            except InventoryConflict as exc:
                return error("INVENTORY_CONFLICT", 409, str(exc))
            if ledger is None:
                return error("PERMISSION_DENIED", 403)
            InventoryRequest.objects.create(actor_id=str(request.user.pk), operation=self.operation,
                                            key=key, digest=payload_digest, result_id=str(ledger.pk))
            return Response(ledger_response(ledger), status=201)


class StaffReceiptView(StaffInventoryMutationView):
    operation = "receipt"


class StaffAdjustmentView(StaffInventoryMutationView):
    operation = "adjustment"

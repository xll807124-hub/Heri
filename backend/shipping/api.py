import hashlib
import json
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.dateparse import parse_datetime
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from foundation.permissions import check_employee_permission
from catalog.public import published_price_fen, sku_exists
from identity.api import error
from staff.api import StaffView, valid_key

from .models import PickupPoint, ShippingRequest, ShippingTemplate
from .operations import ShippingConflict, eligible_points, quote_shipping, region_eligibility, save_point, save_template, validate_point, validate_template


def _response(id_value, version, status):
    return Response({"data": {"id": str(id_value), "version": version}, "request_id": uuid.uuid4().hex}, status=status)


class RegionAvailabilityView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, region_code):
        sku_ids = request.query_params.getlist("sku_ids")
        quantities = request.query_params.getlist("quantity")
        if len(region_code) > 20 or (quantities and len(quantities) != len(sku_ids)):
            return error("INVALID_INPUT", 422)
        try:
            if quantities and any(int(value) <= 0 for value in quantities):
                return error("INVALID_INPUT", 422)
            result = region_eligibility(region_code, sku_ids)
        except (ValueError, TypeError):
            return error("INVALID_INPUT", 422)
        return Response({"data": result, "request_id": uuid.uuid4().hex})


class ShippingQuoteView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        if not isinstance(data, dict) or set(data) != {"sku_items", "region_code"} or not isinstance(data["region_code"], str) or len(data["region_code"]) > 20:
            return error("INVALID_INPUT", 422)
        items = data["sku_items"]
        if not isinstance(items, list) or any(not isinstance(item, dict) or not isinstance(item.get("sku_id"), str) for item in items):
            return error("INVALID_INPUT", 422)
        prices = settings.SHIPPING_FIXTURE_PRICES_FEN
        def price_lookup(sku_id):
            if settings.APP_ENV == "development" and sku_id.startswith("fixture:"):
                return prices.get(sku_id)
            return published_price_fen(sku_id)
        try:
            result = quote_shipping(data["region_code"], items, price_lookup)
        except ShippingConflict:
            return error("CATALOG_PRICE_UNAVAILABLE", 409)
        except (ValueError, TypeError):
            return error("INVALID_INPUT", 422)
        if not result["eligible"]:
            return Response({"code": "NO_COMMON_FULFILLMENT", "message": "No common delivery method",
                             "details": {"reasons": result["reasons"], "rule_version": result["rule_version"]},
                             "request_id": uuid.uuid4().hex}, status=422)
        return Response({"data": result, "request_id": uuid.uuid4().hex})


class PickupPointsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            page = int(request.query_params.get("page", "1"))
            size = int(request.query_params.get("page_size", "20"))
        except ValueError:
            return error("INVALID_INPUT", 422)
        if page < 1 or not 1 <= size <= 100:
            return error("INVALID_INPUT", 422)
        sku_ids = request.query_params.getlist("sku_ids")
        at_raw = request.query_params.get("at")
        at = parse_datetime(at_raw) if at_raw else None
        if at_raw and (at is None or at.tzinfo is None):
            return error("INVALID_INPUT", 422)
        try:
            points = eligible_points(sku_ids, at)
        except (ValueError, TypeError):
            return error("INVALID_INPUT", 422)
        start = (page - 1) * size
        chunk = points[start:start + size + 1]
        data = [{"id": str(point.pk), "address": point.address, "hours": point.hours,
                 "contact": point.contact, "version": point.version, "active": point.active}
                for point in chunk[:size]]
        return Response({"data": {"items": data, "page": page, "has_next": len(chunk) > size},
                         "request_id": uuid.uuid4().hex})


class StaffShippingWriteView(StaffView):
    kind = None

    @transaction.atomic
    def get(self, request, id=None):
        permission_code = "shipping.config.read" if self.kind == "template" else "pickup.config.read"
        resource_type = "shipping_template" if self.kind == "template" else "pickup_point"
        if check_employee_permission(request.user, permission_code, resource_type, str(id or "*")) is None:
            return error("PERMISSION_DENIED", 403)
        model = ShippingTemplate if self.kind == "template" else PickupPoint
        if id is not None:
            row = model.objects.filter(pk=id).first()
            return Response({"data": self._read_row(row), "request_id": uuid.uuid4().hex}) if row else error("CONFIG_NOT_FOUND", 404)
        if set(request.query_params) - {"page", "page_size"}:
            return error("INVALID_INPUT", 422)
        try:
            page = int(request.query_params.get("page", "1"))
            size = int(request.query_params.get("page_size", "20"))
        except (TypeError, ValueError):
            return error("INVALID_INPUT", 422)
        if not 1 <= page <= 1000 or not 1 <= size <= 100:
            return error("INVALID_INPUT", 422)
        rows = list(model.objects.order_by("pk")[(page - 1) * size:page * size + 1])
        return Response({"data": {"items": [self._read_row(row) for row in rows[:size]], "page": page,
                                  "has_next": len(rows) > size}, "request_id": uuid.uuid4().hex})

    def _read_row(self, row):
        if self.kind == "template":
            return {"id": str(row.pk), "version": row.version, "regions": row.regions,
                    "base_fen": row.base_fen, "free_threshold_fen": row.free_threshold_fen,
                    "eligible_sku_ids": row.eligible_sku_ids}
        return {"id": str(row.pk), "version": row.version, "address": row.address,
                "hours": row.hours, "contact": row.contact,
                "eligible_sku_ids": row.eligible_sku_ids, "active": row.active}

    def post(self, request, id=None):
        if id is not None:
            return error("METHOD_NOT_ALLOWED", 405)
        return self._save(request, None)

    def put(self, request, id=None):
        if id is None:
            return error("METHOD_NOT_ALLOWED", 405)
        return self._save(request, id)

    def _save(self, request, item_id):
        data = request.data
        if not isinstance(data, dict):
            return error("INVALID_INPUT", 422)
        key = valid_key(request)
        if not key:
            return error("INVALID_INPUT", 422)
        values = dict(data)
        version = values.pop("version", None)
        if (item_id is None and version is not None) or (item_id is not None and (type(version) is not int or version < 1)):
            return error("INVALID_INPUT", 422)
        try:
            (validate_template if self.kind == "template" else validate_point)(values)
        except (ValueError, TypeError):
            return error("INVALID_INPUT", 422)
        if any(not sku_exists(sku) and not (settings.APP_ENV == "development" and sku.startswith("fixture:"))
               for sku in values["eligible_sku_ids"]):
            return error("SKU_VALIDATION_UNAVAILABLE", 409)
        permission_code = "shipping.config.write" if self.kind == "template" else "pickup.config.write"
        resource_type = "shipping_template" if self.kind == "template" else "pickup_point"
        operation = self.kind + (".create" if item_id is None else ".update")
        payload_digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if check_employee_permission(request.user, permission_code, resource_type, str(item_id or "*")) is None:
                return error("PERMISSION_DENIED", 403)
            prior = ShippingRequest.objects.select_for_update().filter(
                actor=request.user, operation=operation, key=key).first()
            if prior:
                if prior.digest != payload_digest:
                    return error("IDEMPOTENCY_CONFLICT", 409)
                return _response(prior.result_id, prior.result_version, 201 if item_id is None else 200)
            try:
                if self.kind == "template":
                    result = save_template(request.user, values, template_id=item_id, expected_version=version)
                else:
                    result = save_point(request.user, values, point_id=item_id, expected_version=version)
            except ShippingConflict:
                return error("VERSION_OR_REGION_CONFLICT", 409)
            if result is None:
                return error("PERMISSION_DENIED", 403)
            ShippingRequest.objects.create(actor=request.user, operation=operation, key=key,
                                           digest=payload_digest, result_id=str(result.pk),
                                           result_version=result.version)
            return _response(result.pk, result.version, 201 if item_id is None else 200)


class StaffTemplatesView(StaffShippingWriteView):
    kind = "template"


class StaffPointsView(StaffShippingWriteView):
    kind = "point"

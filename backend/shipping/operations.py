import json
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from foundation.permissions import check_employee_permission

from .models import DeliveryRegion, PickupPoint, PickupPointVersion, ShippingTemplate, ShippingTemplateVersion


class ShippingConflict(ValueError):
    pass


def _strings(value, max_items=100):
    return isinstance(value, list) and len(value) <= max_items and all(
        isinstance(item, str) and 1 <= len(item) <= 100 for item in value) and len(set(value)) == len(value)


def validate_template(data):
    if set(data) != {"regions", "base_fen", "free_threshold_fen", "eligible_sku_ids"}:
        raise ValueError("invalid template fields")
    if not _strings(data["regions"]) or not data["regions"] or not all(re.fullmatch(r"\d{6}", x) for x in data["regions"]):
        raise ValueError("invalid regions")
    if not _strings(data["eligible_sku_ids"]) or not data["eligible_sku_ids"]:
        raise ValueError("invalid eligible SKUs")
    for field in ("base_fen", "free_threshold_fen"):
        if type(data[field]) is not int or not 0 <= data[field] <= 10**9:
            raise ValueError("invalid shipping amount")
    return data


def validate_point(data):
    if set(data) != {"address", "hours", "contact", "eligible_sku_ids", "active"}:
        raise ValueError("invalid point fields")
    if not isinstance(data["address"], str) or not 1 <= len(data["address"]) <= 500:
        raise ValueError("invalid point address")
    if not isinstance(data["contact"], str) or not 1 <= len(data["contact"]) <= 100:
        raise ValueError("invalid point contact")
    if not _strings(data["eligible_sku_ids"]) or not data["eligible_sku_ids"] or type(data["active"]) is not bool:
        raise ValueError("invalid point eligibility")
    hours = data["hours"]
    if not isinstance(hours, dict) or set(hours) - set("0123456") or (data["active"] and not hours):
        raise ValueError("invalid business hours")
    for slots in hours.values():
        if not isinstance(slots, list) or len(slots) > 4:
            raise ValueError("invalid business hours")
        for slot in slots:
            if not isinstance(slot, list) or len(slot) != 2 or not all(isinstance(x, str) for x in slot):
                raise ValueError("invalid business hours")
            try:
                start = datetime.strptime(slot[0], "%H:%M").time()
                end = datetime.strptime(slot[1], "%H:%M").time()
            except ValueError as exc:
                raise ValueError("invalid business hours") from exc
            if start >= end:
                raise ValueError("invalid business hours")
    return data


def _lock_regions(regions):
    with connection.cursor() as cursor:
        for region in sorted(regions):
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["shipping-region:" + region])


def _event(kind, source_id, version, snapshot):
    with connection.cursor() as cursor:
        cursor.execute("""INSERT INTO transaction_outbox
          (event_id,source_module,source_id,source_version,event_type,business_key,payload)
          VALUES (%s,'shipping',%s,%s,%s,%s,%s::jsonb)""",
          [str(uuid.uuid4()), str(source_id), version, f"shipping.{kind}.changed",
           f"{kind}:{source_id}:{version}", json.dumps({"id": str(source_id), "version": version})])


def save_template(employee, data, *, template_id=None, expected_version=None):
    validate_template(data)
    with transaction.atomic():
        if check_employee_permission(employee, "shipping.config.write", "shipping_template", str(template_id or "*")) is None:
            return None
        old_regions = set()
        if template_id is not None:
            template = ShippingTemplate.objects.select_for_update().filter(pk=template_id).first()
            if not template:
                raise ShippingConflict("template not found")
            if template.version != expected_version:
                raise ShippingConflict("template version conflict")
            old_regions = set(template.regions)
        else:
            template = None
        _lock_regions(old_regions | set(data["regions"]))
        if DeliveryRegion.objects.filter(region_code__in=data["regions"]).exclude(template_id=template_id).exists():
            raise ShippingConflict("region belongs to another template")
        if template is None:
            template = ShippingTemplate.objects.create(**data)
        else:
            for field, value in data.items():
                setattr(template, field, value)
            template.version += 1
            template.save()
            DeliveryRegion.objects.filter(template=template).exclude(region_code__in=data["regions"]).delete()
        for region in data["regions"]:
            DeliveryRegion.objects.get_or_create(region_code=region, defaults={"template": template})
        snapshot = {**data, "version": template.version}
        ShippingTemplateVersion.objects.create(template=template, version=template.version, snapshot=snapshot)
        _event("template", template.pk, template.version, snapshot)
        return template


def save_point(employee, data, *, point_id=None, expected_version=None):
    validate_point(data)
    with transaction.atomic():
        if check_employee_permission(employee, "pickup.config.write", "pickup_point", str(point_id or "*")) is None:
            return None
        if point_id is None:
            point = PickupPoint.objects.create(**data)
        else:
            point = PickupPoint.objects.select_for_update().filter(pk=point_id).first()
            if not point:
                raise ShippingConflict("pickup point not found")
            if point.version != expected_version:
                raise ShippingConflict("pickup point version conflict")
            for field, value in data.items():
                setattr(point, field, value)
            point.version += 1
            point.save()
        snapshot = {**data, "version": point.version}
        PickupPointVersion.objects.create(point=point, version=point.version, snapshot=snapshot)
        _event("point", point.pk, point.version, snapshot)
        return point


def region_eligibility(region_code, sku_ids):
    if not _strings(sku_ids) or not sku_ids:
        raise ValueError("invalid SKU IDs")
    region = DeliveryRegion.objects.select_related("template").filter(region_code=region_code).first()
    if not region:
        return {"eligible": False, "reason_codes": ["REGION_UNAVAILABLE"], "config_version": None}
    eligible = set(sku_ids).issubset(region.template.eligible_sku_ids)
    return {"eligible": eligible, "reason_codes": [] if eligible else ["SKU_NOT_DELIVERABLE"],
            "config_version": region.template.version}


def has_common_delivery_region(sku_ids):
    """Published catalog eligibility read; no write to catalog or inventory."""
    if not _strings(sku_ids) or not sku_ids:
        return False
    wanted = set(sku_ids)
    return any(wanted.issubset(region.template.eligible_sku_ids)
               for region in DeliveryRegion.objects.select_related("template").all())


def quote_shipping(region_code, items, price_lookup):
    if not isinstance(items, list) or not items or len(items) > 100:
        raise ValueError("invalid items")
    sku_ids = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"sku_id", "quantity"} or type(item["quantity"]) is not int or not 1 <= item["quantity"] <= 1000:
            raise ValueError("invalid item")
        sku_ids.append(item["sku_id"])
    eligibility = region_eligibility(region_code, list(dict.fromkeys(sku_ids)))
    if not eligibility["eligible"]:
        return {"eligible": False, "shipping_fen": None, "rule_version": eligibility["config_version"],
                "reasons": eligibility["reason_codes"]}
    region = DeliveryRegion.objects.select_related("template").get(region_code=region_code)
    subtotal = 0
    for item in items:
        price = price_lookup(item["sku_id"])
        if type(price) is not int or price <= 0:
            raise ShippingConflict("catalog price unavailable")
        subtotal += price * item["quantity"]
        if subtotal > 10**12:
            raise ValueError("shipping subtotal too large")
    template = region.template
    shipping_fen = 0 if subtotal >= template.free_threshold_fen else template.base_fen
    return {"eligible": True, "shipping_fen": shipping_fen,
            "rule_version": template.version, "reasons": []}


def pickup_open(point, at=None):
    at = at or timezone.now()
    if timezone.is_naive(at):
        raise ValueError("aware time required")
    local = at.astimezone(ZoneInfo("Asia/Shanghai"))
    return any(datetime.strptime(start, "%H:%M").time() <= local.time() < datetime.strptime(end, "%H:%M").time()
               for start, end in point.hours.get(str(local.weekday()), []))


def eligible_points(sku_ids, at=None):
    if not _strings(sku_ids) or not sku_ids:
        raise ValueError("invalid SKU IDs")
    points = list(PickupPoint.objects.filter(active=True).order_by("id")[:1001])
    if len(points) > 1000:
        raise ValueError("too many active pickup points")
    return [point for point in points
            if set(sku_ids).issubset(point.eligible_sku_ids) and pickup_open(point, at)]

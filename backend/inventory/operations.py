import hashlib
import json
import uuid

from django.db import connection, transaction

from foundation.permissions import check_employee_permission

from .models import InventoryBalance, InventoryLedger, InventoryReservation


class InventoryConflict(ValueError):
    pass


def _checksum(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _locked_balance(sku_id, *, create=False):
    if create:
        InventoryBalance.objects.get_or_create(sku_id=sku_id)
    return InventoryBalance.objects.select_for_update().filter(sku_id=sku_id).first()


def _lock_business_key(kind, key):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"inventory:{kind}:{key}"])


def _append(balance, kind, business_key, delta_on_hand, delta_reserved, actor_type, actor_id):
    ledger = InventoryLedger.objects.create(
        sku_id=balance.sku_id, kind=kind, business_key=business_key,
        delta_on_hand=delta_on_hand, delta_reserved=delta_reserved,
        balance_version=balance.version, actor_type=actor_type, actor_id=str(actor_id),
    )
    with connection.cursor() as cursor:
        cursor.execute("""INSERT INTO transaction_outbox
          (event_id,source_module,source_id,source_version,event_type,business_key,payload)
          VALUES (%s,'inventory',%s,%s,%s,%s,%s::jsonb)""",
          [str(uuid.uuid4()), balance.sku_id, balance.version, f"inventory.{kind}",
           f"{kind}:{business_key}", json.dumps({"ledger_id": ledger.pk, "sku_id": balance.sku_id})])
    return ledger


def receive(sku_id, quantity, source_ref, expected_version, employee):
    if not sku_id or not source_ref or type(quantity) is not int or quantity <= 0 or type(expected_version) is not int:
        raise ValueError("invalid receipt")
    with transaction.atomic():
        if check_employee_permission(employee, "inventory.write", "sku", sku_id) is None:
            return None  # Commit denial audit; caller maps None to HTTP 403.
        _lock_business_key("receipt", source_ref)
        balance = _locked_balance(sku_id, create=True)
        prior = InventoryLedger.objects.filter(kind="receipt", business_key=source_ref).first()
        if prior:
            if prior.sku_id != sku_id or prior.delta_on_hand != quantity:
                raise InventoryConflict("receipt key conflict")
            return prior
        current = 0 if balance.on_hand == 0 and balance.version == 1 else balance.version
        if expected_version != current:
            raise InventoryConflict("balance version conflict")
        balance.on_hand += quantity
        balance.version += 1
        balance.save(update_fields=["on_hand", "version"])
        return _append(balance, "receipt", source_ref, quantity, 0, "employee", employee.pk)


def adjust(sku_id, delta, reason, approval_ref, expected_version, employee):
    if not sku_id or not approval_ref or not reason or type(delta) is not int or delta == 0 or type(expected_version) is not int:
        raise ValueError("invalid adjustment")
    with transaction.atomic():
        if check_employee_permission(employee, "inventory.write", "sku", sku_id) is None:
            return None  # Commit denial audit; caller maps None to HTTP 403.
        _lock_business_key("adjustment", approval_ref)
        balance = _locked_balance(sku_id)
        if not balance:
            raise InventoryConflict("balance missing")
        prior = InventoryLedger.objects.filter(kind="adjustment", business_key=approval_ref).first()
        if prior:
            if prior.sku_id != sku_id or prior.delta_on_hand != delta:
                raise InventoryConflict("adjustment key conflict")
            return prior
        if balance.version != expected_version:
            raise InventoryConflict("balance version conflict")
        if balance.on_hand + delta < balance.reserved:
            raise InventoryConflict("adjustment would consume reservations")
        balance.on_hand += delta
        balance.version += 1
        balance.save(update_fields=["on_hand", "version"])
        return _append(balance, "adjustment", approval_ref, delta, 0, "employee", employee.pk)


def reserve(sku_id, quantity, order_id, request_key):
    if not sku_id or not order_id or not request_key or type(quantity) is not int or quantity <= 0:
        raise ValueError("invalid reservation")
    request_digest = _checksum([sku_id, quantity, order_id])
    with transaction.atomic():
        balance = _locked_balance(sku_id)
        if not balance:
            raise InventoryConflict("balance missing")
        prior = InventoryReservation.objects.select_for_update().filter(order_id=order_id, sku_id=sku_id).first()
        if prior:
            if prior.request_key != request_key or prior.request_digest != request_digest:
                raise InventoryConflict("reservation key conflict")
            return prior
        if balance.on_hand - balance.reserved < quantity:
            raise InventoryConflict("insufficient available")
        reservation = InventoryReservation.objects.create(
            order_id=order_id, sku_id=sku_id, quantity=quantity,
            request_key=request_key, request_digest=request_digest,
        )
        balance.reserved += quantity
        balance.version += 1
        balance.save(update_fields=["reserved", "version"])
        _append(balance, "reserve", str(reservation.pk), 0, quantity, "system", order_id)
        return reservation


def _terminal(reservation_id, fact_ref, target):
    if not fact_ref or target not in {"CONFIRMED", "RELEASED"}:
        raise ValueError("trusted fact reference required")
    with transaction.atomic():
        probe = InventoryReservation.objects.get(pk=reservation_id)
        balance = _locked_balance(probe.sku_id)
        reservation = InventoryReservation.objects.select_for_update().get(pk=reservation_id)
        if reservation.state == target and reservation.terminal_fact_ref == fact_ref:
            return reservation
        if reservation.state != "RESERVED":
            raise InventoryConflict("contradictory terminal fact")
        if target == "CONFIRMED":
            balance.on_hand -= reservation.quantity
        balance.reserved -= reservation.quantity
        balance.version += 1
        balance.save(update_fields=["on_hand", "reserved", "version"])
        reservation.state = target
        reservation.terminal_fact_ref = fact_ref
        reservation.version += 1
        reservation.save(update_fields=["state", "terminal_fact_ref", "version"])
        _append(balance, "confirm" if target == "CONFIRMED" else "release", str(reservation.pk),
                -reservation.quantity if target == "CONFIRMED" else 0,
                -reservation.quantity, "system", fact_ref)
        return reservation


def confirm(reservation_id, payment_fact_ref):
    return _terminal(reservation_id, payment_fact_ref, "CONFIRMED")


def release(reservation_id, trusted_close_fact_ref):
    return _terminal(reservation_id, trusted_close_fact_ref, "RELEASED")


def availability(sku_id):
    balance = InventoryBalance.objects.filter(sku_id=sku_id).first()
    if not balance:
        return {"sku_id": sku_id, "available": 0, "reserved": 0,
                "stock_status": "UNAVAILABLE", "version": 0}
    available_qty = balance.on_hand - balance.reserved
    return {"sku_id": sku_id, "available": available_qty, "reserved": balance.reserved,
            "stock_status": "IN_STOCK" if available_qty > 0 else "OUT_OF_STOCK",
            "version": balance.version}

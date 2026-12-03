from django.db import models
from django.db.models import F, Q


class InventoryBalance(models.Model):
    sku_id = models.CharField(max_length=100, unique=True)
    on_hand = models.PositiveBigIntegerField(default=0)
    reserved = models.PositiveBigIntegerField(default=0)
    version = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(reserved__lte=F("on_hand")), name="inventory_reserved_not_over_balance")]


class InventoryReservation(models.Model):
    order_id = models.CharField(max_length=100)
    sku_id = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField()
    request_key = models.CharField(max_length=128)
    request_digest = models.CharField(max_length=64)
    state = models.CharField(max_length=20, default="RESERVED")
    terminal_fact_ref = models.CharField(max_length=200, blank=True)
    version = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order_id", "sku_id"], name="inventory_reservation_unique_order_sku"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="inventory_reservation_positive_qty"),
            models.CheckConstraint(condition=Q(state__in=["RESERVED", "CONFIRMED", "RELEASED"]), name="inventory_reservation_valid_state"),
        ]


class InventoryLedger(models.Model):
    sku_id = models.CharField(max_length=100)
    kind = models.CharField(max_length=30)
    business_key = models.CharField(max_length=200)
    delta_on_hand = models.BigIntegerField(default=0)
    delta_reserved = models.BigIntegerField(default=0)
    balance_version = models.PositiveBigIntegerField()
    actor_type = models.CharField(max_length=20)
    actor_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "business_key"], name="inventory_ledger_unique_business_action")]


class InventoryRequest(models.Model):
    actor_id = models.CharField(max_length=100)
    operation = models.CharField(max_length=40)
    key = models.CharField(max_length=128)
    digest = models.CharField(max_length=64)
    result_id = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor_id", "operation", "key"], name="inventory_request_unique_actor_action_key")]

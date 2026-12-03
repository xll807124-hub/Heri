from django.conf import settings
from django.db import models


class ShippingTemplate(models.Model):
    regions = models.JSONField(default=list)
    base_fen = models.PositiveBigIntegerField()
    free_threshold_fen = models.PositiveBigIntegerField()
    eligible_sku_ids = models.JSONField(default=list)
    version = models.PositiveBigIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class DeliveryRegion(models.Model):
    region_code = models.CharField(max_length=20, unique=True)
    template = models.ForeignKey(ShippingTemplate, on_delete=models.PROTECT)


class ShippingTemplateVersion(models.Model):
    template = models.ForeignKey(ShippingTemplate, on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField()
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["template", "version"], name="shipping_template_unique_version")]


class PickupPoint(models.Model):
    address = models.CharField(max_length=500)
    hours = models.JSONField(default=dict)
    contact = models.CharField(max_length=100)
    eligible_sku_ids = models.JSONField(default=list)
    active = models.BooleanField(default=True)
    version = models.PositiveBigIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PickupPointVersion(models.Model):
    point = models.ForeignKey(PickupPoint, on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField()
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["point", "version"], name="pickup_point_unique_version")]


class ShippingRequest(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    operation = models.CharField(max_length=50)
    key = models.CharField(max_length=128)
    digest = models.CharField(max_length=64)
    result_id = models.CharField(max_length=100)
    result_version = models.PositiveBigIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor", "operation", "key"], name="shipping_request_unique_actor_operation_key")]

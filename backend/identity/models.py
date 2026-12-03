from django.conf import settings
from django.db import models
from django.db.models import Q


class ChannelIdentity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    channel = models.CharField(max_length=20)
    appid = models.CharField(max_length=100)
    openid = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["channel", "appid", "openid"], name="identity_unique_channel_subject")]


class PhoneIdentity(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    normalized_phone = models.CharField(max_length=14, unique=True)
    password_hash = models.CharField(max_length=128, blank=True)


class PhoneCode(models.Model):
    challenge_id = models.UUIDField(unique=True)
    phone_hash = models.CharField(max_length=64)
    purpose = models.CharField(max_length=20)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True)
    delivery_state = models.CharField(max_length=20, default="PENDING_SEND")
    source_hash = models.CharField(max_length=64)
    device_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["phone_hash", "purpose", "created_at"], name="phone_code_phone_time"),
            models.Index(fields=["source_hash", "created_at"], name="phone_code_source_time"),
            models.Index(fields=["device_hash", "created_at"], name="phone_code_device_time"),
        ]


class ConsumerSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)


class Address(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    recipient = models.CharField(max_length=100)
    phone = models.CharField(max_length=14)
    region_code = models.CharField(max_length=20)
    detail = models.CharField(max_length=500)
    is_default = models.BooleanField(default=False)
    version = models.PositiveBigIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user"], condition=Q(is_default=True, deleted_at__isnull=True), name="address_one_active_default")]


class IdentityRequest(models.Model):
    subject = models.CharField(max_length=100)
    operation = models.CharField(max_length=50)
    key = models.CharField(max_length=128)
    digest = models.CharField(max_length=64)
    result_id = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["subject", "operation", "key"], name="identity_request_unique_key")]


class DeletionRequest(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_key = models.CharField(max_length=128)
    reason = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=30, default="PENDING_OBLIGATIONS")
    blocking_reasons = models.JSONField(default=list)
    next_action = models.CharField(max_length=200)
    decision_evidence = models.CharField(max_length=200, blank=True)
    resolved_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "request_key"], name="deletion_unique_user_key"),
            models.UniqueConstraint(fields=["user"], condition=Q(status__in=["RECEIVED", "PENDING_OBLIGATIONS"]), name="deletion_one_open_request"),
        ]

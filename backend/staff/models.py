from django.conf import settings
from django.db import models


class StaffSession(models.Model):
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    credential_hash = models.CharField(max_length=128)


class LoginThrottle(models.Model):
    account_hash = models.CharField(max_length=64, unique=True)
    failures = models.PositiveIntegerField(default=0)
    window_started_at = models.DateTimeField()
    locked_until = models.DateTimeField(null=True)


class StaffRequest(models.Model):
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    operation = models.CharField(max_length=50)
    key = models.CharField(max_length=128)
    digest = models.CharField(max_length=64)
    result_id = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "operation", "key"], name="staff_request_unique_key")]

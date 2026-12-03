from django.conf import settings
from django.db import models


class EmployeeGrant(models.Model):
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    permission_code = models.CharField(max_length=100)
    resource_type = models.CharField(max_length=100, default="*")
    resource_id = models.CharField(max_length=100, default="*")
    active = models.BooleanField(default=True)
    version = models.PositiveBigIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["employee", "permission_code", "resource_type", "resource_id"],
            name="employee_grant_unique_scope",
        )]


class AuditEntry(models.Model):
    actor_type = models.TextField()
    actor_id = models.TextField()
    action = models.TextField()
    resource_type = models.TextField()
    resource_id = models.TextField()
    authorization_version = models.BigIntegerField(null=True)
    decision = models.TextField()
    reason_code = models.TextField(null=True)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "audit_entry"

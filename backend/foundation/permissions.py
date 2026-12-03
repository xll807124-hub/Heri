from django.db import transaction
from django.utils import timezone

from .models import AuditEntry, EmployeeGrant


def check_employee_permission(employee, code, resource_type, resource_id):
    """Check current grant and audit the decision inside the caller's transaction.

    Sensitive actions must call this after entering transaction.atomic and before
    obtaining an external send qualification. Never cache the resulting grant.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("permission check requires transaction.atomic")
    grants = list(EmployeeGrant.objects.select_for_update().filter(
        employee=employee, permission_code=code, active=True,
        resource_type__in=[resource_type, "*"], resource_id__in=[str(resource_id), "*"],
    ).order_by("id")) if employee.is_authenticated and employee.is_active and employee.is_staff else []
    grant = next((g for g in grants if g.resource_type == resource_type and g.resource_id == str(resource_id)), None)
    grant = grant or next((g for g in grants if g.resource_type == resource_type and g.resource_id == "*"), None)
    grant = grant or next((g for g in grants if g.resource_type == "*" and g.resource_id == "*"), None)
    AuditEntry.objects.create(
        actor_type="employee", actor_id=str(employee.pk), action=code,
        resource_type=resource_type, resource_id=str(resource_id),
        authorization_version=grant.version if grant else None,
        decision="allow" if grant else "deny",
        reason_code=None if grant else "NO_CURRENT_GRANT", created_at=timezone.now(),
    )
    # Return denial so the caller can commit its audit row before returning 403.
    # The caller must not take any sensitive action when the result is None.
    return grant.version if grant else None


def revoke_employee_permission(grant_id):
    with transaction.atomic():
        grant = EmployeeGrant.objects.select_for_update().get(pk=grant_id)
        if grant.active:
            grant.active = False
            grant.version += 1
            grant.save(update_fields=["active", "version", "updated_at"])
        return grant.version


def check_resource_owner(user, owner_id, resource_type, resource_id):
    """Check a consumer resource against the authenticated server-side user."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("ownership check requires transaction.atomic")
    allowed = bool(user.is_authenticated and user.is_active and user.pk == owner_id)
    AuditEntry.objects.create(
        actor_type="consumer", actor_id=str(user.pk), action="resource.read",
        resource_type=resource_type, resource_id=str(resource_id),
        authorization_version=None, decision="allow" if allowed else "deny",
        reason_code=None if allowed else "NOT_OWNER", created_at=timezone.now(),
    )
    return allowed

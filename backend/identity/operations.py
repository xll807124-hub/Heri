from django.db import transaction
from django.utils import timezone

from foundation.permissions import check_resource_owner

from .models import Address, DeletionRequest


def get_owned_address_snapshot(user, address_id):
    """Return an immutable order input from the current address, inside caller transaction.

    The order application service must copy this result into its own order row
    before committing. Later address edits never update that historical copy.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("address snapshot requires transaction.atomic")
    address = Address.objects.select_for_update().filter(pk=address_id, deleted_at__isnull=True).first()
    if address is None or not check_resource_owner(user, address.user_id, "address", address_id):
        return None
    return {
        "address_id": str(address.pk), "version": address.version,
        "recipient": address.recipient, "phone": address.phone,
        "region_code": address.region_code, "detail": address.detail,
    }


def resolve_deletion_request(request_id, *, decision, evidence_id, obligations_cleared=False,
                             retention_approved=False, erasure_completed=False,
                             rejection_reason=""):
    """Internal review entry; callers must provide evidence from owning modules.

    This is intentionally not an HTTP operation. The future transaction
    orchestrator must obtain trusted obligation and retention decisions first.
    """
    if not evidence_id or len(evidence_id) > 200:
        raise ValueError("decision evidence is required")
    if decision not in {"COMPLETED", "REJECTED"}:
        raise ValueError("invalid deletion decision")
    if decision == "COMPLETED" and not (obligations_cleared and retention_approved and erasure_completed):
        raise ValueError("trusted obligation, retention and erasure evidence required")
    if decision == "REJECTED" and not rejection_reason:
        raise ValueError("rejection reason required")
    with transaction.atomic():
        item = DeletionRequest.objects.select_for_update().get(pk=request_id)
        if item.status in {"COMPLETED", "REJECTED"}:
            if item.status == decision and item.decision_evidence == evidence_id:
                return item
            raise ValueError("deletion decision already final")
        item.status = decision
        item.decision_evidence = evidence_id
        item.resolved_at = timezone.now()
        item.blocking_reasons = [] if decision == "COMPLETED" else [rejection_reason]
        item.next_action = "已完成" if decision == "COMPLETED" else "联系客服复核"
        item.save()
        return item

"""Per-organization reference numbers (e.g. PI-2026-0007)."""
from django.utils import timezone

from .models import Organization


def next_reference(model, organization_id, prefix: str) -> str:
    """
    Next per-organization reference. The organization row is locked so
    concurrent writes in one tenant cannot draw the same number; call inside a
    transaction.
    """
    Organization.objects.select_for_update().filter(pk=organization_id).first()
    year = timezone.now().year
    stem = f"{prefix}-{year}-"
    last = (
        model.objects.filter(organization_id=organization_id, reference_number__startswith=stem)
        .order_by('-reference_number').values_list('reference_number', flat=True).first()
    )
    seq = int(last.rsplit('-', 1)[-1]) + 1 if last else 1
    return f"{stem}{seq:04d}"

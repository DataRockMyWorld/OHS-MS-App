import hashlib
import logging

from celery import shared_task
from django.core.files.base import ContentFile

from .constants import PdfStatus, ReportEvent
from .models import ReportHistory, ReportSnapshot
from .pdf import render

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def render_snapshot_pdf(self, snapshot_id: str) -> None:
    """Render an approved snapshot's PDF once; the file and its SHA-256 never change after."""
    snapshot = ReportSnapshot.objects.select_related('report').get(pk=snapshot_id)
    if snapshot.pdf_status == PdfStatus.READY:
        return
    try:
        content = render(snapshot.data, draft=False)
    except Exception as exc:  # noqa: BLE001 - recorded on the snapshot and retried
        logger.exception('Monthly report PDF failed for snapshot %s', snapshot_id)
        snapshot.pdf_status, snapshot.pdf_error = PdfStatus.FAILED, str(exc)[:2000]
        snapshot.save(update_fields=['pdf_status', 'pdf_error'])
        raise self.retry(exc=exc)
    name = f"OHS-report-{snapshot.report.month:%Y-%m}-rev{snapshot.revision_number}.pdf"
    snapshot.pdf.save(name, ContentFile(content), save=False)
    snapshot.pdf_sha256 = hashlib.sha256(content).hexdigest()
    snapshot.pdf_status, snapshot.pdf_error = PdfStatus.READY, ''
    snapshot.save(update_fields=['pdf', 'pdf_sha256', 'pdf_status', 'pdf_error'])
    ReportHistory.objects.create(
        organization_id=snapshot.organization_id, report=snapshot.report, event=ReportEvent.PDF,
        comment=f'Rev {snapshot.revision_number} PDF generated (SHA-256 {snapshot.pdf_sha256[:12]}…).',
    )

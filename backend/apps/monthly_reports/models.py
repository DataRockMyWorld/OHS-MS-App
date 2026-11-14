import uuid

from django.conf import settings
from django.db import models

from .constants import PdfStatus, ReportEvent, ReportStatus


def snapshot_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/monthly-reports/{instance.report.month:%Y-%m}/{filename}"


class InputDefinition(models.Model):
    """A figure entered by hand each month (jobs completed, toolbox talks, hours worked…)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='report_inputs')
    code = models.SlugField(max_length=50)
    label = models.CharField(max_length=120)
    unit = models.CharField(max_length=20, default='count')
    help_text = models.CharField(max_length=255, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'label']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'code'], name='uniq_report_input_code'),
        ]

    def __str__(self):
        return self.label


class MonthlyInput(models.Model):
    """
    One month's value for an input. A missing row (or no value) means "not
    entered", never zero. "Not applicable" needs a reason.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    definition = models.ForeignKey(InputDefinition, on_delete=models.PROTECT, related_name='values')
    month = models.DateField(help_text='First day of the month')
    value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    not_applicable = models.BooleanField(default=False)
    na_reason = models.CharField(max_length=255, blank=True)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['definition', 'month'], name='uniq_input_per_month'),
            models.CheckConstraint(
                check=models.Q(value__isnull=True) | models.Q(not_applicable=False), name='input_value_or_na',
            ),
        ]


class MonthlyInputHistory(models.Model):
    """Every change to an input, so corrections at source stay traceable."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    input = models.ForeignKey(MonthlyInput, on_delete=models.CASCADE, related_name='history')
    value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    not_applicable = models.BooleanField(default=False)
    na_reason = models.CharField(max_length=255, blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class MonthlyReport(models.Model):
    """
    The organization's OHS report for one month. Figures are computed from the
    records (never typed into the report); the narrative is written by HSE.
    Approval freezes everything into a ReportSnapshot; a correction reopens
    the draft as the next revision.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='monthly_reports')
    month = models.DateField(help_text='First day of the month')
    status = models.CharField(max_length=10, choices=ReportStatus.choices, default=ReportStatus.DRAFT)
    # The revision being drafted, or the latest approved one.
    revision_number = models.PositiveSmallIntegerField(default=1)
    executive_summary = models.TextField(blank=True)
    activities = models.TextField(blank=True)
    resource_needs = models.TextField(blank=True)
    next_month = models.TextField(blank=True)
    correction_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-month']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'month'], name='uniq_report_per_month'),
        ]

    def __str__(self):
        return f"{self.month:%b %Y} report"


class ReportSnapshot(models.Model):
    """An approved revision: figures, narrative and PDF, frozen."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    report = models.ForeignKey(MonthlyReport, on_delete=models.CASCADE, related_name='snapshots')
    revision_number = models.PositiveSmallIntegerField()
    data = models.JSONField()
    correction_reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    approved_at = models.DateTimeField()
    pdf = models.FileField(upload_to=snapshot_upload_path, max_length=255, blank=True)
    pdf_sha256 = models.CharField(max_length=64, blank=True)
    pdf_status = models.CharField(max_length=10, choices=PdfStatus.choices, default=PdfStatus.PENDING)
    pdf_error = models.TextField(blank=True)

    class Meta:
        ordering = ['-revision_number']
        constraints = [
            models.UniqueConstraint(fields=['report', 'revision_number'], name='uniq_snapshot_revision'),
        ]


class ReportHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    report = models.ForeignKey(MonthlyReport, on_delete=models.CASCADE, related_name='history')
    event = models.CharField(max_length=20, choices=ReportEvent.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

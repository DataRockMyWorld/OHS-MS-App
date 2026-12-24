"""
Monthly OHS reports.

Rules:
- Figures are computed from the records (PIs, incidents, actions,
  investigations, documents) and from monthly inputs; they are never typed
  into the report. A wrong figure is corrected at its source.
- A missing input is "not entered", never zero. "Not applicable" needs a reason.
- Approval is blocked until the month has ended, every PI of the month has
  been reviewed, every input is entered or marked not applicable, and the
  executive summary is written.
- Approving freezes figures, narrative and league into a ReportSnapshot (Rev 1)
  and generates the PDF in the background. A correction reopens the draft as
  the next revision, with a reason; earlier snapshots stay unchanged.
- Drafts are the HSE Manager's (ohs.manage); members with reports.view see
  approved snapshots only.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.models import Notification, NotificationType
from apps.corrective_actions.models import CorrectiveAction
from apps.documents.constants import RevisionState, RevisionStatus
from apps.documents.models import Document, DocumentChangeRequest, DocumentRevision
from apps.documents.services import revision_states
from apps.incidents.models import Incident
from apps.investigations.models import Investigation
from apps.observations.constants import PIStatus
from apps.observations.models import PotentialIncident
from apps.observations.services import LeagueService, month_end, month_start
from apps.training.models import SessionAttendee, TrainingSession
from apps.training.services import gaps as training_gaps
from .constants import DEFAULT_INPUTS, HOURS_WORKED, RATE_BASIS_HOURS, RECORDABLE_TYPES, ReportEvent, ReportStatus
from .models import InputDefinition, MonthlyInput, MonthlyInputHistory, MonthlyReport, ReportHistory, ReportSnapshot

User = get_user_model()


class ReportServiceError(Exception):
    pass


class ReportPermissionError(ReportServiceError):
    pass


def _require_manager(user) -> None:
    if not user.has_capability(Capability.OHS_MANAGE):
        raise ReportPermissionError('Only the HSE Manager prepares and approves monthly reports.')


def parse_month(value: str) -> date:
    try:
        year, month = (int(part) for part in value.split('-'))
        return date(year, month, 1)
    except (AttributeError, TypeError, ValueError):
        raise ReportServiceError('Use a month in the form YYYY-MM.')


def _number(value):
    """JSON-safe number: Decimals become int or float."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def _history(report: MonthlyReport, event: str, actor, comment: str = '') -> None:
    ReportHistory.objects.create(
        organization_id=report.organization_id, report=report, event=event, actor=actor, comment=comment,
    )


# ── Monthly inputs ──────────────────────────────────────────────────────────────

class InputService:

    @staticmethod
    def definitions(organization_id, include_retired: bool = False):
        """The organization's inputs, creating GPS's defaults the first time."""
        qs = InputDefinition.objects.filter(organization_id=organization_id)
        if not qs.exists():
            InputDefinition.objects.bulk_create([
                InputDefinition(organization_id=organization_id, code=code, label=label, unit=unit, help_text=help_text,
                                order=i)
                for i, (code, label, unit, help_text) in enumerate(DEFAULT_INPUTS)
            ], ignore_conflicts=True)
        return qs if include_retired else qs.filter(is_active=True)

    @staticmethod
    @transaction.atomic
    def save_definition(*, organization_id, data: dict, by, definition: InputDefinition | None = None) -> InputDefinition:
        _require_manager(by)
        if definition is None:
            if not data.get('label', '').strip() or not data.get('code', '').strip():
                raise ReportServiceError('Give the input a name and a short code.')
            if InputDefinition.objects.filter(organization_id=organization_id, code=data['code']).exists():
                raise ReportServiceError('That code is already used.')
            return InputDefinition.objects.create(organization_id=organization_id, **data)
        data.pop('code', None)  # the code identifies the figure in approved snapshots
        for field, value in data.items():
            setattr(definition, field, value)
        definition.save()
        return definition

    @staticmethod
    @transaction.atomic
    def record(*, organization_id, definition: InputDefinition, month: date, value, not_applicable: bool,
               na_reason: str, by) -> MonthlyInput:
        """Enter, change or clear an input. Clearing makes it missing again (not zero)."""
        _require_manager(by)
        if definition.organization_id != organization_id:
            raise ReportServiceError('Input not found.')
        if month > month_start(timezone.localdate()):
            raise ReportServiceError('Inputs can be entered only for the current or past months.')
        if not_applicable:
            if not na_reason.strip():
                raise ReportServiceError('Say why it is not applicable this month.')
            value = None
        elif value is not None and value < 0:
            raise ReportServiceError('Enter zero or more.')
        entry, _ = MonthlyInput.objects.select_for_update().get_or_create(
            definition=definition, month=month,
            defaults={'organization_id': organization_id, 'entered_by': by},
        )
        entry.value, entry.not_applicable = value, not_applicable
        entry.na_reason = na_reason.strip() if not_applicable else ''
        entry.entered_by = by
        entry.save()
        MonthlyInputHistory.objects.create(
            organization_id=organization_id, input=entry, value=entry.value, not_applicable=entry.not_applicable,
            na_reason=entry.na_reason, changed_by=by,
        )
        return entry

    @staticmethod
    def for_month(organization_id, month: date) -> list[dict]:
        """Every active input (plus retired ones that have a value) and its state for the month."""
        entries = {
            e.definition_id: e for e in
            MonthlyInput.objects.filter(organization_id=organization_id, month=month).select_related('entered_by')
        }
        rows = []
        for d in InputService.definitions(organization_id, include_retired=True):
            entry = entries.get(d.id)
            if not d.is_active and entry is None:
                continue
            if entry and entry.not_applicable:
                state = 'not_applicable'
            elif entry and entry.value is not None:
                state = 'entered'
            else:
                state = 'missing'
            rows.append({
                'definition': str(d.id), 'code': d.code, 'label': d.label, 'unit': d.unit, 'help_text': d.help_text,
                'state': state, 'value': _number(entry.value) if entry else None,
                'na_reason': entry.na_reason if entry else '',
                'entered_by': entry.entered_by.full_name if entry and state != 'missing' else None,
                'updated_at': entry.updated_at.isoformat() if entry and state != 'missing' else None,
            })
        return rows


# ── Figures ─────────────────────────────────────────────────────────────────────

def _figure(key, group, label, value, unit='count', note=''):
    return {'key': key, 'group': group, 'label': label, 'value': _number(value), 'unit': unit, 'note': note}


def compute(organization_id, first: date) -> dict:
    """Figures, inputs and league for a month, from the records as they are now."""
    end = month_end(first)
    as_of = min(end, timezone.localdate())
    figures = []

    # Potential incidents (credit month = submission month)
    league_rows = LeagueService.rows(organization_id, first)
    league = LeagueService.summary(organization_id, first, league_rows)
    submitted = PotentialIncident.objects.filter(organization_id=organization_id, credit_month=first).count()
    figures += [
        _figure('pi_submitted', 'pis', 'PIs submitted', submitted),
        _figure('pi_accepted', 'pis', 'PIs accepted', league['accepted']),
        _figure('pi_unique_issues', 'pis', 'Unique issues', league['unique_issues']),
        _figure('pi_participation_pct', 'pis', 'PI participation', league['participation_pct'], 'percent',
                'Accepted up to each member’s target ÷ total target'),
        _figure('pi_members_on_target', 'pis', 'Members on target', league['members_meeting_target'], 'count',
                f"of {league['members_with_target']} with a target"),
    ]

    # Incidents, by date of incident
    incidents = Incident.objects.filter(
        organization_id=organization_id, is_deleted=False, date_of_incident__range=(first, end),
    ).aggregate(
        total=Count('id'),
        near_miss=Count('id', filter=Q(incident_type='near_miss')),
        first_aid=Count('id', filter=Q(incident_type='first_aid')),
        recordable=Count('id', filter=Q(incident_type__in=RECORDABLE_TYPES)),
        lti=Count('id', filter=Q(incident_type='lost_time_injury')),
        fatality=Count('id', filter=Q(incident_type='fatality')),
        property_damage=Count('id', filter=Q(incident_type='property_damage')),
        spill=Count('id', filter=Q(incident_type='environmental_spill')),
    )
    figures += [
        _figure('incidents_total', 'incidents', 'Incidents reported', incidents['total']),
        _figure('incidents_recordable', 'incidents', 'Recordable injuries', incidents['recordable'], 'count',
                'Injury, medical treatment, lost time or fatality; first aid excluded'),
        _figure('incidents_lti', 'incidents', 'Lost-time injuries', incidents['lti']),
        _figure('incidents_fatality', 'incidents', 'Fatalities', incidents['fatality']),
        _figure('incidents_first_aid', 'incidents', 'First-aid cases', incidents['first_aid']),
        _figure('incidents_near_miss', 'incidents', 'Near misses (incident reports)', incidents['near_miss']),
        _figure('incidents_property_damage', 'incidents', 'Property damage', incidents['property_damage']),
        _figure('incidents_spill', 'incidents', 'Environmental spills', incidents['spill']),
    ]

    # Rates need hours worked; without it they are missing, not zero.
    inputs = InputService.for_month(organization_id, first)
    hours = next((i for i in inputs if i['code'] == HOURS_WORKED and i['state'] == 'entered'), None)
    hours_value = hours['value'] if hours else None

    def rate(count):
        return round(count * RATE_BASIS_HOURS / hours_value, 2) if hours_value else None

    note = 'Per 1,000,000 hours worked' if hours_value else 'Needs hours worked'
    figures += [
        _figure('ltifr', 'rates', 'LTIFR', rate(incidents['lti']), 'rate', note),
        _figure('trifr', 'rates', 'TRIFR', rate(incidents['recordable']), 'rate', note),
    ]

    # Actions (shared tracker)
    actions = CorrectiveAction.objects.filter(organization_id=organization_id, is_deleted=False)
    open_at_end = actions.filter(created_at__date__lte=end).filter(
        Q(closed_at__isnull=True) | Q(closed_at__date__gt=end),
    )
    figures += [
        _figure('actions_raised', 'actions', 'Actions raised', actions.filter(created_at__date__range=(first, end)).count()),
        _figure('actions_closed', 'actions', 'Actions closed', actions.filter(closed_at__date__range=(first, end)).count()),
        _figure('actions_open', 'actions', 'Actions open at month end', open_at_end.count()),
        # Past target and not completed, as of month end (for the month in
        # progress, as of today). Completed work awaiting verification isn't overdue.
        _figure('actions_overdue', 'actions', 'Actions overdue at month end', open_at_end.filter(
            Q(completed_at__isnull=True) | Q(completed_at__date__gt=as_of), target_date__lt=as_of,
        ).count()),
    ]

    # Investigations
    investigations = Investigation.objects.filter(organization_id=organization_id, is_deleted=False)
    figures += [
        _figure('investigations_opened', 'investigations', 'Investigations opened',
                investigations.filter(created_at__date__range=(first, end)).count()),
        _figure('investigations_closed', 'investigations', 'Investigations closed',
                investigations.filter(closed_at__date__range=(first, end)).count()),
    ]

    # Documented information
    released = DocumentRevision.objects.filter(
        organization_id=organization_id, status=RevisionStatus.RELEASED, effective_date__range=(first, end),
    ).count()
    overdue_reviews = 0
    for document in Document.objects.filter(organization_id=organization_id).prefetch_related('revisions'):
        revisions = list(document.revisions.all())
        states = revision_states(document, revisions, as_of)
        overdue_reviews += sum(
            1 for r in revisions
            if states[r.id].state == RevisionState.CURRENT and r.review_due and r.review_due < as_of
        )
    figures += [
        _figure('documents_released', 'documents', 'Document revisions taking effect', released),
        _figure('documents_reviews_overdue', 'documents', 'Document reviews overdue at month end', overdue_reviews),
        _figure('documents_change_requests', 'documents', 'Document change requests received',
                DocumentChangeRequest.objects.filter(organization_id=organization_id,
                                                     created_at__date__range=(first, end)).count()),
    ]

    # Competence and training (HSP-720 §10: monthly progress review)
    held = TrainingSession.objects.filter(organization_id=organization_id, status='held', actual_date__range=(first, end))
    attendance = SessionAttendee.objects.filter(session__in=held).aggregate(
        invited=Count('id'), attended=Count('id', filter=Q(attendance='attended')),
    )
    # Sessions recorded by head count only (the workbook's delivery record).
    for s in held.filter(attendees__isnull=True, expected_attendance__isnull=False):
        attendance['invited'] += s.expected_attendance
        attendance['attended'] += s.actual_attendance or 0
    found = training_gaps(organization_id, as_of)
    figures += [
        _figure('training_sessions_held', 'training', 'Training sessions held', held.count()),
        _figure('training_attendance_pct', 'training', 'Attendance', round(100 * attendance['attended'] / attendance['invited'])
                if attendance['invited'] else None, 'percent', 'Attended ÷ invited (or expected), sessions held in the month'),
        _figure('training_gaps', 'training', 'Competence gaps', len(found), 'count',
                'Required and not met, as recorded when the report is prepared'),
        _figure('training_critical_gaps', 'training', 'Critical competence gaps', sum(1 for _, r, _ in found if r.critical)),
    ]

    return {
        'month': first.strftime('%Y-%m'),
        'figures': figures,
        'inputs': inputs,
        'league': {'summary': league, 'rows': [r.__dict__ for r in league_rows]},
    }


def readiness(organization_id, first: date, report: MonthlyReport | None, inputs: list[dict]) -> list[dict]:
    """Checks that must pass before approval."""
    end = month_end(first)
    pending = PotentialIncident.objects.filter(
        organization_id=organization_id, credit_month=first,
        status__in=[PIStatus.SUBMITTED, PIStatus.INFO_REQUESTED],
    ).count()
    checks = [
        {'key': 'month_ended', 'label': 'Month has ended', 'ok': timezone.localdate() > end,
         'detail': '' if timezone.localdate() > end else f'Approval opens on {end + timedelta(days=1):%d %b %Y}'},
        {'key': 'pis_reviewed', 'label': 'All PIs reviewed', 'ok': pending == 0,
         'detail': f'{pending} awaiting review' if pending else ''},
    ]
    for i in inputs:
        detail = {'entered': '', 'missing': 'missing', 'not_applicable': f"not applicable: {i['na_reason']}"}[i['state']]
        checks.append({'key': f"input:{i['code']}", 'label': f"{i['label']} entered", 'ok': i['state'] != 'missing',
                       'detail': detail})
    written = bool(report and report.executive_summary.strip())
    checks.append({'key': 'summary', 'label': 'Executive summary written', 'ok': written,
                   'detail': '' if written else 'missing'})
    return checks


def baselines(organization_id, first: date) -> dict:
    """
    Previous month and 12-month average, from approved snapshots only (the
    latest revision of each month), so comparisons use figures someone approved.
    """
    since = month_start(first - timedelta(days=365))
    latest: dict[date, dict] = {}
    for snap in ReportSnapshot.objects.filter(
        organization_id=organization_id, report__month__gte=since, report__month__lt=first,
    ).select_related('report').order_by('report__month', 'revision_number'):
        latest[snap.report.month] = snap.data
    previous_month = month_start(first - timedelta(days=1))
    result = {}
    for month, data in latest.items():
        for f in data.get('figures', []):
            entry = result.setdefault(f['key'], {'previous': None, 'values': []})
            if f['value'] is not None:
                entry['values'].append(f['value'])
            if month == previous_month:
                entry['previous'] = f['value']
    return {
        key: {'previous': v['previous'],
              'average': round(sum(v['values']) / len(v['values']), 2) if v['values'] else None,
              'months': len(v['values'])}
        for key, v in result.items()
    }


def draft_summary(data: dict) -> str:
    """A factual first draft of the executive summary, from the figures. HSE reviews and edits it."""
    f = {x['key']: x['value'] for x in data['figures']}
    month = date.fromisoformat(f"{data['month']}-01").strftime('%B %Y')
    league = data['league']['summary']
    parts = []
    if league['total_target']:
        parts.append(
            f"In {month}, {f['pi_accepted']} potential incidents were accepted against a combined target of "
            f"{league['total_target']} ({f['pi_participation_pct']}% participation), covering "
            f"{f['pi_unique_issues']} unique issues; {f['pi_members_on_target']} of {league['members_with_target']} "
            'members met their target.'
        )
    else:
        parts.append(f"In {month}, {f['pi_accepted']} potential incidents were accepted, covering "
                     f"{f['pi_unique_issues']} unique issues.")
    parts.append(
        f"There {'was' if f['incidents_recordable'] == 1 else 'were'} {f['incidents_recordable']} recordable "
        f"{'injury' if f['incidents_recordable'] == 1 else 'injuries'} ({f['incidents_lti']} lost-time) and "
        f"{f['incidents_near_miss']} near-miss incident reports."
    )
    parts.append(
        f"{f['actions_raised']} actions were raised and {f['actions_closed']} closed; {f['actions_overdue']} "
        'were overdue at month end.'
    )
    if f['documents_released'] or f['documents_reviews_overdue']:
        parts.append(f"{f['documents_released']} document revisions took effect and "
                     f"{f['documents_reviews_overdue']} document reviews were overdue.")
    missing = [i['label'].lower() for i in data['inputs'] if i['state'] == 'missing']
    if missing:
        parts.append(f"Not yet entered: {', '.join(missing)}.")
    return ' '.join(parts)


def changes_since_approval(snapshot: ReportSnapshot, live: dict) -> list[dict]:
    """Figures and inputs that differ now from what was approved (corrected at source since)."""
    approved = {f['key']: f for f in snapshot.data['figures']}
    changes = [
        {'label': f['label'], 'approved': approved[f['key']]['value'], 'now': f['value']}
        for f in live['figures'] if f['key'] in approved and approved[f['key']]['value'] != f['value']
    ]
    approved_inputs = {i['code']: i for i in snapshot.data['inputs']}
    for i in live['inputs']:
        before = approved_inputs.get(i['code'])
        if before and (before['state'], before['value']) != (i['state'], i['value']):
            changes.append({'label': i['label'], 'approved': before['value'] if before['state'] == 'entered' else before['state'],
                            'now': i['value'] if i['state'] == 'entered' else i['state']})
    return changes


# ── Reports ─────────────────────────────────────────────────────────────────────

class ReportService:

    @staticmethod
    @transaction.atomic
    def start(*, organization_id, month: date, by) -> MonthlyReport:
        _require_manager(by)
        if month > month_start(timezone.localdate()):
            raise ReportServiceError('Reports can be started for the current or past months only.')
        report, created = MonthlyReport.objects.get_or_create(
            organization_id=organization_id, month=month, defaults={'created_by': by},
        )
        if created:
            _history(report, ReportEvent.CREATED, by, f'{month:%B %Y} report started.')
        return report

    @staticmethod
    @transaction.atomic
    def update_narrative(*, report: MonthlyReport, data: dict, by) -> MonthlyReport:
        _require_manager(by)
        report = MonthlyReport.objects.select_for_update().get(pk=report.pk)
        if report.status != ReportStatus.DRAFT:
            raise ReportServiceError('The report is approved and locked. Start a correction to change it.')
        for field in ('executive_summary', 'activities', 'resource_needs', 'next_month'):
            if field in data:
                setattr(report, field, data[field])
        report.save()
        return report

    @staticmethod
    @transaction.atomic
    def approve(*, report: MonthlyReport, by) -> ReportSnapshot:
        _require_manager(by)
        report = MonthlyReport.objects.select_for_update().get(pk=report.pk)
        if report.status != ReportStatus.DRAFT:
            raise ReportServiceError('The report is already approved.')
        live = compute(report.organization_id, report.month)
        checks = readiness(report.organization_id, report.month, report, live['inputs'])
        blocked = [c for c in checks if not c['ok']]
        if blocked:
            raise ReportServiceError('Not ready to approve: ' + '; '.join(
                f"{c['label']} ({c['detail']})" if c['detail'] else c['label'] for c in blocked
            ) + '.')
        now = timezone.now()
        snapshot = ReportSnapshot.objects.create(
            organization_id=report.organization_id, report=report, revision_number=report.revision_number,
            correction_reason=report.correction_reason, approved_by=by, approved_at=now,
            data={
                **live,
                'organization': report.organization.name,
                'narrative': {f: getattr(report, f) for f in
                              ('executive_summary', 'activities', 'resource_needs', 'next_month')},
                'readiness': checks,
                'baselines': baselines(report.organization_id, report.month),
                'approved_by': by.full_name,
                'approved_at': now.isoformat(),
                'revision': report.revision_number,
                'correction_reason': report.correction_reason,
            },
        )
        report.status = ReportStatus.APPROVED
        report.save()
        _history(report, ReportEvent.APPROVED, by, f'Rev {snapshot.revision_number} approved and locked.')

        viewers = [
            u.id for u in User.objects.filter(organization_id=report.organization_id, is_active=True)
            if u.id != by.id and u.role != 'super_admin' and u.has_capability(Capability.REPORTS_VIEW)
        ]
        label = f'{report.month:%B %Y}'
        Notification.objects.bulk_create([
            Notification(user_id=uid, organization_id=report.organization_id, notification_type=NotificationType.GENERAL,
                         title=f'{label} OHS report approved',
                         body=f'Rev {snapshot.revision_number}' + (' (correction)' if snapshot.revision_number > 1 else ''),
                         link=f'/monthly-reports/{report.month:%Y-%m}')
            for uid in viewers
        ])
        from .tasks import render_snapshot_pdf
        transaction.on_commit(lambda: render_snapshot_pdf.delay(str(snapshot.id)))
        return snapshot

    @staticmethod
    @transaction.atomic
    def start_correction(*, report: MonthlyReport, reason: str, by) -> MonthlyReport:
        """Reopen an approved report as the next revision. Approved snapshots stay as they were."""
        _require_manager(by)
        report = MonthlyReport.objects.select_for_update().get(pk=report.pk)
        if report.status != ReportStatus.APPROVED:
            raise ReportServiceError('Only an approved report can be corrected.')
        if not reason.strip():
            raise ReportServiceError('Say what is being corrected and why.')
        report.status = ReportStatus.DRAFT
        report.revision_number += 1
        report.correction_reason = reason.strip()
        report.save()
        _history(report, ReportEvent.CORRECTION, by, f'Rev {report.revision_number} started: {reason.strip()}')
        return report

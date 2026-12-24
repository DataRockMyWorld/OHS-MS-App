"""
Overview (prototype wireframe 1a): work first, figures second.

- The attention queue lists what is waiting on the viewer, each item counted
  from its source module and linked to that module's list, pre-filtered. An
  item appears only to members who can act on it, and only when its count is
  above zero.
- "At a glance" is the month's figures, live from the records. They come from
  the monthly report's ``compute()``, so the overview and the report never
  disagree. A missing monthly input stays ``None`` ("not entered"), never 0.
- Nothing here is stored.
"""
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from django.db.models import Min
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.context.services import attention as context_attention
from apps.legal.services import attention as legal_attention
from apps.objectives.services import attention as objectives_attention
from apps.risk_assessments.services import attention as hira_attention
from apps.corrective_actions.constants import CAStatus, EffectivenessRequirement
from apps.corrective_actions.models import CorrectiveAction
from apps.documents.services import attention as document_attention
from apps.incidents.constants import IncidentStatus
from apps.incidents.models import Incident
from apps.investigations.constants import InvestigationStatus
from apps.investigations.models import Investigation
from apps.monthly_reports.constants import RECORDABLE_TYPES, ReportStatus
from apps.monthly_reports.models import MonthlyReport, ReportSnapshot
from apps.monthly_reports.services import InputService, compute, readiness
from apps.observations.constants import PIStatus
from apps.observations.models import PotentialIncident
from apps.observations.services import month_end, month_start
from apps.training.services import attention as training_attention

OPEN_ACTION = [CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.REOPENED]
OPEN_INVESTIGATION = [
    InvestigationStatus.INITIATED, InvestigationStatus.IN_PROGRESS,
    InvestigationStatus.FINDINGS_RECORDED, InvestigationStatus.RECOMMENDATIONS_ISSUED,
]


@dataclass
class Item:
    key: str
    count: int
    label: str
    detail: str
    cta: str
    to: str
    # 'review' (a queue waiting on a decision), 'due' (dated work) or 'watch'.
    tone: str = 'due'


def _plural(n: int, one: str, many: str | None = None) -> str:
    return one if n == 1 else (many or f'{one}s')


def _days_ago(moment, today: date) -> str:
    days = (today - timezone.localtime(moment).date()).days
    return 'today' if days == 0 else f"{days} {_plural(days, 'day')} ago"


def _ref(obj) -> str:
    return f'{obj.reference_number} {obj.title}'


def _pis(org_id, today) -> list[Item]:
    queue = PotentialIncident.objects.filter(organization_id=org_id, status=PIStatus.SUBMITTED)
    n = queue.count()
    if not n:
        return []
    oldest = queue.aggregate(oldest=Min('submitted_at'))['oldest']
    return [Item('pis_to_review', n, f"{_plural(n, 'PI')} awaiting review",
                 f'Oldest submitted {_days_ago(oldest, today)}', 'Review queue',
                 '/potential-incidents?status=submitted', 'review')]


def _incidents(org_id, today) -> list[Item]:
    queue = Incident.objects.filter(organization_id=org_id, is_deleted=False, status=IncidentStatus.REPORTED)
    n = queue.count()
    if not n:
        return []
    oldest = queue.order_by('created_at').first()
    return [Item('incidents_to_review', n, f"{_plural(n, 'Incident report')} to review",
                 f'Oldest reported {_days_ago(oldest.created_at, today)}', 'Review',
                 '/incidents?status=reported', 'review')]


def _actions(org_id, today, manager: bool) -> list[Item]:
    actions = CorrectiveAction.objects.filter(organization_id=org_id, is_deleted=False)
    items = []
    if manager:
        to_verify = actions.filter(status=CAStatus.IMPLEMENTED).order_by('completed_at')
        n = to_verify.count()
        if n:
            items.append(Item('actions_to_verify', n, f"{_plural(n, 'Action')} with completion evidence to verify",
                              f'Includes {_ref(to_verify.first())}', 'Verify',
                              '/corrective-actions?status=implemented', 'review'))
        reviews = actions.filter(status=CAStatus.VERIFIED,
                                 effectiveness_requirement=EffectivenessRequirement.REQUIRED).order_by('verified_at')
        n = reviews.count()
        if n:
            items.append(Item('effectiveness_reviews', n, f"Effectiveness {_plural(n, 'review')} to record",
                              f'Verified longest ago: {_ref(reviews.first())}', 'Open',
                              '/corrective-actions?status=verified'))
    overdue = actions.filter(status__in=OPEN_ACTION, target_date__lt=today).order_by('target_date')
    n = overdue.count()
    if n:
        first = overdue.first()
        late = (today - first.target_date).days
        items.append(Item('actions_overdue', n, f"Overdue {_plural(n, 'action')}",
                          f"Most overdue: {first.reference_number}, {late} {_plural(late, 'day')} late",
                          'Open', '/corrective-actions?overdue=1'))
    return items


def _investigations(org_id, today) -> list[Item]:
    overdue = Investigation.objects.filter(
        organization_id=org_id, is_deleted=False, status__in=OPEN_INVESTIGATION, target_completion_date__lt=today,
    ).order_by('target_completion_date')
    n = overdue.count()
    if not n:
        return []
    return [Item('investigations_overdue', n, f"{_plural(n, 'Investigation')} past target date",
                 f'Includes {_ref(overdue.first())}', 'Open', '/investigations')]


def _documents(org_id, today) -> list[Item]:
    counts = document_attention(org_id, today)
    items = []
    if counts['reviews_due']:
        n = counts['reviews_due']
        detail = f"{counts['reviews_overdue']} overdue" if counts['reviews_overdue'] else 'None overdue yet'
        items.append(Item('document_reviews', n, f"{_plural(n, 'Document')} due for review within 30 days",
                          detail, 'Register', '/documents/register?state=review_due'))
    if counts['awaiting_release']:
        n = counts['awaiting_release']
        items.append(Item('documents_to_release', n, f"Approved {_plural(n, 'revision')} ready to release",
                          'Release sets the effective date and notifies distribution', 'Register',
                          '/documents/register?state=in_preparation', 'review'))
    if counts['change_requests']:
        n = counts['change_requests']
        items.append(Item('change_requests', n, f"Document change {_plural(n, 'request')} to decide",
                          'Submitted and not yet accepted or declined', 'Open', '/documents/change-requests', 'review'))
    return items


def _training(org_id, today) -> list[Item]:
    counts = training_attention(org_id, today)
    items = []
    if counts['gaps']:
        n = counts['gaps']
        parts = [f"{counts['critical_gaps']} critical"] if counts['critical_gaps'] else []
        if counts['expired']:
            parts.append(f"{counts['expired']} expired")
        items.append(Item('training_gaps', n, f"Competence {_plural(n, 'gap')}",
                          ' · '.join(parts) or 'Required and not met', 'Matrix', '/training?status=gap'))
    if counts['assessments_pending']:
        n = counts['assessments_pending']
        items.append(Item('assessments_pending', n, f"Competence {_plural(n, 'assessment')} pending",
                          'Required, not yet assessed', 'Matrix', '/training?status=not_assessed'))
    if counts.get('authorizations_overdue'):
        n = counts['authorizations_overdue']
        items.append(Item('authorizations_overdue', n, f"Task {_plural(n, 'authorization')} due for review",
                          'Independent work authorized past its review date', 'Employees',
                          '/training?tab=employees'))
    if counts['evaluations_due']:
        n = counts['evaluations_due']
        items.append(Item('training_evaluations', n, f"Training {_plural(n, 'evaluation')} due",
                          'Effectiveness at work, after the follow-up date', 'Plan', '/training?tab=plan'))
    if counts['sessions_overdue']:
        n = counts['sessions_overdue']
        items.append(Item('sessions_overdue', n, f"Planned {_plural(n, 'session')} past {_plural(n, 'its', 'their')} date",
                          'Mark completed, or reschedule', 'Plan', '/training?tab=plan'))
    return items


def _context(org_id, today) -> list[Item]:
    """Context and risk & opportunity registers (HSP-400 §10, HSP-610 §10)."""
    counts = context_attention(org_id, today)
    items = []
    if counts['context_review_due']:
        nxt = counts['context_review_next']
        items.append(Item('context_review', 1, 'Annual context review due',
                          f'Next review was due {nxt}' if nxt else 'No context review recorded yet',
                          'Reviews', '/context?tab=reviews'))
    if counts['quarter_reviews_due']:
        n = counts['quarter_reviews_due']
        items.append(Item('context_quarter_reviews', n, f"Risk & opportunity {_plural(n, 'entry', 'entries')} "
                          f"without a {counts['quarter']} effectiveness review", 'HSP-610 quarterly review',
                          'Register', '/context/risks?quarter_due=1'))
    if counts['reviews_due']:
        n = counts['reviews_due']
        detail = f"{counts['reviews_overdue']} overdue" if counts['reviews_overdue'] else 'Within 30 days'
        items.append(Item('context_reviews_due', n, f"Context register {_plural(n, 'entry', 'entries')} due for review",
                          detail, 'Open', '/context?due=1'))
    if counts['incomplete']:
        n = counts['incomplete']
        items.append(Item('context_incomplete', n, f"Register {_plural(n, 'entry', 'entries')} missing required details",
                          'Owner, review date, monitoring method … (HSP-400 §5, §7)', 'Complete', '/context?incomplete=1',
                          'watch'))
    return items


def _hira(org_id, today) -> list[Item]:
    """The HIRA (HSP-612 §7, §10)."""
    counts = hira_attention(org_id, today)
    items = []
    if counts['high_residual']:
        n = counts['high_residual']
        items.append(Item('hira_high_residual', n, f"High residual {_plural(n, 'risk')} in the HIRA",
                          'No uncontrolled work: add controls and reassess before work', 'HIRA',
                          '/hira?band=high', 'review'))
    if counts['awaiting_acceptance']:
        n = counts['awaiting_acceptance']
        items.append(Item('hira_acceptance', n, f"HIRA {_plural(n, 'entry', 'entries')} without an acceptance decision",
                          'HSE and Operations decide on each residual risk', 'HIRA', '/hira?acceptance=missing'))
    if counts['unscored']:
        n = counts['unscored']
        items.append(Item('hira_unscored', n, f"HIRA {_plural(n, 'entry', 'entries')} not scored",
                          'Missing ratings mean unassessed, never zero', 'HIRA', '/hira?unscored=1'))
    if counts['hira_review_due']:
        nxt = counts['hira_review_next']
        items.append(Item('hira_review', 1, 'Six-monthly HIRA review due',
                          f'Next review was due {nxt}' if nxt else 'No HIRA review recorded yet', 'Reviews',
                          '/hira?tab=reviews'))
    return items


def _legal(org_id, today) -> list[Item]:
    """Legal and other requirements (HSP-613): expiries first, then gaps, evaluations and the reviews."""
    c = legal_attention(org_id, today)
    items = []
    if c['renewals_expired']:
        n = c['renewals_expired']
        items.append(Item('legal_expired', n, f"Expired {_plural(n, 'licence or certificate', 'licences or certificates')}",
                          'Restrict affected activities until renewed (HSP-613)', 'Renewals',
                          '/legal?tab=renewals&alert=expired', 'review'))
    if c['renewals_due']:
        n = c['renewals_due']
        items.append(Item('legal_renewals', n, f"{_plural(n, 'Renewal')} due within 60 days",
                          'Start the renewal before it lapses', 'Renewals', '/legal?tab=renewals&alert=due'))
    if c['gaps']:
        n = c['gaps']
        items.append(Item('legal_gaps', n, f"Legal or other {_plural(n, 'requirement')} not met",
                          'Noncompliant or partially compliant: contain, raise actions, re-evaluate',
                          'Legal register', '/legal?gap=1', 'review'))
    if c['evaluations_due']:
        n = c['evaluations_due']
        items.append(Item('legal_due', n, f"Compliance {_plural(n, 'evaluation')} due",
                          'Evaluate against current evidence', 'Legal register', '/legal?due=1'))
    if c['not_assessed']:
        n = c['not_assessed']
        items.append(Item('legal_not_assessed', n, f"Legal or other {_plural(n, 'requirement')} not yet evaluated",
                          'A blank or unverified field is never compliant', 'Legal register',
                          '/legal?status=not_assessed'))
    if c['quarterly_due']:
        nxt = c['quarterly_next']
        items.append(Item('legal_quarterly', 1, 'Quarterly legal change and action check due',
                          f'Next check was due {nxt}' if nxt else 'No quarterly check recorded yet', 'Reviews',
                          '/legal?tab=reviews'))
    return items


def _objectives(org_id, today) -> list[Item]:
    """Objectives and targets: approval, last quarter's scores and figures, overdue steps, year to close."""
    items = []
    for y in objectives_attention(org_id, today):
        year, base = y['year'], f"/objectives?year={y['year']}"
        if y['approval_pending']:
            items.append(Item(f'objectives_approval_{year}', 1, f'{year} objectives awaiting approval',
                              "Record the Managing Director's decision", 'Objectives', base, 'review'))
        if n := y['scores_due']:
            items.append(Item(f'objectives_scores_{year}', n, f"{year} quarterly effectiveness {_plural(n, 'score')} due",
                              'Score ended quarters 0–3 with evidence', 'Objectives', f'{base}&due=score'))
        if n := y['figures_due']:
            items.append(Item(f'objectives_figures_{year}', n, f"{year} {_plural(n, 'indicator')} without a {y['figures_quarter']} figure",
                              'Enter or confirm the actual with its evidence', 'Indicators', f'{base}&tab=indicators&due=figure'))
        if n := y['steps_overdue']:
            items.append(Item(f'objectives_steps_{year}', n, f"{year} programme {_plural(n, 'step')} overdue",
                              'Update progress or raise an action', 'Programme', f'{base}&tab=programme&overdue=1'))
        if y['to_close']:
            items.append(Item(f'objectives_close_{year}', 1, f'{year} objectives to close',
                              'Enter final results and what happens next', 'Year review', f'{base}&tab=review', 'review'))
    return items


def _report(org_id, today) -> list[Item]:
    """Last month's report, once the month has ended and until it is approved."""
    last = month_start(month_start(today) - timedelta(days=1))
    report = MonthlyReport.objects.filter(organization_id=org_id, month=last).first()
    if report and report.status == ReportStatus.APPROVED:
        return []
    inputs = InputService.for_month(org_id, last)
    missing = [c['label'] for c in readiness(org_id, last, report, inputs) if not c['ok']]
    label = f'{last:%B %Y} report to approve'
    detail = f"Still needed: {', '.join(missing).lower()}" if missing else 'Ready to approve'
    if report and report.revision_number > 1:
        label = f'{last:%B %Y} report: Rev {report.revision_number} correction to approve'
    return [Item('monthly_report', 1, label, detail, 'Open', f'/monthly-reports/{last:%Y-%m}', 'review')]


def attention(user, today: date | None = None) -> list[dict]:
    """What is waiting on this member, in the order they should look at it."""
    today = today or timezone.localdate()
    org_id = user.organization_id
    manager = user.has_capability(Capability.OHS_MANAGE)
    items: list[Item] = []
    if manager:
        items += _pis(org_id, today) + _incidents(org_id, today)
    if user.has_capability(Capability.RECORDS_VIEW_ALL):
        items += _actions(org_id, today, manager) + _investigations(org_id, today)
    if user.has_capability(Capability.DOCUMENTS_MAINTAIN):
        items += _documents(org_id, today)
    if user.has_capability(Capability.TRAINING_MAINTAIN):
        items += _training(org_id, today)
    if manager:
        items += (_context(org_id, today) + _hira(org_id, today) + _legal(org_id, today)
                  + _objectives(org_id, today) + _report(org_id, today))
    # Decisions others are waiting on come first, then dated work.
    items.sort(key=lambda i: i.tone != 'review')
    return [asdict(i) for i in items]


# ── At a glance ─────────────────────────────────────────────────────────────────

def _month_query(first: date) -> str:
    return f'date_from={first:%Y-%m-%d}&date_to={month_end(first):%Y-%m-%d}'


def glance(user, first: date) -> dict:
    """The month's figures, live, each with the list it was counted from (when the viewer can open it)."""
    data = compute(user.organization_id, first)
    figures = {f['key']: f for f in data['figures']}
    league = data['league']['summary']
    manager = user.has_capability(Capability.OHS_MANAGE)
    sees_records = user.has_capability(Capability.RECORDS_VIEW_ALL)
    sees_training = user.has_capability(Capability.TEAM_VIEW) or user.has_capability(Capability.TRAINING_MAINTAIN)
    month = f'{first:%Y-%m}'
    report_link = f'/monthly-reports/{month}' if manager else None
    recordable = '&'.join(f'incident_type={t}' for t in RECORDABLE_TYPES)

    def row(key, label, value, unit='count', to=None, note='', of=None):
        return {'key': key, 'label': label, 'value': value, 'unit': unit, 'to': to, 'note': note, 'of': of}

    target = league['total_target']
    rows = [
        row('pi_accepted', 'Accepted PIs / target', league['accepted'], 'ratio', f'/pi-league?month={month}',
            note='' if target else 'No PI targets set', of=target or None),
        row('pi_unique_issues', 'Unique issues', league['unique_issues'],
            to='/issues' if sees_records else f'/pi-league?month={month}'),
        row('actions_overdue', 'Overdue actions', figures['actions_overdue']['value'],
            to='/corrective-actions?overdue=1' if sees_records else None,
            note='Open and past target date' if first == month_start(timezone.localdate()) else 'At month end'),
        row('training_gaps', 'Training gaps', figures['training_gaps']['value'],
            to='/training' if sees_training else None,
            note=f"{figures['training_critical_gaps']['value']} critical" if figures['training_critical_gaps']['value'] else ''),
        row('incidents_recordable', 'Recordable incidents', figures['incidents_recordable']['value'],
            to=f'/incidents?{recordable}&{_month_query(first)}' if sees_records else None,
            note='First aid excluded'),
        row('incidents_lti', 'Lost-time injuries', figures['incidents_lti']['value'],
            to=f'/incidents?incident_type=lost_time_injury&{_month_query(first)}' if sees_records else None),
    ]
    # Monthly inputs other than hours worked (which only feeds the rates).
    for i in data['inputs']:
        if i['code'] == 'hours_worked':
            continue
        rows.append(row(f"input:{i['code']}", i['label'], i['value'] if i['state'] == 'entered' else None,
                        'not_applicable' if i['state'] == 'not_applicable' else 'count', report_link,
                        i['na_reason'] if i['state'] == 'not_applicable' else ''))
    rows.append(row('ltifr', 'LTIFR', figures['ltifr']['value'], 'rate', report_link, figures['ltifr']['note']))
    return {'month': month, 'rows': rows, 'report': report_status(user, first)}


def report_status(user, first: date) -> dict:
    """Where the month's report stands; observers see approved revisions only."""
    today = timezone.localdate()
    snapshot = (ReportSnapshot.objects.filter(organization_id=user.organization_id, report__month=first)
                .order_by('-revision_number').first())
    status = {
        'month': f'{first:%Y-%m}',
        'approved': None,
        'state': 'in_progress' if month_end(first) >= today else 'not_approved',
        'link': None,
    }
    if snapshot:
        status['approved'] = {'revision': snapshot.revision_number, 'approved_at': snapshot.approved_at.isoformat()}
        status['state'] = 'approved'
    if user.has_capability(Capability.OHS_MANAGE) or (snapshot and user.has_capability(Capability.REPORTS_VIEW)):
        status['link'] = f'/monthly-reports/{first:%Y-%m}'
    return status

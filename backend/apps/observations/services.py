"""
Potential incidents (PIs), issues, monthly PI targets and the company league.

Rules:
- Submissions are idempotent per reporter: the device sends a
  ``client_submission_id`` and a retry returns the original report. Photo
  uploads are idempotent per report via ``client_upload_id``.
- Only accepted reports earn credit, in the month they were submitted.
  Accepted duplicates (linked to an issue that already existed) still earn
  credit; the issue — and its actions — is shared.
- Review decisions are HSE's (ohs.manage). The reporter can only answer an
  info request. Every status change writes a PIStatusHistory row.
- Targets are effective-dated per job role (``job_role`` null = default).
"""
from dataclasses import dataclass
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.models import Notification, NotificationType
from apps.accounts.services import AccessService
from apps.core.models import Organization
from .constants import (
    ALLOWED_PHOTO_MIME_TYPES,
    Impact,
    IssueStatus,
    MAX_PHOTO_SIZE_BYTES,
    MAX_PHOTOS_PER_PI,
    PIStatus,
    VALID_PI_TRANSITIONS,
)
from .models import Issue, PIPhoto, PIStatusHistory, PITarget, PotentialIncident

User = get_user_model()


class ObservationServiceError(Exception):
    pass


class ReviewPermissionError(ObservationServiceError):
    pass


def month_start(day: date) -> date:
    return day.replace(day=1)


def month_end(first: date) -> date:
    return (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def next_reference(model, organization_id, prefix: str) -> str:
    """
    Next per-organization reference (e.g. PI-2026-0007). The organization row is
    locked so concurrent submissions in one tenant cannot draw the same number.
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


class PotentialIncidentService:

    # ── Submission ──────────────────────────────────────────────────────────

    @staticmethod
    def submit(*, data: dict, reporter: User) -> tuple[PotentialIncident, bool]:
        """
        Create a report, or return the existing one for a retried submission.
        Returns (report, created).
        """
        client_id = data['client_submission_id']
        existing = PotentialIncident.objects.filter(reported_by=reporter, client_submission_id=client_id).first()
        if existing:
            return existing, False
        impacts = list(dict.fromkeys(data.get('impacts') or []))
        unknown = set(impacts) - set(Impact.values)
        if unknown:
            raise ObservationServiceError(f"Unknown impacts: {', '.join(sorted(unknown))}")
        try:
            with transaction.atomic():
                now = timezone.now()
                pi = PotentialIncident.objects.create(
                    **{**data, 'impacts': impacts},
                    organization_id=reporter.organization_id,
                    reported_by=reporter,
                    reference_number=next_reference(PotentialIncident, reporter.organization_id, 'PI'),
                    credit_month=month_start(timezone.localdate(now)),
                    status=PIStatus.SUBMITTED,
                )
                PIStatusHistory.objects.create(
                    organization_id=pi.organization_id, potential_incident=pi,
                    from_status='', to_status=PIStatus.SUBMITTED, changed_by=reporter, comment='Report submitted.',
                )
        except IntegrityError:
            # A concurrent retry of the same submission won the race.
            existing = PotentialIncident.objects.filter(reported_by=reporter, client_submission_id=client_id).first()
            if existing:
                return existing, False
            raise
        return pi, True

    @staticmethod
    def add_photo(*, pi: PotentialIncident, file, client_upload_id, uploaded_by: User) -> tuple[PIPhoto, bool]:
        existing = pi.photos.filter(client_upload_id=client_upload_id).first()
        if existing:
            return existing, False
        if uploaded_by.id != pi.reported_by_id and not uploaded_by.has_capability(Capability.OHS_MANAGE):
            raise ReviewPermissionError('Only the reporter or HSE can add photos.')
        if pi.status not in (PIStatus.SUBMITTED, PIStatus.INFO_REQUESTED):
            raise ObservationServiceError('Photos can be added only while the report is awaiting review.')
        if file.content_type not in ALLOWED_PHOTO_MIME_TYPES:
            raise ObservationServiceError(f"Photos must be images (got '{file.content_type}').")
        if file.size > MAX_PHOTO_SIZE_BYTES:
            raise ObservationServiceError(f'Photos must be {MAX_PHOTO_SIZE_BYTES // (1024 * 1024)} MB or smaller.')
        if pi.photos.count() >= MAX_PHOTOS_PER_PI:
            raise ObservationServiceError(f'A report can have at most {MAX_PHOTOS_PER_PI} photos.')
        try:
            with transaction.atomic():
                photo = PIPhoto.objects.create(
                    organization_id=pi.organization_id, potential_incident=pi, client_upload_id=client_upload_id,
                    file=file, content_type=file.content_type, size=file.size, uploaded_by=uploaded_by,
                )
        except IntegrityError:
            existing = pi.photos.filter(client_upload_id=client_upload_id).first()
            if existing:
                return existing, False
            raise
        return photo, True

    # ── Review ──────────────────────────────────────────────────────────────

    @staticmethod
    def _transition(pi: PotentialIncident, new_status: str, actor: User, comment: str) -> None:
        if new_status not in VALID_PI_TRANSITIONS.get(pi.status, []):
            raise ObservationServiceError(f"A report in '{pi.status}' cannot move to '{new_status}'.")
        old = pi.status
        pi.status = new_status
        pi.save()
        PIStatusHistory.objects.create(
            organization_id=pi.organization_id, potential_incident=pi,
            from_status=old, to_status=new_status, changed_by=actor, comment=comment,
        )

    @staticmethod
    def _require_reviewer(actor: User) -> None:
        if not actor.has_capability(Capability.OHS_MANAGE):
            raise ReviewPermissionError('Only the HSE Manager reviews potential incidents.')

    @staticmethod
    def _notify_reporter(pi: PotentialIncident, title: str, body: str) -> None:
        Notification.objects.create(
            user_id=pi.reported_by_id, organization_id=pi.organization_id,
            notification_type=NotificationType.GENERAL, title=title, body=body,
            link=f'/potential-incidents/{pi.id}',
        )

    @staticmethod
    @transaction.atomic
    def accept(*, pi: PotentialIncident, reviewer: User, issue: Issue | None = None, note: str = '') -> PotentialIncident:
        """
        Accept onto an existing issue (a duplicate — still credited) or onto a
        new issue created from the report.
        """
        PotentialIncidentService._require_reviewer(reviewer)
        pi = PotentialIncident.objects.select_for_update().get(pk=pi.pk)
        if issue is not None:
            if issue.organization_id != pi.organization_id:
                raise ObservationServiceError('Issue not found.')
            if issue.status != IssueStatus.OPEN:
                raise ObservationServiceError(f'{issue.reference_number} is closed; reopen it or create a new issue.')
            pi.issue, pi.is_duplicate = issue, True
        else:
            pi.issue = IssueService.create(
                organization_id=pi.organization_id, created_by=reviewer, data={
                    'title': pi.title, 'description': pi.description,
                    'observation_type': pi.observation_type,
                    'site': pi.site, 'location_detail': pi.location_detail,
                },
            )
            pi.is_duplicate = False
        pi.reviewed_by, pi.reviewed_at, pi.review_note = reviewer, timezone.now(), note
        credit = pi.credit_month.strftime('%b %Y')
        PotentialIncidentService._transition(
            pi, PIStatus.ACCEPTED, reviewer,
            f"Accepted onto {pi.issue.reference_number}{' (duplicate)' if pi.is_duplicate else ''}; credit {credit}."
            + (f' {note}' if note else ''),
        )
        PotentialIncidentService._notify_reporter(
            pi, 'Your report was accepted', f'{pi.reference_number} accepted · credit {credit}.',
        )
        return pi

    @staticmethod
    @transaction.atomic
    def reject(*, pi: PotentialIncident, reviewer: User, reason: str) -> PotentialIncident:
        PotentialIncidentService._require_reviewer(reviewer)
        if not reason.strip():
            raise ObservationServiceError('Give a reason; it is shown to the reporter.')
        pi.reviewed_by, pi.reviewed_at, pi.review_note = reviewer, timezone.now(), reason
        pi.issue, pi.is_duplicate = None, False
        PotentialIncidentService._transition(pi, PIStatus.REJECTED, reviewer, reason)
        PotentialIncidentService._notify_reporter(pi, 'Your report was not accepted', f'{pi.reference_number}: {reason}')
        return pi

    @staticmethod
    @transaction.atomic
    def request_info(*, pi: PotentialIncident, reviewer: User, question: str) -> PotentialIncident:
        PotentialIncidentService._require_reviewer(reviewer)
        if not question.strip():
            raise ObservationServiceError('Say what information is needed.')
        pi.review_note = question
        PotentialIncidentService._transition(pi, PIStatus.INFO_REQUESTED, reviewer, question)
        PotentialIncidentService._notify_reporter(pi, 'More information needed', f'{pi.reference_number}: {question}')
        return pi

    @staticmethod
    @transaction.atomic
    def respond(*, pi: PotentialIncident, reporter: User, response: str, updates: dict) -> PotentialIncident:
        """The reporter answers an info request; the report goes back for review."""
        if reporter.id != pi.reported_by_id:
            raise ReviewPermissionError('Only the reporter can answer an info request.')
        if pi.status != PIStatus.INFO_REQUESTED:
            raise ObservationServiceError('No information was requested for this report.')
        if not response.strip():
            raise ObservationServiceError('Write your answer.')
        for field in ('description', 'immediate_action', 'location_detail'):
            if field in updates:
                setattr(pi, field, updates[field])
        PotentialIncidentService._transition(pi, PIStatus.SUBMITTED, reporter, f'Reporter answered: {response}')
        return pi

    @staticmethod
    @transaction.atomic
    def reopen_review(*, pi: PotentialIncident, reviewer: User, reason: str) -> PotentialIncident:
        """Undo a decision; credit is removed until the report is accepted again."""
        PotentialIncidentService._require_reviewer(reviewer)
        if not reason.strip():
            raise ObservationServiceError('Give a reason for reopening the review.')
        pi.issue, pi.is_duplicate = None, False
        pi.reviewed_by = pi.reviewed_at = None
        pi.review_note = ''
        PotentialIncidentService._transition(pi, PIStatus.SUBMITTED, reviewer, f'Review reopened: {reason}')
        return pi

    @staticmethod
    def possible_duplicates(pi: PotentialIncident, limit: int = 5):
        """Open issues of the same type at the same site, most recent first."""
        qs = Issue.objects.filter(
            organization_id=pi.organization_id, status=IssueStatus.OPEN, observation_type=pi.observation_type,
        )
        if pi.site_id:
            qs = qs.filter(site_id=pi.site_id)
        return qs.exclude(pk=pi.issue_id).order_by('-created_at')[:limit]


class IssueService:

    @staticmethod
    @transaction.atomic
    def create(*, organization_id, created_by: User, data: dict) -> Issue:
        return Issue.objects.create(
            organization_id=organization_id, created_by=created_by,
            reference_number=next_reference(Issue, organization_id, 'ISS'), **data,
        )

    @staticmethod
    @transaction.atomic
    def close(*, issue: Issue, closed_by: User, note: str) -> Issue:
        from apps.corrective_actions.constants import CAStatus

        if not closed_by.has_capability(Capability.OHS_MANAGE):
            raise ReviewPermissionError('Only the HSE Manager closes issues.')
        if issue.status == IssueStatus.CLOSED:
            raise ObservationServiceError('The issue is already closed.')
        if not note.strip():
            raise ObservationServiceError('Record how the issue was resolved.')
        open_actions = issue.corrective_actions.filter(is_deleted=False).exclude(status=CAStatus.CLOSED)
        if open_actions.exists():
            refs = ', '.join(open_actions.values_list('reference_number', flat=True)[:5])
            raise ObservationServiceError(f'Close the linked actions first ({refs}).')
        if issue.potential_incidents.filter(status__in=[PIStatus.SUBMITTED, PIStatus.INFO_REQUESTED]).exists():
            raise ObservationServiceError('A linked report is back under review.')
        issue.status, issue.closed_by, issue.closed_at, issue.closure_note = (
            IssueStatus.CLOSED, closed_by, timezone.now(), note,
        )
        issue.save()
        return issue

    @staticmethod
    @transaction.atomic
    def reopen(*, issue: Issue, by: User) -> Issue:
        if not by.has_capability(Capability.OHS_MANAGE):
            raise ReviewPermissionError('Only the HSE Manager reopens issues.')
        issue.status, issue.closed_by, issue.closed_at = IssueStatus.OPEN, None, None
        issue.save()
        return issue


# ── Targets and league ─────────────────────────────────────────────────────────

class TargetService:

    @staticmethod
    def target_on(organization_id, job_role_id, on: date) -> PITarget | None:
        """The job role's target on a date, else the default (job_role null) target."""
        active = PITarget.objects.filter(organization_id=organization_id, effective_from__lte=on).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=on),
        )
        if job_role_id:
            specific = active.filter(job_role_id=job_role_id).first()
            if specific:
                return specific
        return active.filter(job_role__isnull=True).first()

    @staticmethod
    @transaction.atomic
    def schedule(*, organization_id, job_role, monthly_target: int, effective_from: date, created_by: User,
                 note: str = '') -> PITarget:
        """
        Set a new target from the first of a month. The current target for the
        same job role ends the day before; past months keep their target.
        """
        if not created_by.has_capability(Capability.OHS_MANAGE):
            raise ReviewPermissionError('Only the HSE Manager sets PI targets.')
        if effective_from.day != 1:
            raise ObservationServiceError('Targets start on the first day of a month.')
        if job_role is not None and job_role.organization_id != organization_id:
            raise ObservationServiceError('Job role not found.')
        Organization.objects.select_for_update().filter(pk=organization_id).first()
        same_role = PITarget.objects.filter(organization_id=organization_id, job_role=job_role)
        if same_role.filter(effective_from__gte=effective_from).exists():
            raise ObservationServiceError(
                'A target for this job role already starts on or after that month; change targets in date order.'
            )
        current = same_role.filter(effective_to__isnull=True).first()
        if current:
            current.effective_to = effective_from - timedelta(days=1)
            current.save(update_fields=['effective_to'])
        return PITarget.objects.create(
            organization_id=organization_id, job_role=job_role, monthly_target=monthly_target,
            effective_from=effective_from, created_by=created_by, note=note,
        )


@dataclass
class LeagueRow:
    user_id: str
    name: str
    job_role: str | None
    target: int | None
    accepted: int
    pending: int
    achievement_pct: int | None
    met: bool
    rank: int | None


class LeagueService:
    """
    Monthly PI compliance. A member's target is the one for the job role they
    held on the month's last day (today, for the current month). Accepted
    reports count in their submission month; duplicates count.
    """

    @staticmethod
    def reference_day(first: date) -> date:
        return min(month_end(first), timezone.localdate())

    @staticmethod
    def rows(organization_id, first: date) -> list[LeagueRow]:
        on = LeagueService.reference_day(first)
        members = list(
            User.objects.filter(organization_id=organization_id, is_active=True)
            .exclude(role='super_admin').order_by('first_name', 'last_name')
        )
        counts = {
            row['reported_by']: row for row in
            PotentialIncident.objects.filter(organization_id=organization_id, credit_month=first)
            .values('reported_by')
            .annotate(
                accepted=Count('id', filter=Q(status=PIStatus.ACCEPTED)),
                pending=Count('id', filter=Q(status__in=[PIStatus.SUBMITTED, PIStatus.INFO_REQUESTED])),
            )
        }
        rows = []
        for member in members:
            job_role = AccessService.job_role_on(member, on)
            target = TargetService.target_on(organization_id, job_role.id if job_role else None, on)
            c = counts.get(member.id, {'accepted': 0, 'pending': 0})
            goal = target.monthly_target if target else None
            pct = round(100 * c['accepted'] / goal) if goal else None
            rows.append(LeagueRow(
                user_id=str(member.id), name=member.full_name, job_role=job_role.name if job_role else None,
                target=goal, accepted=c['accepted'], pending=c['pending'],
                achievement_pct=pct, met=bool(goal) and c['accepted'] >= goal, rank=None,
            ))
        # Rank by achievement %; ties share a rank (1, 1, 3), alphabetical within a tie.
        ranked = sorted((r for r in rows if r.achievement_pct is not None), key=lambda r: (-r.achievement_pct, r.name))
        previous, rank = None, 0
        for position, row in enumerate(ranked, start=1):
            if row.achievement_pct != previous:
                rank, previous = position, row.achievement_pct
            row.rank = rank
        unranked = sorted((r for r in rows if r.achievement_pct is None), key=lambda r: r.name)
        return ranked + unranked

    @staticmethod
    def summary(organization_id, first: date, rows: list[LeagueRow]) -> dict:
        targeted = [r for r in rows if r.target]
        total_target = sum(r.target for r in targeted)
        credited = sum(min(r.accepted, r.target) for r in targeted)
        accepted_qs = PotentialIncident.objects.filter(
            organization_id=organization_id, credit_month=first, status=PIStatus.ACCEPTED,
        )
        return {
            'month': first.strftime('%Y-%m'),
            'members_with_target': len(targeted),
            'members_meeting_target': sum(1 for r in targeted if r.met),
            'total_target': total_target,
            'accepted': accepted_qs.count(),
            'unique_issues': accepted_qs.values('issue').distinct().count(),
            'participation_pct': round(100 * credited / total_target) if total_target else None,
            'awaiting_review': PotentialIncident.objects.filter(
                organization_id=organization_id, credit_month=first, status=PIStatus.SUBMITTED,
            ).count(),
        }

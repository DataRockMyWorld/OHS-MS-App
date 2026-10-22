"""
InvestigationService — all business logic for the Investigations module.

Rules:
- All state transitions are validated here, not in views or serializers.
- Every status change writes an InvestigationStatusHistory record.
- When an investigation is opened from an incident, the incident's investigation_id is updated.
- Services raise typed exceptions; views catch them and return appropriate HTTP responses.
"""
import logging
from django.db import transaction
from django.utils import timezone
from django.contrib.auth import get_user_model

from .models import Investigation, RootCause, InvestigationTeamMember, InvestigationStatusHistory
from .constants import (
    InvestigationStatus,
    VALID_STATUS_TRANSITIONS,
    TRANSITION_REQUIRED_CAPABILITY,
)

logger = logging.getLogger(__name__)
User = get_user_model()


class InvestigationServiceError(Exception):
    pass


class InvalidStatusTransitionError(InvestigationServiceError):
    pass


class TransitionPermissionError(InvestigationServiceError):
    pass


class InvestigationService:

    @staticmethod
    @transaction.atomic
    def create_investigation(*, data: dict, created_by: User) -> Investigation:
        """
        Create a new investigation in INITIATED status.
        If an incident is linked, updates the incident's investigation_id.
        """
        investigation = Investigation(
            **data,
            created_by=created_by,
            organization=created_by.organization,
            status=InvestigationStatus.INITIATED,
        )
        investigation.save()

        # Write initial status history
        InvestigationStatusHistory.objects.create(
            investigation=investigation,
            organization=investigation.organization,
            from_status='',
            to_status=InvestigationStatus.INITIATED,
            changed_by=created_by,
            comment='Investigation opened.',
        )

        # Link back to the incident if provided
        if investigation.incident:
            investigation.incident.investigation_id = investigation.id
            investigation.incident.save(update_fields=['investigation_id', 'updated_at'])

        logger.info(
            'Investigation created',
            extra={
                'investigation_id': str(investigation.id),
                'reference': investigation.reference_number,
                'org_id': str(investigation.organization_id),
                'created_by': str(created_by.id),
                'incident_id': str(investigation.incident_id) if investigation.incident_id else None,
            },
        )
        return investigation

    @staticmethod
    @transaction.atomic
    def transition_status(
        *,
        investigation: Investigation,
        new_status: str,
        changed_by: User,
        comment: str = '',
        bypass_role_check: bool = False,
    ) -> Investigation:
        """
        Validate and execute a status transition.
        Writes an InvestigationStatusHistory record on every successful transition.
        """
        current_status = investigation.status

        # 1. Validate the transition is structurally valid
        allowed_transitions = VALID_STATUS_TRANSITIONS.get(current_status, [])
        if new_status not in allowed_transitions:
            raise InvalidStatusTransitionError(
                f"Cannot transition from '{current_status}' to '{new_status}'. "
                f"Allowed: {allowed_transitions}"
            )

        # 2. Validate role is permitted to trigger this target status
        if not bypass_role_check:
            required = TRANSITION_REQUIRED_CAPABILITY.get(new_status)
            if required and not changed_by.has_capability(required):
                raise TransitionPermissionError(
                    f"Moving an investigation to '{new_status}' requires the '{required}' permission."
                )

        # 3. Closing needs the investigation review and no open actions
        if new_status == InvestigationStatus.CLOSED:
            InvestigationService.check_ready_to_close(investigation)

        old_status = investigation.status
        now = timezone.now()

        update_fields = ['status', 'updated_at']
        investigation.status = new_status

        if new_status == InvestigationStatus.CLOSED:
            investigation.closed_by = changed_by
            investigation.closed_at = now
            investigation.actual_completion_date = now.date()
            update_fields += ['closed_by', 'closed_at', 'actual_completion_date']

        elif new_status == InvestigationStatus.INITIATED:
            # Reopened — clear closure fields. The previous closure review is
            # kept in the history row; closing again needs a fresh review.
            if investigation.closure_review:
                comment = f"{comment}\nPrevious closure review: {investigation.closure_review}".strip()
            investigation.closure_review = ''
            investigation.closed_by = None
            investigation.closed_at = None
            investigation.actual_completion_date = None
            update_fields += ['closure_review', 'closed_by', 'closed_at', 'actual_completion_date']

        investigation.save(update_fields=update_fields)

        # Write audit record
        InvestigationStatusHistory.objects.create(
            investigation=investigation,
            organization=investigation.organization,
            from_status=old_status,
            to_status=new_status,
            changed_by=changed_by,
            comment=comment,
        )

        logger.info(
            'Investigation status transitioned',
            extra={
                'investigation_id': str(investigation.id),
                'reference': investigation.reference_number,
                'from_status': old_status,
                'to_status': new_status,
                'changed_by': str(changed_by.id),
            },
        )
        return investigation

    @staticmethod
    @transaction.atomic
    def add_team_member(*, investigation: Investigation, user: User) -> InvestigationTeamMember:
        if user.organization_id != investigation.organization_id:
            raise InvestigationServiceError(
                'Team member must belong to the same organization as the investigation.'
            )
        member, _ = InvestigationTeamMember.objects.get_or_create(
            investigation=investigation,
            user=user,
        )
        return member

    @staticmethod
    @transaction.atomic
    def remove_team_member(*, investigation: Investigation, user: User) -> None:
        InvestigationTeamMember.objects.filter(
            investigation=investigation,
            user=user,
        ).delete()

    @staticmethod
    @transaction.atomic
    def add_root_cause(*, investigation: Investigation, data: dict) -> RootCause:
        return RootCause.objects.create(
            investigation=investigation,
            organization=investigation.organization,
            **data,
        )

    @staticmethod
    @transaction.atomic
    def soft_delete(*, investigation: Investigation, deleted_by: User) -> None:
        investigation.is_deleted = True
        investigation.deleted_at = timezone.now()
        investigation.deleted_by = deleted_by
        investigation.save(update_fields=['is_deleted', 'deleted_at', 'deleted_by', 'updated_at'])

        # Unlink from incident so incident no longer shows an active investigation
        if investigation.incident:
            investigation.incident.investigation_id = None
            investigation.incident.save(update_fields=['investigation_id', 'updated_at'])

    @staticmethod
    def auto_advance(investigation: Investigation, actor: User) -> None:
        """
        Fire one status step forward if the data conditions are met. Idempotent.
        Called after every PATCH and after a root cause is added. The step is
        taken as ``actor`` and only if ``actor`` may make it — the capability
        check is never bypassed. Closing is never automatic.
        """
        current = investigation.status
        target = None

        if current == InvestigationStatus.INITIATED:
            if investigation.scope and investigation.timeline_of_events:
                target = InvestigationStatus.IN_PROGRESS

        elif current == InvestigationStatus.IN_PROGRESS:
            if investigation.root_causes.exists() and investigation.findings:
                target = InvestigationStatus.FINDINGS_RECORDED

        elif current == InvestigationStatus.FINDINGS_RECORDED:
            if investigation.recommendations:
                target = InvestigationStatus.RECOMMENDATIONS_ISSUED

        required = TRANSITION_REQUIRED_CAPABILITY.get(target) if target else None
        if target and (required is None or actor.has_capability(required)):
            InvestigationService.transition_status(
                investigation=investigation,
                new_status=target,
                changed_by=actor,
                comment='Advanced automatically: required details recorded.',
            )

    @staticmethod
    def check_ready_to_close(investigation: Investigation) -> None:
        """Raise unless the closure review is recorded and every linked action is closed."""
        from apps.corrective_actions.constants import CAStatus

        if not investigation.closure_review.strip():
            raise InvalidStatusTransitionError(
                'Record the closure review (were the causes addressed?) before closing the investigation.'
            )
        open_actions = investigation.corrective_actions.filter(is_deleted=False).exclude(status=CAStatus.CLOSED)
        if open_actions.exists():
            refs = ', '.join(open_actions.values_list('reference_number', flat=True)[:5])
            raise InvalidStatusTransitionError(
                f'Close or cancel the linked actions first ({refs}).'
            )

    @staticmethod
    def actions_closed(investigation: Investigation) -> None:
        """
        Called when one of the investigation's actions closes. If none remain
        open, ask the lead investigator for the closure review. The
        investigation itself stays open until HSE closes it.
        """
        from apps.accounts.models import Notification, NotificationType
        from apps.corrective_actions.constants import CAStatus

        if investigation.status == InvestigationStatus.CLOSED or not investigation.lead_investigator_id:
            return
        if investigation.corrective_actions.filter(is_deleted=False).exclude(status=CAStatus.CLOSED).exists():
            return
        Notification.objects.create(
            user_id=investigation.lead_investigator_id,
            organization_id=investigation.organization_id,
            notification_type=NotificationType.GENERAL,
            title='All actions closed — investigation awaits review',
            body=f'{investigation.reference_number}: record the closure review so HSE can close it.',
            link=f'/investigations/{investigation.id}',
        )

    @staticmethod
    def get_organization_stats(organization_id) -> dict:
        from django.db.models import Count, Q

        now = timezone.now()
        this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        base_qs = Investigation.objects.filter(
            organization_id=organization_id,
            is_deleted=False,
        )

        return base_qs.aggregate(
            total=Count('id'),
            this_month=Count('id', filter=Q(created_at__gte=this_month_start)),
            open_count=Count('id', filter=Q(status__in=[
                InvestigationStatus.INITIATED,
                InvestigationStatus.IN_PROGRESS,
                InvestigationStatus.FINDINGS_RECORDED,
                InvestigationStatus.RECOMMENDATIONS_ISSUED,
            ])),
            in_progress_count=Count('id', filter=Q(status=InvestigationStatus.IN_PROGRESS)),
            closed_count=Count('id', filter=Q(status=InvestigationStatus.CLOSED)),
            overdue_count=Count('id', filter=Q(
                target_completion_date__lt=now.date(),
                status__in=[
                    InvestigationStatus.INITIATED,
                    InvestigationStatus.IN_PROGRESS,
                    InvestigationStatus.FINDINGS_RECORDED,
                ],
            )),
        )

"""
CorrectiveActionService — the shared action tracker.

Lifecycle: open → in_progress → implemented (completed) → verified (HSE) → closed.
- Completion, HSE verification and the effectiveness review are separate steps.
- External actions (client / site owner) are completed only by a GPS site
  verification confirming the correction. Recording that the external party
  was notified never changes the status.
- Closing needs a "fully effective" review recorded after verification, or an
  explicit "effectiveness not applicable" decision with a reason.
- Closing an investigation's last action never closes the investigation; the
  lead investigator is asked for the closure review instead.
- Every status change writes a CorrectiveActionStatusHistory record.
- Services raise typed exceptions; views translate them to HTTP responses.
"""
import logging
from django.db import transaction
from django.utils import timezone
from django.contrib.auth import get_user_model

from apps.accounts.capabilities import Capability
from .models import (
    CorrectiveAction,
    CorrectiveActionStatusHistory,
    EffectivenessReview,
    ExternalNotification,
    SiteVerification,
)
from .constants import (
    CAStatus,
    EffectivenessRating,
    EffectivenessRequirement,
    OPEN_STATUSES,
    Responsibility,
    SiteVerificationOutcome,
    SOURCE_LINK_FIELDS,
    VALID_STATUS_TRANSITIONS,
    TRANSITION_REQUIRED_CAPABILITY,
)

logger = logging.getLogger(__name__)
User = get_user_model()


class CAServiceError(Exception):
    pass


class InvalidStatusTransitionError(CAServiceError):
    pass


class TransitionPermissionError(CAServiceError):
    pass


class EffectivenessReviewError(CAServiceError):
    pass


class ActionShapeError(CAServiceError):
    """Field combination is inconsistent. ``errors`` maps field → message."""

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__('; '.join(f'{k}: {v}' for k, v in errors.items()))


class CorrectiveActionService:

    @staticmethod
    @transaction.atomic
    def create_ca(*, data: dict, created_by: User) -> CorrectiveAction:
        """Create a new corrective action in OPEN status."""
        CorrectiveActionService.validate_shape(data)
        ca = CorrectiveAction(
            **data,
            created_by=created_by,
            organization=created_by.organization,
            status=CAStatus.OPEN,
        )
        ca.save()

        CorrectiveActionStatusHistory.objects.create(
            corrective_action=ca,
            organization=ca.organization,
            from_status='',
            to_status=CAStatus.OPEN,
            changed_by=created_by,
            comment='Corrective action raised.',
        )

        logger.info(
            'CorrectiveAction created',
            extra={
                'ca_id': str(ca.id),
                'reference': ca.reference_number,
                'org_id': str(ca.organization_id),
                'created_by': str(created_by.id),
            },
        )
        return ca

    @staticmethod
    def validate_shape(data: dict) -> None:
        """
        Check field combinations on a full set of action fields (a create
        payload, or the instance's values merged with an update).
        """
        errors: dict[str, str] = {}
        if data.get('responsibility') == Responsibility.EXTERNAL:
            if not (data.get('external_party') or '').strip():
                errors['external_party'] = 'Name the client or site owner responsible.'
            if not data.get('follow_up_owner'):
                errors['follow_up_owner'] = 'External actions need a GPS follow-up owner.'
        if data.get('effectiveness_requirement') == EffectivenessRequirement.NOT_APPLICABLE:
            if not (data.get('effectiveness_na_reason') or '').strip():
                errors['effectiveness_na_reason'] = 'Explain why an effectiveness review is not applicable.'
        source_type = data.get('source_type')
        for type_value, field in SOURCE_LINK_FIELDS.items():
            linked = data.get(field) is not None
            if source_type == type_value and not linked:
                errors[field] = f'Select the {field.removeprefix("source_").replace("_", " ")} this action comes from.'
            elif source_type != type_value and linked:
                errors[field] = f'Only set this when the source is "{type_value}".'
        if errors:
            raise ActionShapeError(errors)

    @staticmethod
    def can_work(ca: CorrectiveAction, user: User) -> bool:
        return user.has_capability(Capability.OHS_MANAGE) or ca.worked_by(user)

    @staticmethod
    def allowed_transitions(ca: CorrectiveAction, user: User | None) -> list[str]:
        """Transitions this user could attempt now (for the UI; the service re-checks)."""
        if user is None:
            return []
        result = []
        for target in VALID_STATUS_TRANSITIONS.get(ca.status, []):
            try:
                CorrectiveActionService._check_permission(ca, target, user)
            except TransitionPermissionError:
                continue
            if target == CAStatus.IMPLEMENTED and ca.responsibility == Responsibility.EXTERNAL:
                continue  # completed through a site verification
            result.append(target)
        return result

    @staticmethod
    def _check_permission(ca: CorrectiveAction, new_status: str, user: User) -> None:
        required = TRANSITION_REQUIRED_CAPABILITY.get(new_status)
        if required and not user.has_capability(required):
            raise TransitionPermissionError(
                f"Moving a corrective action to '{new_status}' requires the '{required}' permission."
            )
        if new_status == CAStatus.IN_PROGRESS and ca.status in (CAStatus.IMPLEMENTED, CAStatus.VERIFIED):
            if not user.has_capability(Capability.OHS_MANAGE):
                raise TransitionPermissionError('Only the HSE Manager can send completed work back.')
        if required is None and not CorrectiveActionService.can_work(ca, user):
            raise TransitionPermissionError(
                'Only the assignee, the creator or the GPS follow-up owner can update this action.'
            )

    @staticmethod
    def _check_preconditions(ca: CorrectiveAction, new_status: str, *, via_site_verification: bool) -> None:
        if new_status == CAStatus.IMPLEMENTED:
            if ca.responsibility == Responsibility.EXTERNAL and not via_site_verification:
                raise InvalidStatusTransitionError(
                    'External actions are completed by recording a GPS site verification '
                    'that confirms the correction. Notifying the responsible party is not enough.'
                )
            if not via_site_verification and not (ca.implementation_evidence or ca.implementation_notes).strip():
                raise InvalidStatusTransitionError(
                    'Describe what was done (implementation notes or evidence) before marking the action complete.'
                )
        elif new_status == CAStatus.VERIFIED:
            if ca.responsibility == Responsibility.EXTERNAL:
                latest = ca.site_verifications.first()
                if not latest or latest.outcome != SiteVerificationOutcome.CORRECTED:
                    raise InvalidStatusTransitionError(
                        'The latest site verification must confirm the correction before HSE verification.'
                    )
        elif new_status == CAStatus.CLOSED:
            if ca.effectiveness_requirement == EffectivenessRequirement.NOT_APPLICABLE:
                if not ca.effectiveness_na_reason.strip():
                    raise InvalidStatusTransitionError(
                        'Record why an effectiveness review is not applicable before closing.'
                    )
            else:
                latest = ca.effectiveness_reviews.filter(created_at__gte=ca.verified_at).first() if ca.verified_at else None
                if not latest or latest.rating != EffectivenessRating.FULLY_EFFECTIVE:
                    raise InvalidStatusTransitionError(
                        'A corrective action can only be closed after a "Fully Effective" '
                        'effectiveness review has been recorded since its HSE verification, '
                        'or after the review is marked not applicable.'
                    )

    @staticmethod
    @transaction.atomic
    def transition_status(
        *,
        ca: CorrectiveAction,
        new_status: str,
        changed_by: User,
        comment: str = '',
        via_site_verification: bool = False,
    ) -> CorrectiveAction:
        """Validate and execute a status transition. Permission checks are never bypassed."""
        current_status = ca.status

        allowed_transitions = VALID_STATUS_TRANSITIONS.get(current_status, [])
        if new_status not in allowed_transitions:
            raise InvalidStatusTransitionError(
                f"Cannot transition from '{current_status}' to '{new_status}'. "
                f"Allowed: {allowed_transitions}"
            )
        CorrectiveActionService._check_permission(ca, new_status, changed_by)
        CorrectiveActionService._check_preconditions(ca, new_status, via_site_verification=via_site_verification)

        old_status = ca.status
        now = timezone.now()
        update_fields = ['status', 'updated_at']
        ca.status = new_status

        if new_status == CAStatus.IMPLEMENTED:
            ca.completed_by = changed_by
            ca.completed_at = now
            if not ca.implementation_date:
                ca.implementation_date = now.date()
            update_fields += ['completed_by', 'completed_at', 'implementation_date']
        elif new_status == CAStatus.VERIFIED:
            ca.verified_by = changed_by
            ca.verified_at = now
            ca.verification_notes = comment
            update_fields += ['verified_by', 'verified_at', 'verification_notes']
        elif new_status == CAStatus.CLOSED:
            ca.closed_by = changed_by
            ca.closed_at = now
            update_fields += ['closed_by', 'closed_at']
        elif new_status == CAStatus.IN_PROGRESS and old_status in (CAStatus.IMPLEMENTED, CAStatus.VERIFIED):
            # Sent back: completion and verification must be recorded again.
            ca.completed_by = ca.completed_at = ca.verified_by = ca.verified_at = None
            update_fields += ['completed_by', 'completed_at', 'verified_by', 'verified_at']
        elif new_status == CAStatus.REOPENED:
            ca.closed_by = ca.closed_at = None
            ca.completed_by = ca.completed_at = ca.verified_by = ca.verified_at = None
            update_fields += ['closed_by', 'closed_at', 'completed_by', 'completed_at', 'verified_by', 'verified_at']

        ca.save(update_fields=update_fields)

        CorrectiveActionStatusHistory.objects.create(
            corrective_action=ca,
            organization=ca.organization,
            from_status=old_status,
            to_status=new_status,
            changed_by=changed_by,
            comment=comment,
        )

        if new_status == CAStatus.CLOSED and ca.source_investigation_id:
            from apps.investigations.services import InvestigationService
            InvestigationService.actions_closed(ca.source_investigation)

        logger.info(
            'CorrectiveAction status transitioned',
            extra={
                'ca_id': str(ca.id),
                'from_status': old_status,
                'to_status': new_status,
                'changed_by': str(changed_by.id),
            },
        )
        return ca

    @staticmethod
    @transaction.atomic
    def record_external_notification(*, ca: CorrectiveAction, data: dict, recorded_by: User) -> ExternalNotification:
        """Evidence that the external party was told. Never changes the status."""
        if ca.responsibility != Responsibility.EXTERNAL:
            raise CAServiceError('Notifications are recorded only for external actions.')
        if ca.status == CAStatus.CLOSED:
            raise CAServiceError('The action is closed.')
        if not CorrectiveActionService.can_work(ca, recorded_by):
            raise TransitionPermissionError('Only HSE or the people working this action can record notifications.')
        return ExternalNotification.objects.create(
            organization=ca.organization, corrective_action=ca, recorded_by=recorded_by, **data,
        )

    @staticmethod
    @transaction.atomic
    def record_site_verification(*, ca: CorrectiveAction, data: dict, verified_by: User) -> SiteVerification:
        """
        GPS site visit for an external action. A "corrected" outcome completes
        the action (→ implemented); HSE verification and closure still follow.
        """
        if ca.responsibility != Responsibility.EXTERNAL:
            raise CAServiceError('Site verifications are recorded only for external actions.')
        if ca.status not in (CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.REOPENED):
            raise CAServiceError(f"Site verification is not expected in '{ca.status}' status.")
        if not (verified_by.has_capability(Capability.OHS_MANAGE) or ca.follow_up_owner_id == verified_by.id):
            raise TransitionPermissionError('Only the GPS follow-up owner or HSE can record a site verification.')

        visit = SiteVerification.objects.create(
            organization=ca.organization, corrective_action=ca, verified_by=verified_by, **data,
        )
        if visit.outcome == SiteVerificationOutcome.CORRECTED:
            if ca.status != CAStatus.IN_PROGRESS:
                CorrectiveActionService.transition_status(
                    ca=ca, new_status=CAStatus.IN_PROGRESS, changed_by=verified_by,
                    comment='Site visit recorded.',
                )
            CorrectiveActionService.transition_status(
                ca=ca, new_status=CAStatus.IMPLEMENTED, changed_by=verified_by,
                comment=f'Correction confirmed on site on {visit.visited_on}.',
                via_site_verification=True,
            )
        return visit

    @staticmethod
    @transaction.atomic
    def add_effectiveness_review(
        *,
        ca: CorrectiveAction,
        data: dict,
        reviewer: User,
    ) -> EffectivenessReview:
        """
        Record an effectiveness review after HSE verification. It never closes
        the action: "fully effective" lets HSE close it; partially or not
        effective sends it back to In Progress for further work.
        """
        if not reviewer.has_capability(Capability.OHS_MANAGE):
            raise TransitionPermissionError('Only the HSE Manager records effectiveness reviews.')
        if ca.status != CAStatus.VERIFIED:
            raise EffectivenessReviewError(
                'Effectiveness reviews are recorded after HSE verification '
                f"(status '{CAStatus.VERIFIED}'). Current status: '{ca.status}'."
            )
        if ca.effectiveness_requirement == EffectivenessRequirement.NOT_APPLICABLE:
            raise EffectivenessReviewError('This action is marked "effectiveness review not applicable".')

        review = EffectivenessReview.objects.create(
            corrective_action=ca,
            organization=ca.organization,
            reviewer=reviewer,
            **data,
        )

        if review.rating != EffectivenessRating.FULLY_EFFECTIVE:
            label = EffectivenessRating(review.rating).label
            CorrectiveActionService.transition_status(
                ca=ca,
                new_status=CAStatus.IN_PROGRESS,
                changed_by=reviewer,
                comment=(
                    f'Returned to In Progress after effectiveness review '
                    f'rated "{label}" on {review.review_date}.'
                ),
            )

        logger.info(
            'EffectivenessReview recorded',
            extra={
                'ca_id': str(ca.id),
                'review_id': str(review.id),
                'rating': review.rating,
                'reviewer': str(reviewer.id),
            },
        )
        return review

    @staticmethod
    @transaction.atomic
    def soft_delete(*, ca: CorrectiveAction, deleted_by: User) -> None:
        ca.is_deleted = True
        ca.deleted_at = timezone.now()
        ca.deleted_by = deleted_by
        ca.save(update_fields=['is_deleted', 'deleted_at', 'deleted_by', 'updated_at'])

    @staticmethod
    def get_organization_stats(organization_id) -> dict:
        from django.db.models import Count, Q

        now = timezone.now()
        this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        base_qs = CorrectiveAction.objects.filter(
            organization_id=organization_id,
            is_deleted=False,
        )

        return base_qs.aggregate(
            total=Count('id'),
            this_month=Count('id', filter=Q(created_at__gte=this_month_start)),
            open_count=Count('id', filter=Q(status__in=OPEN_STATUSES)),
            pending_review_count=Count('id', filter=Q(status__in=[CAStatus.IMPLEMENTED, CAStatus.VERIFIED])),
            closed_count=Count('id', filter=Q(status=CAStatus.CLOSED)),
            overdue_count=Count('id', filter=Q(
                target_date__lt=now.date(),
                status__in=[CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.REOPENED],
            )),
        )

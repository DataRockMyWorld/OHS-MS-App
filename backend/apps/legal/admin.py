from django.contrib import admin

from apps.context.admin import ReadOnlyAdmin
from .models import AiRequest, Decision, Evaluation, LegalReview, LegalSource, Renewal, Requirement


@admin.register(LegalSource)
class LegalSourceAdmin(ReadOnlyAdmin):
    list_display = ('code', 'title', 'citation', 'verification', 'organization')
    list_filter = ('organization',)


@admin.register(Requirement)
class RequirementAdmin(ReadOnlyAdmin):
    list_display = ('ref', 'kind', 'theme', 'applicability', 'status', 'review_due', 'organization')
    list_filter = ('kind', 'applicability', 'status', 'organization')


@admin.register(Evaluation)
class EvaluationAdmin(ReadOnlyAdmin):
    list_display = ('number', 'requirement', 'status', 'evaluated_on', 'evaluator')


@admin.register(Renewal)
class RenewalAdmin(ReadOnlyAdmin):
    list_display = ('ref', 'document_type', 'asset', 'expiry_date', 'organization')


@admin.register(Decision)
class DecisionAdmin(ReadOnlyAdmin):
    list_display = ('ref', 'requirement_refs', 'decided_on', 'organization')


@admin.register(LegalReview)
class LegalReviewAdmin(ReadOnlyAdmin):
    list_display = ('kind', 'held_on', 'next_due', 'organization')


@admin.register(AiRequest)
class AiRequestAdmin(ReadOnlyAdmin):
    list_display = ('kind', 'status', 'asked_by', 'created_at', 'organization')

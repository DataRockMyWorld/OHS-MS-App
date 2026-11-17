from django.contrib import admin

from apps.context.admin import ReadOnlyAdmin
from .models import Hazard, HazardAssessment, HiraReview


@admin.register(HazardAssessment)
class HazardAssessmentAdmin(ReadOnlyAdmin):
    list_display = ['code', 'title', 'organization']


@admin.register(Hazard)
class HazardAdmin(ReadOnlyAdmin):
    list_display = ['ref', 'source_ref', 'assessment', 'organization', 'is_deleted']
    search_fields = ['ref', 'hazard', 'activity']


@admin.register(HiraReview)
class HiraReviewAdmin(ReadOnlyAdmin):
    list_display = ['held_on', 'next_review_due', 'organization']

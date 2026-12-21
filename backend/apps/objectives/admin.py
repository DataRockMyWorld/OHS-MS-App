from django.contrib import admin

from apps.context.admin import ReadOnlyAdmin
from .models import Indicator, Measurement, Objective, ObjectiveYear, ProgrammeStep, QuarterScore


@admin.register(ObjectiveYear)
class ObjectiveYearAdmin(ReadOnlyAdmin):
    list_display = ('year', 'status', 'document_number', 'organization')


@admin.register(Objective)
class ObjectiveAdmin(ReadOnlyAdmin):
    list_display = ('ref', 'title', 'weight', 'assessment', 'organization')
    list_filter = ('year', 'organization')


@admin.register(Indicator)
class IndicatorAdmin(ReadOnlyAdmin):
    list_display = ('name', 'objective', 'target', 'unit', 'source')


@admin.register(ProgrammeStep)
class ProgrammeStepAdmin(ReadOnlyAdmin):
    list_display = ('objective', 'number', 'action', 'due_date', 'status')


admin.site.register([Measurement, QuarterScore], ReadOnlyAdmin)

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import InputDefinitionViewSet, MonthlyReportViewSet

router = DefaultRouter()
router.register(r'monthly-reports', MonthlyReportViewSet, basename='monthly-report')
router.register(r'report-inputs', InputDefinitionViewSet, basename='report-input')

urlpatterns = [path('', include(router.urls))]

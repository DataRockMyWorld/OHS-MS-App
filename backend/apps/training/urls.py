from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttentionView, AuthorizationViewSet, EmployeeProfileView, EmployeeViewSet, EvidenceFileView, MatrixView,
    MyTrainingView, OverviewView, RecordView, RequirementViewSet, SessionViewSet, WorkbookExportView,
    WorkbookImportView,
)

router = DefaultRouter()
router.register(r'training/requirements', RequirementViewSet, basename='competence-requirement')
router.register(r'training/sessions', SessionViewSet, basename='training-session')
router.register(r'training/employees', EmployeeViewSet, basename='training-employee')
router.register(r'training/authorizations', AuthorizationViewSet, basename='task-authorization')

urlpatterns = [
    path('training/overview/', OverviewView.as_view(), name='training-overview'),
    path('training/matrix/', MatrixView.as_view(), name='training-matrix'),
    path('training/attention/', AttentionView.as_view(), name='training-attention'),
    path('training/me/', MyTrainingView.as_view(), name='training-me'),
    path('training/employees/<uuid:pk>/profile/', EmployeeProfileView.as_view(), name='training-employee-profile'),
    path('training/employees/<uuid:employee_id>/requirements/<uuid:requirement_id>/', RecordView.as_view(),
         name='training-record'),
    path('training/employees/<uuid:employee_id>/requirements/<uuid:requirement_id>/<str:step>/', RecordView.as_view(),
         name='training-record-step'),
    path('training/evidence/<uuid:event_id>/', EvidenceFileView.as_view(), name='training-evidence'),
    path('training/workbook/import/', WorkbookImportView.as_view(), name='training-workbook-import'),
    path('training/workbook/export/', WorkbookExportView.as_view(), name='training-workbook-export'),
    path('', include(router.urls)),
]

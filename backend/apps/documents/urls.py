from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ChangeRequestViewSet, ControlledCopyViewSet, DocumentLogoView, DocumentSettingsView, DocumentViewSet, RecordClassViewSet,
    RecordViewSet, RevisionViewSet,
)

router = DefaultRouter()
router.register(r'documents', DocumentViewSet, basename='document')
router.register(r'document-revisions', RevisionViewSet, basename='document-revision')
router.register(r'controlled-copies', ControlledCopyViewSet, basename='controlled-copy')
router.register(r'document-change-requests', ChangeRequestViewSet, basename='document-change-request')
router.register(r'record-classes', RecordClassViewSet, basename='record-class')
router.register(r'records', RecordViewSet, basename='record')

urlpatterns = [
    path('document-settings/', DocumentSettingsView.as_view(), name='document-settings'),
    path('document-settings/logo/', DocumentLogoView.as_view(), name='document-logo'),
    path('', include(router.urls)),
]

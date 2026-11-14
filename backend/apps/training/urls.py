from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttentionView, EvidenceFileView, MatrixView, RecordView, RequirementViewSet, SessionViewSet, WorkerProfileView,
)

router = DefaultRouter()
router.register(r'training/requirements', RequirementViewSet, basename='competence-requirement')
router.register(r'training/sessions', SessionViewSet, basename='training-session')

urlpatterns = [
    path('training/matrix/', MatrixView.as_view(), name='training-matrix'),
    path('training/attention/', AttentionView.as_view(), name='training-attention'),
    path('training/workers/<uuid:user_id>/', WorkerProfileView.as_view(), name='training-worker'),
    path('training/workers/<uuid:user_id>/requirements/<uuid:requirement_id>/', RecordView.as_view(), name='training-record'),
    path('training/workers/<uuid:user_id>/requirements/<uuid:requirement_id>/<str:step>/', RecordView.as_view(),
         name='training-record-step'),
    path('training/evidence/<uuid:event_id>/', EvidenceFileView.as_view(), name='training-evidence'),
    path('', include(router.urls)),
]

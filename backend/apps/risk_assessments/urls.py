from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register('hira/assessments', views.AssessmentViewSet, basename='hira-assessment')
router.register('hira/hazards', views.HazardViewSet, basename='hira-hazard')
router.register('hira/reviews', views.ReviewViewSet, basename='hira-review')
router.register('hira/validation', views.ValidationViewSet, basename='hira-validation')

urlpatterns = [
    path('hira/summary/', views.SummaryView.as_view(), name='hira-summary'),
    path('', include(router.urls)),
]

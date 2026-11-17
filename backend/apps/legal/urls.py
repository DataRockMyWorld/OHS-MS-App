from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register('legal/sources', views.SourceViewSet, basename='legal-source')
router.register('legal/requirements', views.RequirementViewSet, basename='legal-requirement')
router.register('legal/renewals', views.RenewalViewSet, basename='legal-renewal')
router.register('legal/decisions', views.DecisionViewSet, basename='legal-decision')
router.register('legal/reviews', views.ReviewViewSet, basename='legal-review')
router.register('legal/ai', views.AiViewSet, basename='legal-ai')

urlpatterns = [
    path('legal/summary/', views.SummaryView.as_view(), name='legal-summary'),
    path('', include(router.urls)),
]

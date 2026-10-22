from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import IssueViewSet, LeagueView, PITargetView, PotentialIncidentViewSet

router = DefaultRouter()
router.register(r'potential-incidents', PotentialIncidentViewSet, basename='potential-incident')
router.register(r'issues', IssueViewSet, basename='issue')

urlpatterns = [
    path('', include(router.urls)),
    path('pi-league/', LeagueView.as_view(), name='pi-league'),
    path('pi-targets/', PITargetView.as_view(), name='pi-targets'),
]

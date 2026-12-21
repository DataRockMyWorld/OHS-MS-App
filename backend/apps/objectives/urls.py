from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
# Before 'objectives', whose detail route would otherwise match these names.
router.register('objectives/years', views.YearViewSet, basename='objective-year')
router.register('objectives/indicators', views.IndicatorViewSet, basename='objective-indicator')
router.register('objectives/steps', views.StepViewSet, basename='objective-step')
router.register('objectives', views.ObjectiveViewSet, basename='objective')

urlpatterns = [path('', include(router.urls))]

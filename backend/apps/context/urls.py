from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=True)
router.register('context/issues', views.IssueViewSet, basename='context-issue')            # 4.1
router.register('context/parties', views.PartyViewSet, basename='context-party')           # 4.2
router.register('context/risks', views.RiskViewSet, basename='context-risk')               # 6.1
router.register('context/reviews', views.ReviewViewSet, basename='context-review')
router.register('context/imports', views.ImportViewSet, basename='context-import')

urlpatterns = [
    path('context/scope/', views.ScopeView.as_view(), name='context-scope'),                  # 4.3
    path('context/matrix/', views.MatrixView.as_view(), name='context-matrix'),
    path('context/control/<str:register>/', views.ControlView.as_view(), name='context-control'),
    path('context/summary/', views.ContextSummaryView.as_view(), name='context-summary'),
    path('context/export/<str:register>/', views.ExportView.as_view(), name='context-export'),
    path('', include(router.urls)),
]

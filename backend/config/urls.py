from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenBlacklistView,
)

api_v1_urlpatterns = [
    # Auth
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/token/blacklist/', TokenBlacklistView.as_view(), name='token_blacklist'),

    # Accounts
    path('', include('apps.accounts.urls')),
    path('', include('apps.core.urls')),

    # Feature modules
    path('', include('apps.incidents.urls')),
    path('', include('apps.investigations.urls')),
    path('', include('apps.corrective_actions.urls')),

    # Dashboard
    path('', include('apps.dashboard.urls')),

    # Objectives & KPIs
    path('', include('apps.objectives.urls')),

    # Context Register (ISO 45001 Clauses 4.1 & 4.2)
    path('', include('apps.context.urls')),

    # Risk Assessments / HIRA
    path('', include('apps.risk_assessments.urls')),

    # Audits & Inspections
    path('', include('apps.audits.urls')),

    # Legal Register
    path('', include('apps.legal.urls')),

    # Potential incidents, issues, PI targets and league
    path('', include('apps.observations.urls')),

    # Documented information: controlled documents, external documents, records
    path('', include('apps.documents.urls')),

    # Monthly OHS reports
    path('', include('apps.monthly_reports.urls')),

    # Competence, training and awareness
    path('', include('apps.training.urls')),

    # Public (anonymous reporting — no auth required)
    path('', include('apps.incidents.public_urls')),
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include(api_v1_urlpatterns)),

    # API schema / docs
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

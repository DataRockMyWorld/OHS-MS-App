"""
Overview API: the attention queue and the month at a glance, in one round-trip.
Computed on request from the source modules; nothing is stored.
"""
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.core.permissions import HasCapability
from apps.monthly_reports.services import ReportServiceError, parse_month
from apps.observations.services import month_start

from .services import attention, glance


class DashboardView(APIView):
    permission_classes = [HasCapability.of(Capability.DASHBOARD_VIEW)]

    def get(self, request):
        this_month = month_start(timezone.localdate())
        try:
            first = parse_month(request.query_params['month']) if 'month' in request.query_params else this_month
        except ReportServiceError as exc:
            return Response({'detail': str(exc)}, status=400)
        if first > this_month:
            return Response({'detail': 'That month has not started.'}, status=400)
        if not request.user.organization_id:
            return Response({'detail': 'The overview is per organization.'}, status=400)
        return Response({
            'attention': attention(request.user),
            'glance': glance(request.user, first),
        })

from rest_framework import serializers
from rest_framework.generics import ListAPIView

from apps.core.permissions import requires
from .models import Site


class SiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = ['id', 'name', 'city']


class SiteListView(ListAPIView):
    """Active sites of the member's organization (report forms pick from these)."""
    permission_classes = [requires(read=None)]
    serializer_class = SiteSerializer
    pagination_class = None

    def get_queryset(self):
        return Site.objects.filter(organization_id=self.request.user.organization_id, is_active=True).order_by('name')

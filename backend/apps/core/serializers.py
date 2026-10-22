"""
Tenant validation for related fields on write serializers.

``TenantScopedSerializerMixin`` narrows the queryset of every writable related
field to the requesting member's organization, so another tenant's ID is
rejected with the same "does not exist" error as an unknown ID (existence is
not leaked). Models without a direct ``organization`` FK declare a ``TENANT_LOOKUP`` path
(e.g. ``'audit__organization_id'``). It fails closed: a writable related field
whose model has neither must be named in ``Meta.tenant_scope_exempt``, or
the serializer raises ImproperlyConfigured. Serializers using it must be given
``context={'request': request}`` — without it every related ID is rejected.
"""
from django.core.exceptions import ImproperlyConfigured
from rest_framework.relations import ManyRelatedField, RelatedField

from .models import Organization


def scope_to_organization(queryset, organization_id):
    """Narrow to one organization; None if the model is not tenant-owned."""
    model = queryset.model
    if model is Organization:
        lookup = 'pk'
    elif getattr(model, 'TENANT_LOOKUP', None):
        lookup = model.TENANT_LOOKUP
    elif any(f.name == 'organization' for f in model._meta.fields):
        lookup = 'organization_id'
    else:
        return None
    if organization_id is None:
        return queryset.none()
    return queryset.filter(**{lookup: organization_id})


class TenantScopedSerializerMixin:

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        org_id = getattr(user, 'organization_id', None)
        exempt = set(getattr(getattr(self, 'Meta', None), 'tenant_scope_exempt', ()))

        for name, field in fields.items():
            relation = field.child_relation if isinstance(field, ManyRelatedField) else field
            if field.read_only or not isinstance(relation, RelatedField) or name in exempt:
                continue
            if relation.queryset is None:
                continue
            scoped = scope_to_organization(relation.queryset, org_id)
            if scoped is None:
                raise ImproperlyConfigured(
                    f'{type(self).__name__}.{name} relates to {relation.queryset.model.__name__}, '
                    'which has no organization. Scope it explicitly or list it in Meta.tenant_scope_exempt.'
                )
            relation.queryset = scoped
        return fields

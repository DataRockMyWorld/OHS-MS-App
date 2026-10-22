"""
Shared helpers for API tests. Synthetic data only: every organization, user
and record created here is fictional.
"""
from datetime import date

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import Organization, Site, Department


def make_org(slug: str, **extra) -> Organization:
    return Organization.objects.create(name=f'{slug.title()} Test Org', slug=slug, **extra)


def make_user(org: Organization | None, role: str, handle: str) -> User:
    return User.objects.create_user(
        username=handle,
        email=f'{handle}@example.test',
        password='not-a-real-password',
        first_name=handle.split('-')[0].title(),
        last_name='Tester',
        organization=org,
        role=role,
    )


def make_member(org: Organization, profile: str, handle: str, extra=()) -> User:
    """A member with an explicit access profile and extra capability grants."""
    from apps.accounts.services import AccessService
    user = make_user(org, 'employee', handle)
    AccessService.set_access(user=user, profile=profile, extra_capabilities=extra, changed_by=None)
    return user


def make_site(org: Organization, name: str = 'Main site') -> Site:
    return Site.objects.create(organization=org, name=name)


def make_department(org: Organization, name: str = 'Operations') -> Department:
    return Department.objects.create(organization=org, name=name)


def client_for(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def incident_payload(**overrides) -> dict:
    payload = {
        'title': 'Synthetic incident',
        'incident_type': 'near_miss',
        'date_of_incident': date.today().isoformat(),
        'description': 'Synthetic description for tests.',
    }
    payload.update(overrides)
    return payload


def result_ids(response) -> set[str]:
    """IDs from a list response, paginated (`results`) or not."""
    data = response.json()
    rows = data['results'] if isinstance(data, dict) and 'results' in data else data
    return {str(row['id']) for row in rows}

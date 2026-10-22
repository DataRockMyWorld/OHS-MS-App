"""
Public anonymous reporting is controlled per organization and enforced by the
backend. A disabled organization must be indistinguishable from an unknown
slug, and must accept nothing.
"""
from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from apps.core.testing import client_for, make_org, make_user, result_ids
from apps.incidents.models import AnonymousIncidentReport


def report_payload(**overrides):
    payload = {
        'title': 'Anonymous concern',
        'description': 'Synthetic anonymous report.',
        'incident_type': 'near_miss',
        'date_of_incident': date.today().isoformat(),
    }
    payload.update(overrides)
    return payload


class PublicAnonymousReportTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.disabled_org = make_org('anon-off')
        cls.enabled_org = make_org('anon-on', anonymous_reporting_enabled=True)
        cls.inactive_org = make_org('anon-inactive', anonymous_reporting_enabled=True, is_active=False)

    def setUp(self):
        self.public = APIClient()

    def url(self, slug):
        return f'/api/v1/public/report/{slug}/'

    def test_new_organizations_have_reporting_disabled(self):
        self.assertFalse(make_org('anon-default').anonymous_reporting_enabled)

    def test_disabled_organization_rejects_reports(self):
        response = self.public.post(self.url('anon-off'), report_payload(), format='json')
        self.assertEqual(response.status_code, 404)
        self.assertFalse(AnonymousIncidentReport.objects.filter(organization=self.disabled_org).exists())

    def test_disabled_and_unknown_slugs_look_identical(self):
        disabled = self.public.get(self.url('anon-off'))
        unknown = self.public.get(self.url('no-such-org'))
        self.assertEqual(disabled.status_code, 404)
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(disabled.json(), unknown.json())

    def test_inactive_organization_rejects_reports(self):
        response = self.public.post(self.url('anon-inactive'), report_payload(), format='json')
        self.assertEqual(response.status_code, 404)

    def test_enabled_organization_accepts_reports(self):
        availability = self.public.get(self.url('anon-on'))
        self.assertEqual(availability.status_code, 200)
        self.assertEqual(availability.json(), {'organization_name': self.enabled_org.name})

        response = self.public.post(self.url('anon-on'), report_payload(), format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(AnonymousIncidentReport.objects.filter(organization=self.enabled_org).count(), 1)

    def test_enabled_organization_still_validates_input(self):
        response = self.public.post(
            self.url('anon-on'), report_payload(incident_type='not-a-type'), format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_disabling_keeps_existing_reports(self):
        self.public.post(self.url('anon-on'), report_payload(), format='json')
        self.enabled_org.anonymous_reporting_enabled = False
        self.enabled_org.save(update_fields=['anonymous_reporting_enabled'])

        self.assertEqual(self.public.post(self.url('anon-on'), report_payload(), format='json').status_code, 404)
        self.assertEqual(AnonymousIncidentReport.objects.filter(organization=self.enabled_org).count(), 1)


class AnonymousReportReviewTests(TestCase):
    """Reports may include reporter contact details; review is HSE Manager+ only."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('anon-review', anonymous_reporting_enabled=True)
        cls.other_org = make_org('anon-review-other', anonymous_reporting_enabled=True)
        cls.hse = make_user(cls.org, 'hse_manager', 'hana-anon')
        cls.supervisor = make_user(cls.org, 'supervisor', 'sam-anon')
        cls.employee = make_user(cls.org, 'employee', 'emma-anon')
        cls.report = AnonymousIncidentReport.objects.create(
            organization=cls.org, title='Concern', description='Synthetic',
            date_of_incident=date.today(), reporter_contact='synthetic contact',
        )
        cls.other_report = AnonymousIncidentReport.objects.create(
            organization=cls.other_org, title='Elsewhere', description='Synthetic',
            date_of_incident=date.today(),
        )

    def test_hse_manager_reviews_own_organization_reports(self):
        client = client_for(self.hse)
        ids = result_ids(client.get('/api/v1/anonymous-reports/'))
        self.assertEqual(ids, {str(self.report.id)})

        response = client.patch(
            f'/api/v1/anonymous-reports/{self.report.id}/', {'is_reviewed': True}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.is_reviewed)
        self.assertEqual(self.report.reviewed_by, self.hse)

    def test_lower_roles_cannot_read_or_review(self):
        for user in (self.employee, self.supervisor):
            client = client_for(user)
            with self.subTest(role=user.role):
                self.assertEqual(client.get('/api/v1/anonymous-reports/').status_code, 403)
                self.assertEqual(client.get(f'/api/v1/anonymous-reports/{self.report.id}/').status_code, 403)
                self.assertEqual(
                    client.patch(f'/api/v1/anonymous-reports/{self.report.id}/',
                                 {'is_reviewed': True}, format='json').status_code,
                    403,
                )
        self.report.refresh_from_db()
        self.assertFalse(self.report.is_reviewed)

    def test_unauthenticated_cannot_list(self):
        self.assertEqual(APIClient().get('/api/v1/anonymous-reports/').status_code, 401)

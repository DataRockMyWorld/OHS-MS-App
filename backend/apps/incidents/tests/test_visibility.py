"""
Row-level visibility inside one organization: employees only see the incidents
they reported; auditors read but never write.
"""
from django.test import TestCase

from apps.core.testing import client_for, incident_payload, make_org, make_user, result_ids
from apps.incidents.models import Incident


class IncidentVisibilityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('visibility')
        cls.hse = make_user(cls.org, 'hse_manager', 'hana-vis')
        cls.employee = make_user(cls.org, 'employee', 'emma-vis')
        cls.colleague = make_user(cls.org, 'employee', 'colin-vis')
        cls.auditor = make_user(cls.org, 'auditor', 'aldo-vis')

    def report(self, user, **overrides):
        response = client_for(user).post('/api/v1/incidents/', incident_payload(**overrides), format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()['id']

    def test_employee_lists_only_own_incidents(self):
        own = self.report(self.employee)
        other = self.report(self.colleague)
        ids = result_ids(client_for(self.employee).get('/api/v1/incidents/'))
        self.assertIn(own, ids)
        self.assertNotIn(other, ids)

    def test_employee_cannot_open_colleagues_incident_by_id(self):
        other = self.report(self.colleague)
        response = client_for(self.employee).get(f'/api/v1/incidents/{other}/')
        self.assertEqual(response.status_code, 404)

    def test_hse_manager_sees_all_organization_incidents(self):
        ids = {self.report(self.employee), self.report(self.colleague)}
        self.assertTrue(ids <= result_ids(client_for(self.hse).get('/api/v1/incidents/')))

    def test_employee_edits_own_draft_but_not_after_submission(self):
        own = self.report(self.employee)
        client = client_for(self.employee)
        self.assertEqual(
            client.patch(f'/api/v1/incidents/{own}/', {'title': 'Edited'}, format='json').status_code, 200,
        )
        self.assertEqual(client.post(f'/api/v1/incidents/{own}/submit/').status_code, 200)
        self.assertEqual(
            client.patch(f'/api/v1/incidents/{own}/', {'title': 'Again'}, format='json').status_code, 403,
        )
        self.assertEqual(Incident.objects.get(id=own).title, 'Edited')

    def test_employee_cannot_transition_status(self):
        own = self.report(self.employee)
        response = client_for(self.employee).post(
            f'/api/v1/incidents/{own}/transition/', {'new_status': 'reported'}, format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_legacy_auditor_reads_all_and_can_report(self):
        # M2: auditors map to Management Observer + records.view_all; GPS
        # observers may submit reports. They still cannot edit others' records.
        incident = self.report(self.employee)
        client = client_for(self.auditor)
        self.assertIn(incident, result_ids(client.get('/api/v1/incidents/')))
        self.assertEqual(client.post('/api/v1/incidents/', incident_payload(), format='json').status_code, 201)
        self.assertEqual(
            client.patch(f'/api/v1/incidents/{incident}/', {'title': 'Changed'}, format='json').status_code, 403,
        )

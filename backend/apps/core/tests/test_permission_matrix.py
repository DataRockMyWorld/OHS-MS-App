"""
Permission matrix: access profile (and legacy role) × endpoint × read/write/delete.

Each register module must be enforced on the backend, not only hidden in the
frontend. GPS rules: HSE Manager manages OHS; Staff report and see their own
records and assigned actions; Management Observers report and see dashboards
and reports; anything else must be explicitly granted.
"""
import uuid
from datetime import date, timedelta

from django.test import TestCase

from apps.accounts.capabilities import Capability
from apps.audits.models import Audit
from apps.context.models import ContextIssue, InterestedParty, RiskOrOpportunity
from apps.core.testing import client_for, incident_payload, make_member, make_org, make_user, result_ids
from apps.corrective_actions.services import CorrectiveActionService
from apps.legal.models import LegalSource, Requirement
from apps.objectives.models import Objective, ObjectiveYear
from apps.risk_assessments.models import Hazard, HazardAssessment

TODAY = date.today()


class PermissionMatrixTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('matrix')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-hse')
        cls.staff = make_member(cls.org, 'staff', 'sam-staff')
        cls.observer = make_member(cls.org, 'management_observer', 'olu-observer')
        cls.viewer = make_member(cls.org, 'staff', 'vic-viewer', extra=[Capability.REGISTERS_VIEW])
        cls.supervisor = make_user(cls.org, 'supervisor', 'sue-legacy')  # legacy role, mapped by signal
        cls.area = HazardAssessment.objects.create(organization=cls.org, code='HO', title='Head office', created_by=cls.hse)
        cls.year = ObjectiveYear.objects.create(organization=cls.org, year=2027, created_by=cls.hse)
        cls.law = LegalSource.objects.create(organization=cls.org, code='LAW01', title='Act', created_by=cls.hse)

    # ── Registers ────────────────────────────────────────────────────────────

    def register_cases(self):
        """(label, list URL, create payload, factory for an existing object → detail URL)."""
        org, hse = self.org, self.hse
        return [
            ('context issue', '/api/v1/context/issues/', {'scope': 'internal', 'description': 'Issue'},
             lambda: f"/api/v1/context/issues/{ContextIssue.objects.create(organization=org, ref=f'INT-{uuid.uuid4().int % 10000}', scope='internal', description='x', created_by=hse).id}/"),
            ('interested party', '/api/v1/context/parties/', {'scope': 'external', 'name': 'Party'},
             lambda: f"/api/v1/context/parties/{InterestedParty.objects.create(organization=org, ref=f'IP-E-{uuid.uuid4().int % 10000}', scope='external', name='x', created_by=hse).id}/"),
            ('risk/opportunity', '/api/v1/context/risks/', {'risk': 'Risk'},
             lambda: f"/api/v1/context/risks/{RiskOrOpportunity.objects.create(organization=org, ref=f'RO-{uuid.uuid4().int % 10000}', risk='x', created_by=hse).id}/"),
            ('legal requirement', '/api/v1/legal/requirements/', {'source': str(self.law.id), 'requirement': 'Duty'},
             lambda: f"/api/v1/legal/requirements/{Requirement.objects.create(organization=org, ref=f'GPS-LR-{uuid.uuid4().int % 10000}', source=self.law, requirement='x', created_by=hse).id}/"),
            ('HIRA hazard', '/api/v1/hira/hazards/', {'assessment': str(self.area.id), 'hazard': 'Hazard'},
             lambda: f"/api/v1/hira/hazards/{Hazard.objects.create(organization=org, assessment=self.area, ref=f'HO-{uuid.uuid4().int % 10000}', hazard='x', created_by=hse).id}/"),
            ('audit', '/api/v1/audits/', {'title': 'Audit', 'planned_date': TODAY.isoformat()},
             lambda: f"/api/v1/audits/{Audit.objects.create(organization=org, title='x', planned_date=TODAY, created_by=hse).id}/"),
            ('objective', '/api/v1/objectives/', {'year': str(self.year.id), 'title': 'Objective'},
             lambda: f"/api/v1/objectives/{Objective.objects.create(organization=org, year=self.year, number=(n := uuid.uuid4().int % 30000), ref=f'OBJ-{n}', title='x', created_by=hse).id}/"),
        ]

    def test_registers_hidden_from_staff_and_observers(self):
        for label, list_url, _payload, make in self.register_cases():
            detail = make()
            for user in (self.staff, self.observer):
                client = client_for(user)
                with self.subTest(label, user=user.username):
                    self.assertEqual(client.get(list_url).status_code, 403)
                    self.assertEqual(client.get(detail).status_code, 403)
                    self.assertEqual(client.patch(detail, {'title': 'Changed'}, format='json').status_code, 403)
                    self.assertEqual(client.delete(detail).status_code, 403)

    def test_registers_read_only_with_registers_view(self):
        for label, list_url, payload, make in self.register_cases():
            detail = make()
            for user in (self.viewer, self.supervisor):
                client = client_for(user)
                with self.subTest(label, user=user.username):
                    self.assertEqual(client.get(list_url).status_code, 200)
                    self.assertEqual(client.get(detail).status_code, 200)
                    self.assertEqual(client.post(list_url, payload, format='json').status_code, 403)
                    self.assertEqual(client.patch(detail, {'title': 'Changed'}, format='json').status_code, 403)
                    self.assertEqual(client.delete(detail).status_code, 403)

    def test_hse_manager_manages_registers(self):
        client = client_for(self.hse)
        for label, list_url, payload, make in self.register_cases():
            detail = make()
            with self.subTest(label):
                created = client.post(list_url, payload, format='json')
                self.assertEqual(created.status_code, 201, created.content)
                self.assertEqual(client.patch(detail, {'title': 'Changed'}, format='json').status_code, 200)
                self.assertEqual(client.delete(detail).status_code, 204)

    def test_register_sub_resources_follow_the_register(self):
        audit = Audit.objects.create(organization=self.org, title='x', planned_date=TODAY, created_by=self.hse)
        legal = Requirement.objects.create(organization=self.org, ref='GPS-LR-900', source=self.law, requirement='x',
                                           created_by=self.hse)
        objective = Objective.objects.create(organization=self.org, year=self.year, number=900, ref='OBJ-900', title='x',
                                             created_by=self.hse)
        writes = [
            ('/api/v1/objectives/years/', {'year': 2028}),
            (f'/api/v1/objectives/years/{self.year.id}/approve/',
             {'approved_by_name': 'MD', 'approved_on': TODAY.isoformat(), 'evidence': 'x'}),
            (f'/api/v1/objectives/years/{self.year.id}/close/', {}),
            (f'/api/v1/objectives/{objective.id}/score/', {'quarter': 1, 'score': 3, 'evidence': 'x'}),
            (f'/api/v1/objectives/{objective.id}/indicators/', {'name': 'x'}),
            (f'/api/v1/objectives/{objective.id}/steps/', {'action': 'x'}),
            ('/api/v1/hira/assessments/', {'title': 'Stores'}),
            ('/api/v1/hira/reviews/', {'held_on': TODAY.isoformat(), 'reviewers': 'HSE'}),
            (f'/api/v1/audits/{audit.id}/findings/', {'title': 'f', 'description': 'd'}),
            (f'/api/v1/audits/{audit.id}/complete/', {}),
            (f'/api/v1/legal/requirements/{legal.id}/evaluate/',
             {'evaluated_on': TODAY.isoformat(), 'status': 'non_compliant', 'finding': 'x'}),
            ('/api/v1/legal/sources/', {'title': 'Act'}),
            ('/api/v1/legal/renewals/', {'document_type': 'Certificate'}),
            ('/api/v1/legal/decisions/', {'question': 'Applies?'}),
            ('/api/v1/legal/reviews/', {'kind': 'quarterly', 'held_on': TODAY.isoformat(), 'participants': 'HSE'}),
            ('/api/v1/context/scope/', {'scope_statement': 's'}),
        ]
        for url, payload in writes:
            with self.subTest(url):
                method = client_for(self.viewer).put if url.endswith('scope/') else client_for(self.viewer).post
                self.assertEqual(method(url, payload, format='json').status_code, 403)

    # ── Dashboards, reports, team ───────────────────────────────────────────

    def test_dashboard_and_reports(self):
        expectations = {
            self.hse: 200, self.observer: 200, self.supervisor: 200, self.staff: 403,
        }
        for user, code in expectations.items():
            client = client_for(user)
            with self.subTest(user=user.username):
                self.assertEqual(client.get('/api/v1/dashboard/').status_code, code)
                self.assertEqual(client.get('/api/v1/reports/metrics/').status_code, code)

    def test_team_directory_needs_team_view(self):
        self.assertEqual(client_for(self.staff).get('/api/v1/team/').status_code, 403)
        self.assertEqual(client_for(self.observer).get(f'/api/v1/team/{self.hse.id}/').status_code, 403)
        self.assertEqual(client_for(self.hse).get('/api/v1/team/').status_code, 200)
        # The lightweight picker (names only, for assignment) stays available to members.
        self.assertEqual(client_for(self.staff).get('/api/v1/users/').status_code, 200)

    def test_only_org_administer_edits_members(self):
        response = client_for(self.hse).patch(
            f'/api/v1/team/{self.staff.id}/', {'access_profile': 'hse_manager'}, format='json',
        )
        self.assertEqual(response.status_code, 403)

    # ── Training ────────────────────────────────────────────────────────────

    def test_training_records_need_training_maintain(self):
        keeper = make_member(self.org, 'staff', 'kim-keeper', extra=[Capability.TRAINING_MAINTAIN])
        expectations = {self.hse: 200, keeper: 200, self.staff: 403, self.observer: 403}
        for user, code in expectations.items():
            with self.subTest(user=user.username):
                self.assertEqual(client_for(user).get('/api/v1/training/attention/').status_code, code)
        # Everyone sees their own training record.
        self.assertEqual(client_for(self.staff).get('/api/v1/training/me/').status_code, 200)
        # The HSE Manager invites employees and deletes competencies; record keepers do not.
        from apps.training.services import EmployeeService
        from apps.training.services import RequirementService
        employee = EmployeeService.save(organization_id=self.org.id, by=keeper, data={'name': 'Pat Permission'})
        requirement = RequirementService.save(organization_id=self.org.id, by=self.hse, data={'name': 'Unused course'})
        for user, code in {keeper: 403, self.staff: 403}.items():
            with self.subTest(user=user.username):
                self.assertEqual(client_for(user).delete(f'/api/v1/training/requirements/{requirement.id}/').status_code,
                                 403)
                self.assertEqual(client_for(user).post(f'/api/v1/training/employees/{employee.id}/invite/',
                                                       {'email': 'pat@example.test'}, format='json').status_code, 403)
        self.assertEqual(client_for(self.hse).post(f'/api/v1/training/employees/{employee.id}/invite/',
                                                   {'email': 'pat@example.test'}, format='json').status_code, 200)
        self.assertEqual(client_for(self.hse).delete(f'/api/v1/training/requirements/{requirement.id}/').json(),
                         {'result': 'deleted'})
        # Staff cannot delete employees or planned sessions.
        self.assertEqual(client_for(self.staff).delete(f'/api/v1/training/employees/{employee.id}/').status_code, 403)

    def test_password_links_are_public(self):
        from rest_framework.test import APIClient
        anonymous = APIClient()
        self.assertEqual(anonymous.post('/api/v1/auth/forgot-password/', {'email': 'nobody@example.test'},
                                        format='json').status_code, 200)
        self.assertEqual(anonymous.get('/api/v1/auth/set-password/xx/yy/').status_code, 400)

    # ── Documents ───────────────────────────────────────────────────────────

    def test_document_control_needs_documents_maintain(self):
        officer = make_member(self.org, 'staff', 'hal-officer', extra=[Capability.DOCUMENTS_MAINTAIN])
        expectations = {self.hse: 200, officer: 200, self.staff: 403, self.observer: 403, self.viewer: 403}
        for user, code in expectations.items():
            with self.subTest(user=user.username):
                self.assertEqual(client_for(user).get('/api/v1/documents/attention/').status_code, code)
                self.assertEqual(client_for(user).get('/api/v1/document-settings/').status_code, code)
        # The library and change requests are open to every member.
        for user in (self.staff, self.observer):
            with self.subTest(user=user.username):
                self.assertEqual(client_for(user).get('/api/v1/documents/').status_code, 200)
                self.assertEqual(client_for(user).get('/api/v1/document-change-requests/').status_code, 200)
        # Numbering and approvals stay with the HSE Manager.
        self.assertEqual(
            client_for(officer).patch('/api/v1/document-settings/', {'id_prefix': 'X'}, format='json').status_code, 403,
        )
        # Writing and previewing documents: controllers; importing approved documents and the logo: HSE Manager.
        for user, code in expectations.items():
            with self.subTest(user=user.username, check='logo'):
                self.assertEqual(client_for(user).get('/api/v1/document-settings/logo/').status_code,
                                 404 if code == 200 else 403)
        for user in (officer, self.staff, self.observer, self.viewer):
            with self.subTest(user=user.username, check='import'):
                self.assertEqual(client_for(user).post('/api/v1/documents/import-docx/', {}, format='multipart')
                                 .status_code, 403)

    # ── Records ─────────────────────────────────────────────────────────────

    def test_reporting_needs_incidents_report(self):
        for user in (self.staff, self.observer, self.hse):
            with self.subTest(user=user.username):
                response = client_for(user).post('/api/v1/incidents/', incident_payload(), format='json')
                self.assertEqual(response.status_code, 201, response.content)

    def test_staff_see_only_their_own_incidents(self):
        own = client_for(self.staff).post('/api/v1/incidents/', incident_payload(), format='json').json()['id']
        other = client_for(self.observer).post('/api/v1/incidents/', incident_payload(), format='json').json()['id']
        self.assertEqual(result_ids(client_for(self.staff).get('/api/v1/incidents/')), {own})
        self.assertEqual(client_for(self.staff).get(f'/api/v1/incidents/{other}/').status_code, 404)
        self.assertTrue({own, other} <= result_ids(client_for(self.hse).get('/api/v1/incidents/')))

    def test_raising_actions_needs_actions_raise(self):
        self.assertEqual(
            client_for(self.staff).post('/api/v1/corrective-actions/', {'title': 'x'}, format='json').status_code, 403,
        )
        self.assertEqual(
            client_for(self.supervisor).post('/api/v1/corrective-actions/', {'title': 'x'}, format='json').status_code, 201,
        )

    def test_staff_see_only_assigned_actions(self):
        mine = CorrectiveActionService.create_ca(data={'title': 'mine', 'assigned_to': self.staff}, created_by=self.hse)
        theirs = CorrectiveActionService.create_ca(data={'title': 'theirs', 'assigned_to': self.observer}, created_by=self.hse)
        ids = result_ids(client_for(self.staff).get('/api/v1/corrective-actions/'))
        self.assertIn(str(mine.id), ids)
        self.assertNotIn(str(theirs.id), ids)
        self.assertEqual(client_for(self.staff).get(f'/api/v1/corrective-actions/{theirs.id}/').status_code, 404)

    def test_opening_investigations_needs_contribute(self):
        payload = {'title': 'Inv', 'lead_investigator': str(self.hse.id)}
        self.assertEqual(client_for(self.staff).post('/api/v1/investigations/', payload, format='json').status_code, 403)
        self.assertEqual(client_for(self.observer).post('/api/v1/investigations/', payload, format='json').status_code, 403)
        self.assertEqual(client_for(self.supervisor).post('/api/v1/investigations/', payload, format='json').status_code, 201)

    def test_review_transitions_need_ohs_manage(self):
        incident = client_for(self.staff).post('/api/v1/incidents/', incident_payload(), format='json').json()['id']
        client_for(self.staff).post(f'/api/v1/incidents/{incident}/submit/')
        for user in (self.supervisor, self.observer):
            response = client_for(user).post(
                f'/api/v1/incidents/{incident}/transition/', {'new_status': 'under_review'}, format='json',
            )
            self.assertEqual(response.status_code, 403)
        response = client_for(self.hse).post(
            f'/api/v1/incidents/{incident}/transition/', {'new_status': 'under_review'}, format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)

    def test_org_wide_record_stats_need_records_view_all(self):
        for url in ('/api/v1/incidents/stats/', '/api/v1/investigations/stats/', '/api/v1/corrective-actions/stats/'):
            with self.subTest(url):
                self.assertEqual(client_for(self.staff).get(url).status_code, 403)
                self.assertEqual(client_for(self.observer).get(url).status_code, 403)
                self.assertEqual(client_for(self.supervisor).get(url).status_code, 200)

"""
Two-organization isolation tests. Every tenant-owned resource created in
organization A must be invisible to organization B through list, detail and
write endpoints, even when B knows (or guesses) the object's UUID.
"""
import uuid
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.audits.models import Audit
from apps.context.models import ContextIssue, ImportBatch, InterestedParty, RiskOrOpportunity
from apps.corrective_actions.models import CorrectiveAction
from apps.corrective_actions.services import CorrectiveActionService
from apps.documents.services import ChangeRequestService, DocumentService, RecordService
from apps.training.models import AuthorizationTask
from apps.training.services import AuthorizationService, EmployeeService, RequirementService, SessionService, ensure_tasks
from apps.core.testing import (
    client_for, incident_payload, make_department, make_org, make_site, make_user, result_ids,
)
from apps.incidents.models import AnonymousIncidentReport, Incident
from apps.incidents.services import IncidentService
from apps.investigations.services import InvestigationService
from apps.legal.models import LegalSource, Requirement
from apps.objectives.models import Indicator, Objective, ObjectiveYear, ProgrammeStep
from apps.observations.services import IssueService, PotentialIncidentService
from apps.risk_assessments.models import Hazard, HazardAssessment, ValidationAction


class TenantIsolationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        today = date.today()
        cls.org_a = make_org('tenant-a')
        cls.org_b = make_org('tenant-b')
        cls.admin_a = make_user(cls.org_a, 'org_admin', 'alice-a')
        cls.admin_b = make_user(cls.org_b, 'org_admin', 'bob-b')
        cls.site_a = make_site(cls.org_a)
        cls.dept_a = make_department(cls.org_a)

        cls.incident_a = IncidentService.create_incident(
            data={'title': 'A incident', 'incident_type': 'near_miss',
                  'date_of_incident': today, 'description': 'A only'},
            reporter=cls.admin_a,
        )
        cls.investigation_a = InvestigationService.create_investigation(
            data={'title': 'A investigation', 'lead_investigator': cls.admin_a},
            created_by=cls.admin_a,
        )
        cls.ca_a = CorrectiveActionService.create_ca(
            data={'title': 'A action'}, created_by=cls.admin_a,
        )
        cls.hira_a = HazardAssessment.objects.create(
            organization=cls.org_a, code='HO', title='A head office', created_by=cls.admin_a,
        )
        cls.hazard_a = Hazard.objects.create(
            organization=cls.org_a, assessment=cls.hira_a, ref='HO-001', hazard='A only', created_by=cls.admin_a,
        )
        cls.validation_a = ValidationAction.objects.create(organization=cls.org_a, number='01', action='A only')
        cls.audit_a = Audit.objects.create(
            organization=cls.org_a, title='A audit', planned_date=today, created_by=cls.admin_a,
        )
        cls.law_a = LegalSource.objects.create(organization=cls.org_a, code='LAW01', title='A act', created_by=cls.admin_a)
        cls.legal_a = Requirement.objects.create(
            organization=cls.org_a, ref='GPS-LR-001', source=cls.law_a, requirement='A requirement',
            created_by=cls.admin_a,
        )
        cls.objective_year_a = ObjectiveYear.objects.create(organization=cls.org_a, year=2027, created_by=cls.admin_a)
        cls.objective_a = Objective.objects.create(
            organization=cls.org_a, year=cls.objective_year_a, number=1, ref='OBJ-2027-01', title='A objective',
            created_by=cls.admin_a,
        )
        cls.issue_a = ContextIssue.objects.create(
            organization=cls.org_a, ref='INT-01', scope='internal', description='A only', created_by=cls.admin_a,
        )
        cls.party_a = InterestedParty.objects.create(
            organization=cls.org_a, ref='IP-E-01', scope='external', name='A party', created_by=cls.admin_a,
        )
        cls.ro_a = RiskOrOpportunity.objects.create(
            organization=cls.org_a, ref='RO-01', risk='A only', created_by=cls.admin_a,
        )
        cls.context_import_a = ImportBatch.objects.create(
            organization=cls.org_a, register='issues', file='a.xlsx', file_name='a.xlsx', sha256='0' * 64,
            rows=[], preview={}, uploaded_by=cls.admin_a,
        )
        cls.pi_a, _ = PotentialIncidentService.submit(data={
            'client_submission_id': uuid.uuid4(), 'observation_type': 'unsafe_act', 'title': 'A PI',
            'description': 'A only', 'occurred_at': timezone.now(),
        }, reporter=cls.admin_a)
        cls.issue_obs_a = IssueService.create(
            organization_id=cls.org_a.id, created_by=cls.admin_a,
            data={'title': 'A issue', 'observation_type': 'unsafe_act'},
        )
        cls.document_a = DocumentService.create(organization_id=cls.org_a.id, by=cls.admin_a, data={
            'doc_number': 'A-HSP-750', 'title': 'A procedure', 'category': 'system_procedure',
            'owner_role': 'HSE Manager',
        })
        cls.dcr_a = ChangeRequestService.submit(data={'document': cls.document_a, 'description': 'A only'},
                                                by=cls.admin_a)
        cls.record_class_a = RecordService.save_class(organization_id=cls.org_a.id, by=cls.admin_a, data={
            'name': 'A permits', 'owner_role': 'HSE Manager', 'storage_location': 'App',
            'retention_months': 60, 'retention_rule': '5 years', 'disposal_method': 'Shred',
        })
        cls.record_a = RecordService.create(organization_id=cls.org_a.id, by=cls.admin_a, data={
            'record_class': cls.record_class_a, 'title': 'A permit', 'record_date': today,
            'responsible_name': 'Alice',
        }, file=SimpleUploadedFile('a.pdf', b'%PDF-1.4 synthetic', content_type='application/pdf'))
        cls.requirement_a = RequirementService.save(organization_id=cls.org_a.id, by=cls.admin_a, data={
            'name': 'A induction'})
        cls.session_a = SessionService.create(organization_id=cls.org_a.id, by=cls.admin_a, data={
            'title': 'A session', 'requirements': [cls.requirement_a], 'planned_date': today})
        cls.employee_a = EmployeeService.save(organization_id=cls.org_a.id, by=cls.admin_a, data={'name': 'Ama Employee'})
        ensure_tasks(cls.org_a.id)
        cls.authorization_a = AuthorizationService.record(
            organization_id=cls.org_a.id, employee=cls.employee_a, by=cls.admin_a,
            task=AuthorizationTask.objects.get(organization=cls.org_a, code='T01'), data={'scope': 'A forecourts'})
        cls.anon_a = AnonymousIncidentReport.objects.create(
            organization=cls.org_a, title='A anon', description='A only', date_of_incident=today,
        )

    def resources(self):
        """(label, list URL, detail URL) for every tenant-owned resource of org A."""
        return [
            ('incident', '/api/v1/incidents/', f'/api/v1/incidents/{self.incident_a.id}/'),
            ('investigation', '/api/v1/investigations/',
             f'/api/v1/investigations/{self.investigation_a.id}/'),
            ('corrective action', '/api/v1/corrective-actions/',
             f'/api/v1/corrective-actions/{self.ca_a.id}/'),
            ('HIRA hazard', '/api/v1/hira/hazards/', f'/api/v1/hira/hazards/{self.hazard_a.id}/'),
            ('audit', '/api/v1/audits/', f'/api/v1/audits/{self.audit_a.id}/'),
            ('legal requirement', '/api/v1/legal/requirements/', f'/api/v1/legal/requirements/{self.legal_a.id}/'),
            ('legal source', '/api/v1/legal/sources/', f'/api/v1/legal/sources/{self.law_a.id}/'),
            ('objective year', '/api/v1/objectives/years/', f'/api/v1/objectives/years/{self.objective_year_a.id}/'),
            ('objective', '/api/v1/objectives/', f'/api/v1/objectives/{self.objective_a.id}/'),
            ('context issue', '/api/v1/context/issues/',
             f'/api/v1/context/issues/{self.issue_a.id}/'),
            ('interested party', '/api/v1/context/parties/',
             f'/api/v1/context/parties/{self.party_a.id}/'),
            ('risk/opportunity', '/api/v1/context/risks/',
             f'/api/v1/context/risks/{self.ro_a.id}/'),
            ('context register import', '/api/v1/context/imports/',
             f'/api/v1/context/imports/{self.context_import_a.id}/'),
            ('anonymous report', '/api/v1/anonymous-reports/',
             f'/api/v1/anonymous-reports/{self.anon_a.id}/'),
            ('team member', '/api/v1/team/', f'/api/v1/team/{self.admin_a.id}/'),
            ('potential incident', '/api/v1/potential-incidents/',
             f'/api/v1/potential-incidents/{self.pi_a.id}/'),
            ('issue', '/api/v1/issues/', f'/api/v1/issues/{self.issue_obs_a.id}/'),
            ('document', '/api/v1/documents/', f'/api/v1/documents/{self.document_a.id}/'),
            ('document change request', '/api/v1/document-change-requests/',
             f'/api/v1/document-change-requests/{self.dcr_a.id}/'),
            ('record class', '/api/v1/record-classes/', f'/api/v1/record-classes/{self.record_class_a.id}/'),
            ('record', '/api/v1/records/', f'/api/v1/records/{self.record_a.id}/'),
            ('training session', '/api/v1/training/sessions/', f'/api/v1/training/sessions/{self.session_a.id}/'),
            ('employee', '/api/v1/training/employees/', f'/api/v1/training/employees/{self.employee_a.id}/'),
            ('task authorization', '/api/v1/training/authorizations/',
             f'/api/v1/training/authorizations/{self.authorization_a.id}/'),
        ]

    def test_owner_organization_can_see_each_resource(self):
        # Guards against the isolation tests passing vacuously.
        client = client_for(self.admin_a)
        for label, list_url, detail_url in self.resources():
            with self.subTest(resource=label):
                listed = client.get(list_url)
                self.assertEqual(listed.status_code, 200, listed.content)
                self.assertIn(detail_url.rstrip('/').rsplit('/', 1)[-1], result_ids(listed))
                self.assertEqual(client.get(detail_url).status_code, 200)

    def test_other_organization_cannot_list_resources(self):
        client = client_for(self.admin_b)
        for label, list_url, detail_url in self.resources():
            with self.subTest(resource=label):
                listed = client.get(list_url)
                self.assertEqual(listed.status_code, 200, listed.content)
                self.assertNotIn(detail_url.rstrip('/').rsplit('/', 1)[-1], result_ids(listed))

    def test_other_organization_gets_404_for_guessed_ids(self):
        client = client_for(self.admin_b)
        for label, _list_url, detail_url in self.resources():
            with self.subTest(resource=label):
                self.assertEqual(client.get(detail_url).status_code, 404)

    def test_other_organization_cannot_modify_or_delete(self):
        client = client_for(self.admin_b)
        patch = client.patch(
            f'/api/v1/incidents/{self.incident_a.id}/', {'title': 'hijacked'}, format='json',
        )
        self.assertEqual(patch.status_code, 404)
        self.assertEqual(client.delete(f'/api/v1/corrective-actions/{self.ca_a.id}/').status_code, 404)
        self.assertEqual(client.delete(f'/api/v1/legal/requirements/{self.legal_a.id}/').status_code, 404)
        transition = client.post(
            f'/api/v1/incidents/{self.incident_a.id}/transition/',
            {'new_status': 'reported'}, format='json',
        )
        self.assertEqual(transition.status_code, 404)

        self.incident_a.refresh_from_db()
        self.assertEqual(self.incident_a.title, 'A incident')
        self.assertFalse(CorrectiveAction.objects.get(id=self.ca_a.id).is_deleted)
        self.assertFalse(Requirement.objects.get(id=self.legal_a.id).is_deleted)
        self.assertEqual(client.delete(f'/api/v1/context/issues/{self.issue_a.id}/').status_code, 404)
        self.assertEqual(client.post(f'/api/v1/context/imports/{self.context_import_a.id}/apply/').status_code, 404)
        self.assertFalse(ContextIssue.objects.get(id=self.issue_a.id).is_deleted)
        draft_a = self.document_a.revisions.get()
        text = {'sections': [{'heading': 'Hijacked', 'blocks': [{'type': 'paragraph', 'text': 'x'}]}]}
        for url in (f'/api/v1/document-revisions/{draft_a.id}/content/',
                    f'/api/v1/document-revisions/{draft_a.id}/preview/'):
            self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(client.put(f'/api/v1/document-revisions/{draft_a.id}/content/', {'content': text},
                                    format='json').status_code, 404)
        draft_a.refresh_from_db()
        self.assertIsNone(draft_a.content)

    def test_hira_validation_actions_stay_in_their_organization(self):
        client = client_for(self.admin_b)
        self.assertEqual(client.get('/api/v1/hira/validation/').json(), [])
        response = client.patch(f'/api/v1/hira/validation/{self.validation_a.id}/', {'status': 'done', 'note': 'x'},
                                format='json')
        self.assertEqual(response.status_code, 404)
        self.validation_a.refresh_from_db()
        self.assertEqual(self.validation_a.status, 'pending')

    def test_dashboard_counts_only_own_organization(self):
        IncidentService.create_incident(
            data={'title': 'B incident', 'incident_type': 'injury',
                  'date_of_incident': date.today(), 'description': 'B only'},
            reporter=self.admin_b,
        )

        def recordable(user):
            rows = client_for(user).get('/api/v1/dashboard/').json()['glance']['rows']
            return next(r['value'] for r in rows if r['key'] == 'incidents_recordable')
        self.assertEqual(recordable(self.admin_b), 1)
        self.assertEqual(recordable(self.admin_a), 0)

    def test_org_user_lookup_excludes_other_organization(self):
        ids = result_ids(client_for(self.admin_b).get('/api/v1/users/'))
        self.assertNotIn(str(self.admin_a.id), ids)
        self.assertIn(str(self.admin_b.id), ids)


class CrossTenantRelatedObjectTests(TestCase):
    """A tenant must not be able to point its own records at another tenant's objects."""

    @classmethod
    def setUpTestData(cls):
        cls.org_a = make_org('rel-a')
        cls.org_b = make_org('rel-b')
        cls.admin_a = make_user(cls.org_a, 'org_admin', 'alice-rel')
        cls.admin_b = make_user(cls.org_b, 'org_admin', 'bob-rel')
        cls.site_a = make_site(cls.org_a)
        cls.dept_a = make_department(cls.org_a)
        cls.investigation_a = InvestigationService.create_investigation(
            data={'title': 'A investigation', 'lead_investigator': cls.admin_a},
            created_by=cls.admin_a,
        )

    def test_incident_create_rejects_foreign_site_and_department(self):
        client = client_for(self.admin_b)
        response = client.post(
            '/api/v1/incidents/',
            incident_payload(site=str(self.site_a.id), department=str(self.dept_a.id)),
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('site', response.json())
        self.assertIn('department', response.json())

    def test_incident_update_rejects_foreign_site_and_department(self):
        client = client_for(self.admin_b)
        incident_id = client.post('/api/v1/incidents/', incident_payload(), format='json').json()['id']
        for field, value in (('site', self.site_a.id), ('department', self.dept_a.id)):
            with self.subTest(field=field):
                response = client.patch(
                    f'/api/v1/incidents/{incident_id}/', {field: str(value)}, format='json',
                )
                self.assertEqual(response.status_code, 400)
        incident = Incident.objects.get(id=incident_id)
        self.assertIsNone(incident.site_id)
        self.assertIsNone(incident.department_id)

    def test_corrective_action_rejects_foreign_investigation_and_assignee(self):
        client = client_for(self.admin_b)
        response = client.post('/api/v1/corrective-actions/', {
            'title': 'B action',
            'source_investigation': str(self.investigation_a.id),
            'assigned_to': str(self.admin_a.id),
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('source_investigation', response.json())
        self.assertIn('assigned_to', response.json())

    def test_team_update_rejects_foreign_department(self):
        member_b = make_user(self.org_b, 'employee', 'carol-rel')
        response = client_for(self.admin_b).patch(
            f'/api/v1/team/{member_b.id}/', {'department': str(self.dept_a.id)}, format='json',
        )
        self.assertEqual(response.status_code, 400)
        member_b.refresh_from_db()
        self.assertIsNone(member_b.department_id)


class ReferenceNumberTests(TestCase):
    """Human-readable references are sequenced per organization."""

    @classmethod
    def setUpTestData(cls):
        cls.org_a = make_org('ref-a')
        cls.org_b = make_org('ref-b')
        cls.user_a = make_user(cls.org_a, 'org_admin', 'alice-ref')
        cls.user_b = make_user(cls.org_b, 'org_admin', 'bob-ref')

    def test_each_organization_starts_its_own_incident_sequence(self):
        year = date.today().year
        first_a = client_for(self.user_a).post('/api/v1/incidents/', incident_payload(), format='json')
        first_b = client_for(self.user_b).post('/api/v1/incidents/', incident_payload(), format='json')
        second_a = client_for(self.user_a).post('/api/v1/incidents/', incident_payload(), format='json')
        self.assertEqual(first_b.status_code, 201, first_b.content)
        self.assertEqual(first_a.json()['reference_number'], f'INC-{year}-0001')
        self.assertEqual(first_b.json()['reference_number'], f'INC-{year}-0001')
        self.assertEqual(second_a.json()['reference_number'], f'INC-{year}-0002')

    def test_investigation_and_hira_sequences_are_per_organization(self):
        from apps.risk_assessments.services import save_assessment, save_hazard
        today = date.today()
        refs = []
        for user in (self.user_a, self.user_b):
            investigation = InvestigationService.create_investigation(
                data={'title': 'Investigation', 'lead_investigator': user}, created_by=user,
            )
            area = save_assessment(organization_id=user.organization_id, by=user, data={'title': 'Stores', 'code': 'ST'})
            hazard = save_hazard(organization_id=user.organization_id, by=user, data={'assessment': area, 'hazard': 'h'})
            refs.append((investigation.reference_number, hazard.ref))
        self.assertEqual(refs[0], refs[1])
        self.assertEqual(refs[0], (f'INV-{today.year}-0001', 'ST-001'))

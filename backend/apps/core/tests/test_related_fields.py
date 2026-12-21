"""
Cross-tenant related-field rejection on every register write serializer.
Another organization's user, department, party or issue ID must be rejected
exactly like an unknown ID, on create and on update.
"""
import uuid
from datetime import date

from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase
from rest_framework import serializers

from apps.accounts.models import JobRoleAssignment
from apps.audits.models import Audit
from apps.context.models import ContextIssue, InterestedParty, RiskOrOpportunity
from apps.core.serializers import TenantScopedSerializerMixin
from apps.core.testing import client_for, make_department, make_member, make_org, make_user
from apps.legal.models import LegalSource, Requirement
from apps.objectives.models import Objective, ObjectiveYear
from apps.risk_assessments.models import Hazard, HazardAssessment

TODAY = date.today()


class RelatedFieldTenantTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('rel-a')
        cls.other = make_org('rel-b')
        cls.hse = make_member(cls.org, 'hse_manager', 'hse-rel')
        cls.foreign_user = make_user(cls.other, 'employee', 'foreign-rel')
        cls.foreign_dept = make_department(cls.other)
        other_hse = make_member(cls.other, 'hse_manager', 'hse-rel-b')
        cls.foreign_party = InterestedParty.objects.create(organization=cls.other, ref='IP-E-01', scope='external',
                                                           name='p', created_by=other_hse)
        cls.foreign_issue = ContextIssue.objects.create(organization=cls.other, ref='INT-01', scope='internal',
                                                        description='d', created_by=other_hse)
        cls.hira = HazardAssessment.objects.create(organization=cls.org, code='HO', title='h', created_by=cls.hse)
        cls.foreign_area = HazardAssessment.objects.create(organization=cls.other, code='HO', title='h', created_by=other_hse)
        cls.law = LegalSource.objects.create(organization=cls.org, code='LAW01', title='Act', created_by=cls.hse)
        cls.foreign_law = LegalSource.objects.create(organization=cls.other, code='LAW01', title='Act', created_by=other_hse)

        cls.year = ObjectiveYear.objects.create(organization=cls.org, year=2026, created_by=cls.hse)
        cls.foreign_year = ObjectiveYear.objects.create(organization=cls.other, year=2027, created_by=other_hse)
        cls.foreign_objective = Objective.objects.create(organization=cls.other, year=cls.foreign_year, number=1,
                                                         ref='OBJ-2027-01', title='o', created_by=other_hse)
        cls.foreign_risk = RiskOrOpportunity.objects.create(organization=cls.other, ref='RO-01', risk='r', created_by=other_hse)

    def cases(self):
        """(label, create URL, base payload, existing-object URL, {field: foreign id})."""
        u, d = str(self.foreign_user.id), str(self.foreign_dept.id)
        org, hse = self.org, self.hse
        return [
            ('context issue', '/api/v1/context/issues/', {'scope': 'internal', 'description': 'd'},
             lambda: f"/api/v1/context/issues/{ContextIssue.objects.create(organization=org, ref=f'INT-{uuid.uuid4().int % 10000}', scope='internal', description='d', created_by=hse).id}/",
             {'owner': u, 'lead_department': d, 'supporting_departments': [d]}),
            ('interested party', '/api/v1/context/parties/', {'scope': 'external', 'name': 'p'},
             lambda: f"/api/v1/context/parties/{InterestedParty.objects.create(organization=org, ref=f'IP-E-{uuid.uuid4().int % 10000}', scope='external', name='p', created_by=hse).id}/",
             {'owner': u}),
            ('risk/opportunity', '/api/v1/context/risks/', {'risk': 'r'},
             lambda: f"/api/v1/context/risks/{RiskOrOpportunity.objects.create(organization=org, ref=f'RO-{uuid.uuid4().int % 10000}', risk='x', created_by=hse).id}/",
             {'owner': u, 'source_issue': str(self.foreign_issue.id), 'source_party': str(self.foreign_party.id)}),
            ('legal requirement', '/api/v1/legal/requirements/', {'source': str(self.law.id), 'requirement': 'l'},
             lambda: f"/api/v1/legal/requirements/{Requirement.objects.create(organization=org, ref=f'GPS-LR-{uuid.uuid4().int % 10000}', source=self.law, requirement='x', created_by=hse).id}/",
             {'source': str(self.foreign_law.id), 'owner': u}),
            ('HIRA hazard', '/api/v1/hira/hazards/', {'assessment': str(self.hira.id), 'hazard': 'h'},
             lambda: f"/api/v1/hira/hazards/{Hazard.objects.create(organization=org, assessment=self.hira, ref=f'HO-{uuid.uuid4().int % 10000}', hazard='h', created_by=hse).id}/",
             {'assessment': str(self.foreign_area.id), 'owner': u}),
            ('objective', '/api/v1/objectives/', {'year': str(self.year.id), 'title': 'o'},
             lambda: f"/api/v1/objectives/{Objective.objects.create(organization=org, year=self.year, number=(n := uuid.uuid4().int % 30000), ref=f'OBJ-{n}', title='x', created_by=hse).id}/",
             {'year': str(self.foreign_year.id), 'owner': u, 'successor': str(self.foreign_objective.id),
              'risk_or_opportunity': str(self.foreign_risk.id)}),
            ('audit', '/api/v1/audits/', {'title': 'a', 'planned_date': TODAY.isoformat()},
             lambda: f"/api/v1/audits/{Audit.objects.create(organization=org, title='x', planned_date=TODAY, created_by=hse).id}/",
             {'department': d, 'lead_auditor': u}),
        ]

    def test_foreign_ids_rejected_on_create_and_update(self):
        client = client_for(self.hse)
        for label, create_url, payload, existing, foreign in self.cases():
            detail = existing()
            for field, foreign_id in foreign.items():
                with self.subTest(label, field=field, op='create'):
                    response = client.post(create_url, {**payload, field: foreign_id}, format='json')
                    self.assertEqual(response.status_code, 400, response.content)
                    self.assertIn(field, response.json())
                with self.subTest(label, field=field, op='update'):
                    response = client.patch(detail, {field: foreign_id}, format='json')
                    self.assertEqual(response.status_code, 400, response.content)
                    self.assertIn(field, response.json())

    def test_own_ids_accepted(self):
        response = client_for(self.hse).post('/api/v1/legal/requirements/', {
            'source': str(self.law.id), 'requirement': 'l', 'owner': str(self.hse.id),
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)

    def test_mixin_fails_closed_on_unscoped_models(self):
        class Unscoped(TenantScopedSerializerMixin, serializers.ModelSerializer):
            class Meta:
                model = JobRoleAssignment
                fields = ['job_role']  # JobRole has organization; JobRoleAssignment does not

        class AssignmentOnly(TenantScopedSerializerMixin, serializers.Serializer):
            assignment = serializers.PrimaryKeyRelatedField(queryset=JobRoleAssignment.objects.all())

        self.assertIn('job_role', Unscoped(context={}).fields)
        with self.assertRaises(ImproperlyConfigured):
            AssignmentOnly(context={}).fields

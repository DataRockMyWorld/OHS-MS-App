"""
Competence, training and awareness (milestones 6 and 17), following GPS-HSP-720 Rev 01
and GPS-HRF-720-004. Synthetic data only.

Rules covered: requirements come from the employee's job role with the role matrix level
(M, C, A); conditional requirements apply only when assigned; N/A needs a reason;
Closed = verified, Gap, not assessed; verified without an evidence date is flagged;
refreshers expire verified competence; attendance never verifies competence;
assessments need assessor, method and date and no self-assessment; gaps need an
action; supervised work needs limits and stays a Gap; the 720-009 decision rule;
decided authorizations are superseded, never edited; sessions keep planned, held and
effective apart; staff see only their own record.
"""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.models import JobRole
from apps.core.testing import client_for, make_member, make_org
from apps.monthly_reports.services import compute
from apps.observations.services import month_start
from apps.training.models import (
    AuthorizationTask, CompetenceRecord, TaskAuthorization, TrainingSession, WorkerApplicability,
)
from apps.training.services import (
    AuthorizationService, EmployeeService, RecordService, RequirementService, SessionService, TrainingServiceError,
    add_months, attention, authorization_status, ensure_tasks, gaps, matrix, summary, worker_profile,
)

TODAY = timezone.localdate()
API = '/api/v1/training'


class TrainingTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('training-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-trn')
        cls.officer = make_member(cls.org, 'staff', 'abi-admin', extra=[Capability.TRAINING_MAINTAIN])
        cls.staff_user = make_member(cls.org, 'staff', 'tom-trn')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-trn')
        cls.technician = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        cls.stores = JobRole.objects.create(organization=cls.org, name='Stores Officer', code='stores')

        def employee(name, role, user=None):
            e = EmployeeService.save(organization_id=cls.org.id, by=cls.hse, data={'name': name, 'job_role': role})
            if user:
                e.user = user
                e.save()
            return e
        cls.tom = employee('Tom Synthetic', cls.technician, cls.staff_user)
        cls.tia = employee('Tia Synthetic', cls.technician)
        cls.sam = employee('Sam Synthetic', cls.stores)

        def req(name, levels, **flags):
            return RequirementService.save(organization_id=cls.org.id, by=cls.hse,
                                           data={'name': name, 'levels': levels, **flags})
        cls.induction = req('HSE Induction', {cls.technician: 'M', cls.stores: 'M'}, critical=False)
        cls.loto = req('Lockout/Tagout and Energy Isolation', {cls.technician: 'M'}, critical=True, validity_months=12)
        cls.confined = req('Confined Space Safety', {cls.technician: 'C', cls.stores: 'C'}, critical=True)
        cls.manual = req('Manual Handling', {cls.stores: 'A'}, validity_months=12)

    def complete(self, e, requirement, day=None, **kw):
        return RecordService.record_completion(organization_id=self.org.id, employee=e, requirement=requirement,
                                               completed_on=day or TODAY, evidence_reference='Register p.4', by=self.hse, **kw)

    def assess(self, e, requirement, **data):
        payload = {'state': 'verified', 'assessed_on': TODAY, 'assessor_name': 'Synthetic Senior Tech', 'method': 'practical'}
        payload.update(data)
        return RecordService.record_assessment(organization_id=self.org.id, employee=e, requirement=requirement,
                                               data=payload, by=self.hse)

    def cell(self, e, requirement):
        return next(r['cell'] for r in worker_profile(e) if r['requirement'].id == requirement.id)


class MatrixRuleTests(TrainingTestCase):

    def test_codes_and_levels(self):
        self.assertEqual([self.induction.code, self.loto.code, self.confined.code], ['TR-01', 'TR-02', 'TR-03'])
        self.assertEqual(self.cell(self.tom, self.induction).status, 'not_assessed')
        self.assertEqual(self.cell(self.tom, self.confined).status, 'conditional')
        self.assertEqual(self.cell(self.sam, self.manual).level, 'A')
        self.assertNotIn(self.loto.id, {r['requirement'].id for r in worker_profile(self.sam)})

    def test_attendance_does_not_verify_competence(self):
        self.complete(self.tom, self.loto)
        cell = self.cell(self.tom, self.loto)
        self.assertEqual((cell.status, cell.compliant), ('not_assessed', False))
        self.assess(self.tom, self.loto)
        cell = self.cell(self.tom, self.loto)
        self.assertEqual((cell.status, cell.valid_until, cell.evidence_needed), ('closed', add_months(TODAY, 12), False))

    def test_verified_without_date_needs_evidence_and_never_expires(self):
        CompetenceRecord.objects.create(organization=self.org, employee=self.tom, requirement=self.loto,
                                        competence_state='verified', source='GPS-HRF-720-004 Live Assessment')
        cell = self.cell(self.tom, self.loto)
        self.assertEqual((cell.status, cell.evidence_needed, cell.valid_until), ('closed', True, None))
        self.assertEqual(summary(self.org.id)['evidence_needed'], 1)

    def test_refresher_expiry_is_unmet(self):
        self.complete(self.tom, self.loto, day=TODAY - timedelta(days=500))
        self.assess(self.tom, self.loto, assessed_on=TODAY - timedelta(days=500))
        self.assertEqual(self.cell(self.tom, self.loto).status, 'expired')
        self.assertIn((self.tom.id, self.loto.id), {(e.id, r.id) for e, r, _ in gaps(self.org.id)})

    def test_conditional_needs_assignment_and_na_needs_reason(self):
        set_ = lambda e, applies, reason='': RecordService.set_applicability(  # noqa: E731
            organization_id=self.org.id, employee=e, requirement=self.confined, applies=applies, reason=reason, by=self.hse)
        with self.assertRaisesMessage(TrainingServiceError, 'reason'):
            set_(self.tom, WorkerApplicability.APPLIES)
        set_(self.tom, WorkerApplicability.APPLIES, 'Assigned to tank entry crew')
        self.assertEqual(self.cell(self.tom, self.confined).status, 'not_assessed')
        set_(self.tia, WorkerApplicability.NOT_APPLICABLE, 'Not assigned to confined-space work')
        self.assertEqual(self.cell(self.tia, self.confined).status, 'not_applicable')
        set_(self.tom, None)
        self.assertEqual(self.cell(self.tom, self.confined).status, 'conditional')

    def test_assessment_rules(self):
        with self.assertRaisesMessage(TrainingServiceError, 'assessor, the method and the date'):
            self.assess(self.tom, self.loto, assessor_name='')
        with self.assertRaisesMessage(TrainingServiceError, 'own competence'):
            self.assess(self.tom, self.loto, assessor_name='TOM synthetic')
        with self.assertRaisesMessage(TrainingServiceError, 'development action'):
            self.assess(self.tom, self.loto, state='gap')
        with self.assertRaisesMessage(TrainingServiceError, 'limits of supervised work'):
            self.assess(self.tom, self.loto, state='supervised')
        self.assess(self.tom, self.loto, state='supervised', restrictions='Only with a senior technician present')
        cell = self.cell(self.tom, self.loto)
        self.assertEqual((cell.status, cell.restrictions), ('gap', 'Only with a senior technician present'))

    def test_matrix_and_summary(self):
        self.assess(self.tom, self.induction)
        self.assess(self.tia, self.induction, state='gap', gap_action='Repeat induction', action_due=TODAY + timedelta(days=14))
        data = matrix(self.org.id)
        self.assertEqual([e.employee_id for e in data['employees']], ['E001', 'E002', 'E003'])
        self.assertEqual(data['cells'][(self.tom.id, self.induction.id)].status, 'closed')
        counts = summary(self.org.id)
        self.assertEqual((counts['closed'], counts['gaps'], counts['conditional']), (1, 1, 3))
        self.assertEqual(counts['not_assessed'], 4)  # Tom LOTO, Tia LOTO, Sam induction, Sam manual handling

    def test_employee_ids_are_permanent(self):
        self.assertEqual(self.sam.employee_id, 'E003')
        with self.assertRaisesMessage(TrainingServiceError, 'permanent'):
            EmployeeService.save(organization_id=self.org.id, by=self.hse, employee=self.sam,
                                 data={'employee_id': 'E099', 'name': 'Sam'})
        with self.assertRaisesMessage(TrainingServiceError, 'never reused'):
            EmployeeService.save(organization_id=self.org.id, by=self.hse, data={'employee_id': 'E001', 'name': 'X'})


class AuthorizationTests(TrainingTestCase):

    def setUp(self):
        ensure_tasks(self.org.id)
        self.task = AuthorizationTask.objects.get(organization=self.org, code='T06')

    def full(self, **over):
        data = {'scope': 'Gilbarco dispensers, forecourt isolation', 'assessment_ref': 'HRF-720-007/01',
                'assessment_date': TODAY - timedelta(days=5), 'assessor': 'Synthetic Ops Manager', 'rating': '2',
                'critical_result': 'Passed', 'hse_verification': 'Passed', 'hse_reviewer': 'Synthetic HSE',
                'hse_date': TODAY - timedelta(days=3), 'decision': 'Authorized', 'approver': 'Synthetic Ops Manager',
                'authorization_date': TODAY - timedelta(days=2), 'authorization_ref': 'AUTH-01',
                'reassessment_due': TODAY + timedelta(days=180), 'annual_review_due': TODAY + timedelta(days=365),
                'evidence_ref': 'File 7'}
        data.update(over)
        return data

    def record(self, **over):
        return AuthorizationService.record(organization_id=self.org.id, employee=self.tom, task=self.task,
                                           data=self.full(**over), by=self.officer)

    def test_decision_rule(self):
        with self.assertRaisesMessage(TrainingServiceError, 'a rating of 2 or 3'):
            self.record(rating='1')
        with self.assertRaisesMessage(TrainingServiceError, 'HSE verification passed'):
            self.record(hse_verification='Pending')
        with self.assertRaisesMessage(TrainingServiceError, 'own competence'):
            self.record(assessor='Tom Synthetic')
        with self.assertRaisesMessage(TrainingServiceError, 'supervision and restrictions'):
            self.record(rating='1', decision='Supervised only')
        a = self.record()
        self.assertEqual(authorization_status(a), 'Authorized')
        self.assertEqual(authorization_status(a, TODAY + timedelta(days=200)), 'Review overdue')

    def test_pending_rows_fill_in_then_decided_rows_are_superseded(self):
        a = AuthorizationService.record(organization_id=self.org.id, employee=self.tom, task=self.task, by=self.officer,
                                        data={'scope': 'Gilbarco dispensers, forecourt isolation'})
        self.assertEqual(authorization_status(a), 'Pending')
        a = AuthorizationService.update(authorization=a, data=self.full(), by=self.officer)
        self.assertEqual(authorization_status(a), 'Authorized')
        with self.assertRaisesMessage(TrainingServiceError, 'record a new decision'):
            AuthorizationService.update(authorization=a, data={'restrictions': 'x'}, by=self.officer)
        b = self.record(decision='Restricted', restrictions='No live work pending reassessment')
        a.refresh_from_db()
        self.assertEqual((a.is_superseded, a.superseded_by_id), (True, b.id))
        self.assertEqual(authorization_status(a), 'Superseded')
        self.assertEqual(authorization_status(b), 'Restricted')
        self.assertEqual(TaskAuthorization.objects.filter(employee=self.tom).count(), 2)
        self.assertEqual(a.events.first().kind, 'superseded')

    def test_hold_when_supervised_lacks_review_dates(self):
        a = self.record(rating='1', decision='Supervised only', restrictions='With E002 present',
                        reassessment_due=None)
        self.assertEqual(authorization_status(a), 'Hold / verify')
        self.assertEqual(attention(self.org.id)['authorizations_hold'], 1)


class SessionTests(TrainingTestCase):

    def session(self, **data):
        payload = {'title': 'LOTO refresher', 'requirements': [self.loto], 'planned_date': TODAY,
                   'invitees': [self.tom, self.tia]}
        payload.update(data)
        return SessionService.create(organization_id=self.org.id, data=payload, by=self.officer)

    def test_held_session_records_training_for_attendees_only(self):
        session = self.session()
        self.assertEqual((session.reference_number, session.plan_ref, session.programme_year),
                         (f'TRN-{TODAY.year}-0001', 'TR-02', TODAY.year))
        with self.assertRaisesMessage(TrainingServiceError, 'everyone invited'):
            SessionService.mark_held(session=session, actual_date=TODAY, attendance={str(self.tom.id): 'attended'},
                                     follow_up_date=TODAY + timedelta(days=30), by=self.officer)
        with self.assertRaisesMessage(TrainingServiceError, 'follow-up'):
            SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=None, by=self.officer,
                                     attendance={str(self.tom.id): 'attended', str(self.tia.id): 'absent'})
        SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=TODAY + timedelta(days=30), by=self.officer,
                                 attendance={str(self.tom.id): 'attended', str(self.tia.id): 'absent'})
        self.assertEqual(self.cell(self.tom, self.loto).completed_on, TODAY)
        self.assertEqual(self.cell(self.tom, self.loto).status, 'not_assessed')
        self.assertIsNone(self.cell(self.tia, self.loto).completed_on)

    def test_not_scheduled_and_statuses(self):
        session = self.session(planned_date=None)
        self.assertEqual(session.status, 'not_scheduled')
        session = SessionService.update(session=session, data={'planned_date': TODAY + timedelta(days=9)}, by=self.officer)
        self.assertEqual(session.status, 'planned')
        session = SessionService.update(session=session, data={'status': 'deferred'}, by=self.officer)
        with self.assertRaisesMessage(TrainingServiceError, 'Mark completed'):
            SessionService.update(session=session, data={'status': 'held'}, by=self.officer)

    def test_effectiveness_is_separate_and_after_holding(self):
        session = self.session()
        with self.assertRaisesMessage(TrainingServiceError, 'after the session is held'):
            SessionService.record_effectiveness(session=session, result='effective', note='x', evaluated_on=TODAY, by=self.officer)
        SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=TODAY, by=self.officer,
                                 attendance={str(self.tom.id): 'attended', str(self.tia.id): 'attended'})
        self.assertEqual(attention(self.org.id)['evaluations_due'], 1)
        SessionService.record_effectiveness(session=session, result='not_effective', evaluated_on=TODAY, by=self.officer,
                                            note='Isolation points missed on site visit')
        self.assertEqual(attention(self.org.id)['evaluations_due'], 0)

    def test_gap_candidates(self):
        self.assess(self.tom, self.loto)
        self.assertEqual({e.id for e in SessionService.gap_candidates(self.org.id, self.loto)}, {self.tia.id})

    def test_monthly_report_counts_named_and_head_count_attendance(self):
        session = self.session()
        SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=TODAY, by=self.officer,
                                 attendance={str(self.tom.id): 'attended', str(self.tia.id): 'absent'})
        TrainingSession.objects.create(organization=self.org, reference_number='TRN-X-1', title='Delivery record',
                                       status='held', actual_date=TODAY, planned_date=TODAY, date_is_month=True,
                                       expected_attendance=8, actual_attendance=6, created_by=self.hse)
        figures = {f['key']: f['value'] for f in compute(self.org.id, month_start(TODAY))['figures']}
        self.assertEqual(figures['training_sessions_held'], 2)
        self.assertEqual(figures['training_attendance_pct'], 70)  # (1 + 6) / (2 + 8)
        self.assertEqual(figures['training_gaps'], len(gaps(self.org.id)))


class AccessTests(TrainingTestCase):

    def test_staff_see_only_their_own_record(self):
        client = client_for(self.staff_user)
        own = client.get(f'{API}/me/')
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.json()['employee']['employee_id'], 'E001')
        self.assertEqual(client.get(f'{API}/employees/{self.tom.id}/profile/').status_code, 200)
        self.assertEqual(client.get(f'{API}/employees/{self.tia.id}/profile/').status_code, 404)
        self.assertEqual(client.get(f'{API}/matrix/').status_code, 403)
        self.assertEqual(client.get(f'{API}/sessions/').status_code, 403)
        self.assertEqual(client.post(f'{API}/employees/{self.tom.id}/requirements/{self.loto.id}/completion/',
                                     {'completed_on': str(TODAY), 'evidence_reference': 'x'}, format='json').status_code, 403)

    def test_member_without_employee_record(self):
        body = client_for(self.observer).get(f'{API}/me/').json()
        self.assertIsNone(body['employee'])

    def test_record_keeper_records_but_does_not_define_competencies(self):
        client = client_for(self.officer)
        self.assertEqual(client.get(f'{API}/matrix/').status_code, 200)
        response = client.post(f'{API}/employees/{self.tom.id}/requirements/{self.loto.id}/completion/', {
            'completed_on': str(TODAY), 'evidence_reference': 'Cert 77',
            'file': SimpleUploadedFile('cert.pdf', b'%PDF-1.4 synthetic', content_type='application/pdf'),
        }, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        event = response.json()['record']['events'][0]
        self.assertTrue(event['has_file'])
        self.assertEqual(client_for(self.staff_user).get(f"{API}/evidence/{event['id']}/").status_code, 200)  # their own
        self.assertEqual(client_for(self.observer).get(f"{API}/evidence/{event['id']}/").status_code, 404)
        self.assertEqual(client.post(f'{API}/requirements/', {'name': 'x'}, format='json').status_code, 403)

    def test_matrix_api_shape(self):
        body = client_for(self.hse).get(f'{API}/matrix/').json()
        self.assertEqual(len(body['employees']), 3)
        self.assertEqual(body['cells'][str(self.tom.id)][str(self.confined.id)], {'s': 'conditional', 'l': 'C', 'e': False, 'n': False})
        overview = client_for(self.hse).get(f'{API}/overview/').json()
        self.assertEqual(overview['counts']['employees'], 3)
        self.assertEqual(overview['control']['document_number'], 'GPS-HRF-720-004')

    def test_other_organizations(self):
        outsider = make_member(make_org('training-other'), 'hse_manager', 'olga-trn')
        client = client_for(outsider)
        self.assertEqual(client.get(f'{API}/employees/{self.tom.id}/profile/').status_code, 404)
        self.assertEqual(client.get(f'{API}/employees/{self.tom.id}/').status_code, 404)
        self.assertNotIn(str(self.tom.id), str(client.get(f'{API}/matrix/').json()))
        self.assertEqual(client.post(f'{API}/employees/{self.tom.id}/requirements/{self.loto.id}/completion/',
                                     {'completed_on': str(TODAY), 'evidence_reference': 'x'}, format='json').status_code, 404)


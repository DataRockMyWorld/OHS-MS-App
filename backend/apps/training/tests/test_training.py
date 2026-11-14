"""
Competence, training and awareness (milestone 6), following GPS-HSP-720.
Synthetic data only.

Rules covered: requirements come from roles, with per-worker additions and
reasoned not-applicable; attendance never verifies competence; assessments
need assessor, method and date (practical skills need practical evidence,
no self-assessment); gaps need an action; supervised work needs limits;
authorization needs verified competence and is withdrawn when competence is
lost; sessions keep planned, held and effective apart; staff see only their
own record.
"""
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.models import JobRole
from apps.accounts.services import AccessService
from apps.core.testing import client_for, make_member, make_org
from apps.monthly_reports.services import compute
from apps.observations.services import month_start
from apps.training.models import CompetenceRequirement, CompetenceRecord, WorkerApplicability
from apps.training.services import (
    RecordService, RequirementService, SessionService, TrainingServiceError, add_months, attention, gaps, matrix,
    worker_profile,
)

TODAY = timezone.localdate()
API = '/api/v1/training'


class TrainingTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('training-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-trn')
        cls.officer = make_member(cls.org, 'staff', 'abi-admin', extra=[Capability.TRAINING_MAINTAIN])
        cls.tech = make_member(cls.org, 'staff', 'tom-trn')
        cls.tech2 = make_member(cls.org, 'staff', 'tia-trn')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-trn')
        cls.technician = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        for user in (cls.tech, cls.tech2):
            AccessService.assign_job_role(user=user, job_role=cls.technician, effective_from=date(2020, 1, 1), assigned_by=None)

        def req(name, kind, **flags):
            return RequirementService.save(organization_id=cls.org.id, by=cls.hse, data={
                'name': name, 'kind': kind, 'job_roles': [cls.technician], **flags,
            })
        cls.induction = req('Company and OHS induction', 'induction', requires_assessment=True, critical=True)
        cls.loto = req('Isolation and lockout/tagout', 'practical', requires_assessment=True,
                       requires_authorization=True, critical=True, validity_months=24)
        cls.fuel = req('Fuel and ignition hazards', 'course', validity_months=24)

    def complete(self, user, requirement, day=None, **kw):
        return RecordService.record_completion(organization_id=self.org.id, user=user, requirement=requirement,
                                               completed_on=day or TODAY, evidence_reference='Register p.4', by=self.hse, **kw)

    def assess(self, user, requirement, **data):
        payload = {'state': 'verified', 'assessed_on': TODAY, 'assessor_name': 'Synthetic Senior Tech', 'method': 'practical'}
        payload.update(data)
        return RecordService.record_assessment(organization_id=self.org.id, user=user, requirement=requirement,
                                               data=payload, by=self.hse)

    def cell(self, user, requirement):
        return next(r['cell'] for r in worker_profile(user) if r['requirement'].id == requirement.id)


class CompetenceTests(TrainingTestCase):

    def test_attendance_does_not_verify_competence(self):
        self.complete(self.tech, self.fuel)
        self.complete(self.tech, self.induction)
        fuel, induction = self.cell(self.tech, self.fuel), self.cell(self.tech, self.induction)
        self.assertTrue(fuel.compliant)
        self.assertEqual(fuel.valid_until, add_months(TODAY, 24))
        self.assertEqual((induction.status, induction.competence, induction.compliant), ('current', 'not_assessed', False))
        self.assess(self.tech, self.induction, method='written')
        self.assertTrue(self.cell(self.tech, self.induction).compliant)

    def test_assessment_rules(self):
        with self.assertRaisesMessage(TrainingServiceError, 'assessor, the method and the date'):
            self.assess(self.tech, self.loto, assessor_name='')
        with self.assertRaisesMessage(TrainingServiceError, 'own competence'):
            self.assess(self.tech, self.loto, assessor_name=self.tech.full_name.upper())
        with self.assertRaisesMessage(TrainingServiceError, 'practical demonstration'):
            self.assess(self.tech, self.loto, method='written')
        with self.assertRaisesMessage(TrainingServiceError, 'development action'):
            self.assess(self.tech, self.loto, state='gap')
        with self.assertRaisesMessage(TrainingServiceError, 'limits of supervised work'):
            self.assess(self.tech, self.loto, state='supervised')
        with self.assertRaisesMessage(TrainingServiceError, 'no competence assessment'):
            self.assess(self.tech, self.fuel)
        self.assess(self.tech, self.loto, state='supervised', restrictions='Only with J. Synthetic present; no live isolation')
        self.assertEqual(self.cell(self.tech, self.loto).restrictions, 'Only with J. Synthetic present; no live isolation')

    def test_authorization_needs_verified_competence_and_is_withdrawn_with_it(self):
        authorize = lambda: RecordService.authorize(  # noqa: E731
            organization_id=self.org.id, user=self.tech, requirement=self.loto, authorized_by_name='Ops Manager (synthetic)',
            authorized_on=TODAY, scope='Pump isolation at forecourts; not HV switching', by=self.hse)
        with self.assertRaisesMessage(TrainingServiceError, 'only after competence is verified'):
            authorize()
        self.assess(self.tech, self.loto)
        self.assertFalse(self.cell(self.tech, self.loto).compliant)  # verified but not yet authorized
        authorize()
        cell = self.cell(self.tech, self.loto)
        self.assertEqual((cell.authorization, cell.compliant), ('authorized', True))
        self.assess(self.tech, self.loto, state='gap', gap_action='Repeat supervised isolations', action_due=TODAY + timedelta(days=30))
        record = CompetenceRecord.objects.get(user=self.tech, requirement=self.loto)
        self.assertIsNone(record.authorized_on)
        self.assertEqual(record.events.first().kind, 'revoked')

    def test_expiry_and_explicit_licence_dates(self):
        self.complete(self.tech, self.fuel, day=TODAY - timedelta(days=800))
        self.assertEqual(self.cell(self.tech, self.fuel).status, 'expired')
        licence = RequirementService.save(organization_id=self.org.id, by=self.hse, data={
            'name': 'Verified driving entitlement', 'kind': 'licence', 'job_roles': [self.technician]})
        self.complete(self.tech, licence, valid_until=TODAY + timedelta(days=20))
        self.assertTrue(self.cell(self.tech, licence).expiring)
        with self.assertRaisesMessage(TrainingServiceError, 'evidence'):
            RecordService.record_completion(organization_id=self.org.id, user=self.tech, requirement=licence,
                                            completed_on=TODAY, evidence_reference='', by=self.hse)

    def test_applicability(self):
        set_ = lambda user, applies, reason='': RecordService.set_applicability(  # noqa: E731
            organization_id=self.org.id, user=user, requirement=self.fuel, applies=applies, reason=reason, by=self.hse)
        with self.assertRaisesMessage(TrainingServiceError, 'reason'):
            set_(self.tech, WorkerApplicability.NOT_APPLICABLE)
        set_(self.tech, WorkerApplicability.NOT_APPLICABLE, 'Office-based, no fuel handling')
        self.assertEqual(self.cell(self.tech, self.fuel).status, 'not_applicable')
        self.assertNotIn((self.tech.id, self.fuel.id), {(w.id, r.id) for w, r, _ in gaps(self.org.id)})
        set_(self.observer, WorkerApplicability.APPLIES, 'Customer site requirement')
        self.assertIn(self.fuel.id, {r['requirement'].id for r in worker_profile(self.observer)})
        set_(self.tech, None)
        self.assertEqual(self.cell(self.tech, self.fuel).status, 'not_done')

    def test_practical_requirements_must_be_assessed(self):
        with self.assertRaisesMessage(TrainingServiceError, 'must be assessed'):
            RequirementService.save(organization_id=self.org.id, by=self.hse,
                                    data={'name': 'Tank top', 'kind': 'practical', 'requires_assessment': False})


class SessionTests(TrainingTestCase):

    def session(self, **data):
        payload = {'title': 'LOTO refresher', 'requirements': [self.loto, self.fuel], 'planned_date': TODAY,
                   'invitees': [self.tech, self.tech2]}
        payload.update(data)
        return SessionService.create(organization_id=self.org.id, data=payload, by=self.officer)

    def test_held_session_records_training_for_attendees_only(self):
        session = self.session()
        self.assertEqual(session.reference_number, f'TRN-{TODAY.year}-0001')
        with self.assertRaisesMessage(TrainingServiceError, 'everyone invited'):
            SessionService.mark_held(session=session, actual_date=TODAY, attendance={str(self.tech.id): 'attended'},
                                     follow_up_date=TODAY + timedelta(days=30), by=self.officer)
        with self.assertRaisesMessage(TrainingServiceError, 'follow-up'):
            SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=None, by=self.officer,
                                     attendance={str(self.tech.id): 'attended', str(self.tech2.id): 'absent'})
        SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=TODAY + timedelta(days=30), by=self.officer,
                                 attendance={str(self.tech.id): 'attended', str(self.tech2.id): 'absent'})
        loto = self.cell(self.tech, self.loto)
        self.assertEqual((loto.status, loto.competence, loto.compliant), ('current', 'not_assessed', False))
        self.assertTrue(self.cell(self.tech, self.fuel).compliant)
        self.assertEqual(self.cell(self.tech2, self.fuel).status, 'not_done')
        self.assertEqual(attention(self.org.id)['assessments_pending'], 1)

    def test_effectiveness_is_separate_and_after_holding(self):
        session = self.session()
        with self.assertRaisesMessage(TrainingServiceError, 'after the session is held'):
            SessionService.record_effectiveness(session=session, result='effective', note='x', evaluated_on=TODAY, by=self.officer)
        SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=TODAY, by=self.officer,
                                 attendance={str(self.tech.id): 'attended', str(self.tech2.id): 'attended'})
        self.assertEqual(attention(self.org.id)['evaluations_due'], 1)
        with self.assertRaisesMessage(TrainingServiceError, 'what was observed'):
            SessionService.record_effectiveness(session=session, result='effective', note=' ', evaluated_on=TODAY, by=self.officer)
        SessionService.record_effectiveness(session=session, result='not_effective', evaluated_on=TODAY, by=self.officer,
                                            note='Isolation points missed on site visit')
        self.assertEqual(attention(self.org.id)['evaluations_due'], 0)

    def test_gap_candidates_and_matrix(self):
        self.assess(self.tech, self.induction)
        self.assertEqual({w.id for w in SessionService.gap_candidates(self.org.id, self.induction)}, {self.tech2.id})
        data = matrix(self.org.id, self.technician)
        self.assertEqual([w.id for w in data['workers']], [self.tech2.id, self.tech.id] if self.tech2.full_name < self.tech.full_name
                         else [self.tech.id, self.tech2.id])
        self.assertEqual(data['requirements'][0].critical, True)  # critical first
        self.assertTrue(data['cells'][str(self.tech.id)][str(self.induction.id)]['compliant'])

    def test_monthly_report_includes_training(self):
        session = self.session()
        SessionService.mark_held(session=session, actual_date=TODAY, follow_up_date=TODAY, by=self.officer,
                                 attendance={str(self.tech.id): 'attended', str(self.tech2.id): 'absent'})
        figures = {f['key']: f['value'] for f in compute(self.org.id, month_start(TODAY))['figures']}
        self.assertEqual(figures['training_sessions_held'], 1)
        self.assertEqual(figures['training_attendance_pct'], 50)
        self.assertEqual(figures['training_gaps'], len(gaps(self.org.id)))


class AccessTests(TrainingTestCase):

    def test_staff_see_only_their_own_record(self):
        client = client_for(self.tech)
        own = client.get(f'{API}/workers/{self.tech.id}/')
        self.assertEqual(own.status_code, 200)
        self.assertEqual(len(own.json()['requirements']), 3)
        self.assertEqual(client.get(f'{API}/workers/{self.tech2.id}/').status_code, 404)
        self.assertEqual(client.get(f'{API}/matrix/?job_role={self.technician.id}').status_code, 403)
        self.assertEqual(client.get(f'{API}/sessions/').status_code, 403)
        self.assertEqual(client.post(f'{API}/workers/{self.tech.id}/requirements/{self.fuel.id}/completion/',
                                     {'completed_on': str(TODAY), 'evidence_reference': 'x'}, format='json').status_code, 403)

    def test_record_keeper_records_but_does_not_define_requirements(self):
        client = client_for(self.officer)
        self.assertEqual(client.get(f'{API}/matrix/?job_role={self.technician.id}').status_code, 200)
        response = client.post(f'{API}/workers/{self.tech.id}/requirements/{self.fuel.id}/completion/', {
            'completed_on': str(TODAY), 'evidence_reference': 'Cert 77',
            'file': SimpleUploadedFile('cert.pdf', b'%PDF-1.4 synthetic', content_type='application/pdf'),
        }, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        event = response.json()['record']['events'][0]
        self.assertTrue(event['has_file'])
        self.assertEqual(client_for(self.tech).get(f"{API}/evidence/{event['id']}/").status_code, 200)  # their own
        self.assertEqual(client_for(self.tech2).get(f"{API}/evidence/{event['id']}/").status_code, 404)
        self.assertEqual(client.post(f'{API}/requirements/', {'name': 'x', 'kind': 'course'}, format='json').status_code, 403)
        self.assertEqual(client.post(f'{API}/requirements/starter/').status_code, 403)

    def test_hse_starter_set(self):
        response = client_for(self.hse).post(f'{API}/requirements/starter/')
        self.assertEqual(response.json()['created'], 9)  # induction, LOTO and fuel already exist
        starter = CompetenceRequirement.objects.get(organization=self.org, name='Tank top engineering — safe methods')
        self.assertTrue(starter.requires_assessment and starter.requires_authorization)
        self.assertFalse(starter.job_roles.exists())

    def test_observer_without_team_view_has_no_matrix(self):
        self.assertEqual(client_for(self.observer).get(f'{API}/attention/').status_code, 403)

    def test_other_organizations(self):
        outsider = make_member(make_org('training-other'), 'hse_manager', 'olga-trn')
        client = client_for(outsider)
        self.assertEqual(client.get(f'{API}/workers/{self.tech.id}/').status_code, 404)
        self.assertEqual(client.get(f'{API}/matrix/?job_role={self.technician.id}').status_code, 404)
        self.assertEqual(client.post(f'{API}/workers/{self.tech.id}/requirements/{self.fuel.id}/completion/',
                                     {'completed_on': str(TODAY), 'evidence_reference': 'x'}, format='json').status_code, 404)

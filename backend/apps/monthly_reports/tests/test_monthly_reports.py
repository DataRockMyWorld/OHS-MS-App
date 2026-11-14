"""
Monthly OHS reports (milestone 5). Synthetic data only.

Rules covered: figures come from the records; a missing input is never zero;
approval is blocked until the month has ended, PIs are reviewed, inputs are
entered (or not applicable with a reason) and the summary is written;
approval freezes a snapshot and its PDF; later changes at source don't alter
it and are reported; corrections become Rev 2; viewers see approved reports only.
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import JobRole, Notification
from apps.accounts.services import AccessService
from apps.core.testing import client_for, make_member, make_org
from apps.corrective_actions.models import CorrectiveAction
from apps.corrective_actions.services import CorrectiveActionService
from apps.incidents.models import Incident
from apps.monthly_reports.models import MonthlyInputHistory, ReportSnapshot
from apps.monthly_reports.services import (
    InputService, ReportPermissionError, ReportService, ReportServiceError, baselines, changes_since_approval, compute, readiness,
)
from apps.observations.models import PotentialIncident
from apps.observations.services import PotentialIncidentService, TargetService, month_start

TODAY = timezone.localdate()
THIS_MONTH = month_start(TODAY)
LAST_MONTH = month_start(THIS_MONTH - timedelta(days=1))
TWO_AGO = month_start(LAST_MONTH - timedelta(days=1))
API = '/api/v1'


class ReportTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('report-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-rep')
        cls.tech = make_member(cls.org, 'staff', 'tom-rep')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-rep')
        technician = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        AccessService.assign_job_role(user=cls.tech, job_role=technician, effective_from=date(2020, 1, 1), assigned_by=None)
        TargetService.schedule(organization_id=cls.org.id, job_role=technician, monthly_target=2,
                               effective_from=date(2020, 1, 1), created_by=cls.hse)

    def pi(self, month, accept=True):
        pi, _ = PotentialIncidentService.submit(reporter=self.tech, data={
            'client_submission_id': uuid.uuid4(), 'observation_type': 'unsafe_condition', 'title': 'Synthetic PI',
            'description': 'x', 'occurred_at': timezone.now() - timedelta(hours=1),
        })
        PotentialIncident.objects.filter(pk=pi.pk).update(credit_month=month)
        pi.refresh_from_db()
        if accept:
            PotentialIncidentService.accept(pi=pi, reviewer=self.hse)
        return pi

    def incident(self, kind, day):
        return Incident.objects.create(
            organization=self.org, title='Synthetic', incident_type=kind, date_of_incident=day,
            description='x', reported_by=self.hse, reference_number=f'INC-{uuid.uuid4().hex[:8]}',
        )

    def fill_inputs(self, month, hours=Decimal('20000')):
        for d in InputService.definitions(self.org.id):
            if d.code == 'hours_worked':
                InputService.record(organization_id=self.org.id, definition=d, month=month, value=hours,
                                    not_applicable=False, na_reason='', by=self.hse)
            elif d.code == 'permits_issued':
                InputService.record(organization_id=self.org.id, definition=d, month=month, value=None,
                                    not_applicable=True, na_reason='No permit work this month', by=self.hse)
            else:
                InputService.record(organization_id=self.org.id, definition=d, month=month, value=Decimal('5'),
                                    not_applicable=False, na_reason='', by=self.hse)

    def ready_report(self, month=LAST_MONTH):
        report = ReportService.start(organization_id=self.org.id, month=month, by=self.hse)
        self.fill_inputs(month)
        ReportService.update_narrative(report=report, data={'executive_summary': 'A quiet month.'}, by=self.hse)
        return report

    def figure(self, data, key):
        return next(f for f in data['figures'] if f['key'] == key)['value']


class InputTests(ReportTestCase):

    def test_defaults_and_missing_is_not_zero(self):
        codes = [d.code for d in InputService.definitions(self.org.id)]
        self.assertEqual(codes, ['jobs_completed', 'toolbox_talks', 'permits_issued', 'hours_worked'])
        data = compute(self.org.id, LAST_MONTH)
        self.assertEqual({i['state'] for i in data['inputs']}, {'missing'})
        self.assertIsNone(self.figure(data, 'ltifr'))
        self.assertEqual(next(f for f in data['figures'] if f['key'] == 'ltifr')['note'], 'Needs hours worked')

    def test_rules_and_history(self):
        talks = InputService.definitions(self.org.id).get(code='toolbox_talks')
        record = lambda **kw: InputService.record(organization_id=self.org.id, definition=talks, month=LAST_MONTH,
                                                  by=self.hse, **{'value': None, 'not_applicable': False, 'na_reason': '', **kw})
        with self.assertRaisesMessage(ReportServiceError, 'not applicable'):
            record(not_applicable=True)
        with self.assertRaisesMessage(ReportServiceError, 'zero or more'):
            record(value=Decimal('-1'))
        with self.assertRaisesMessage(ReportServiceError, 'current or past'):
            InputService.record(organization_id=self.org.id, definition=talks, month=THIS_MONTH + timedelta(days=40),
                                value=Decimal('1'), not_applicable=False, na_reason='', by=self.hse)
        record(value=Decimal('0'))
        self.assertEqual(InputService.for_month(self.org.id, LAST_MONTH)[1]['state'], 'entered')  # zero is a real value
        record(value=None)
        self.assertEqual(InputService.for_month(self.org.id, LAST_MONTH)[1]['state'], 'missing')
        self.assertEqual(MonthlyInputHistory.objects.count(), 2)

    def test_only_hse_enters_inputs(self):
        talks = InputService.definitions(self.org.id).get(code='toolbox_talks')
        url = f'{API}/monthly-reports/{LAST_MONTH:%Y-%m}/inputs/'
        body = {'definition': str(talks.id), 'value': '4'}
        self.assertEqual(client_for(self.observer).post(url, body, format='json').status_code, 403)
        self.assertEqual(client_for(self.hse).post(url, body, format='json').status_code, 200)
        # The service refuses too, whatever calls it.
        with self.assertRaises(ReportPermissionError):
            InputService.record(organization_id=self.org.id, definition=talks, month=LAST_MONTH, value=Decimal('1'),
                                not_applicable=False, na_reason='', by=self.observer)
        with self.assertRaises(ReportPermissionError):
            ReportService.start(organization_id=self.org.id, month=LAST_MONTH, by=self.observer)


class FigureTests(ReportTestCase):

    def test_figures_come_from_the_records(self):
        self.pi(LAST_MONTH)
        self.pi(LAST_MONTH)
        self.pi(LAST_MONTH, accept=False)
        self.pi(TWO_AGO)
        day = LAST_MONTH + timedelta(days=3)
        for kind in ('first_aid', 'medical_treatment', 'lost_time_injury', 'near_miss'):
            self.incident(kind, day)
        self.incident('lost_time_injury', TWO_AGO)
        self.fill_inputs(LAST_MONTH, hours=Decimal('20000'))
        data = compute(self.org.id, LAST_MONTH)
        self.assertEqual(self.figure(data, 'pi_submitted'), 3)
        self.assertEqual(self.figure(data, 'pi_accepted'), 2)
        self.assertEqual(self.figure(data, 'pi_participation_pct'), 100)
        self.assertEqual(self.figure(data, 'incidents_total'), 4)
        self.assertEqual(self.figure(data, 'incidents_recordable'), 2)  # first aid excluded
        self.assertEqual(self.figure(data, 'incidents_lti'), 1)
        self.assertEqual(self.figure(data, 'ltifr'), 50.0)  # 1 × 1,000,000 / 20,000
        self.assertEqual(self.figure(data, 'trifr'), 100.0)

    def test_actions_open_and_overdue_at_month_end(self):
        end = month_start(THIS_MONTH) - timedelta(days=1)
        a = CorrectiveActionService.create_ca(data={'title': 'Overdue at end', 'target_date': end - timedelta(days=5)},
                                              created_by=self.hse)
        b = CorrectiveActionService.create_ca(data={'title': 'Closed after end'}, created_by=self.hse)
        CorrectiveAction.objects.filter(pk__in=[a.pk, b.pk]).update(
            created_at=timezone.make_aware(timezone.datetime.combine(LAST_MONTH, timezone.datetime.min.time())),
        )
        CorrectiveAction.objects.filter(pk=b.pk).update(status='closed', closed_at=timezone.now())
        data = compute(self.org.id, LAST_MONTH)
        self.assertEqual(self.figure(data, 'actions_raised'), 2)
        self.assertEqual(self.figure(data, 'actions_open'), 2)
        self.assertEqual(self.figure(data, 'actions_overdue'), 1)
        self.assertEqual(self.figure(data, 'actions_closed'), 0)


class ApprovalTests(ReportTestCase):

    def blocked(self, report):
        live = compute(self.org.id, report.month)
        return {c['key'] for c in readiness(self.org.id, report.month, report, live['inputs']) if not c['ok']}

    def test_readiness_blocks_approval(self):
        report = ReportService.start(organization_id=self.org.id, month=LAST_MONTH, by=self.hse)
        self.pi(LAST_MONTH, accept=False)
        self.assertEqual(self.blocked(report), {
            'pis_reviewed', 'summary', 'input:jobs_completed', 'input:toolbox_talks', 'input:permits_issued',
            'input:hours_worked',
        })
        with self.assertRaisesMessage(ReportServiceError, 'Not ready to approve'):
            ReportService.approve(report=report, by=self.hse)
        current = ReportService.start(organization_id=self.org.id, month=THIS_MONTH, by=self.hse)
        self.assertIn('month_ended', self.blocked(current))

    def test_approval_freezes_the_snapshot_and_pdf(self):
        self.pi(LAST_MONTH)
        report = self.ready_report()
        with self.captureOnCommitCallbacks(execute=True):
            snapshot = ReportService.approve(report=report, by=self.hse)
        snapshot.refresh_from_db()
        self.assertEqual((snapshot.revision_number, snapshot.pdf_status), (1, 'ready'))
        self.assertTrue(snapshot.pdf.open('rb').read(5) == b'%PDF-')
        self.assertEqual(len(snapshot.pdf_sha256), 64)
        self.assertEqual(self.figure(snapshot.data, 'pi_accepted'), 1)
        self.assertTrue(Notification.objects.filter(user=self.observer, title__contains='OHS report approved').exists())
        with self.assertRaisesMessage(ReportServiceError, 'locked'):
            ReportService.update_narrative(report=report, data={'executive_summary': 'Changed'}, by=self.hse)

        # A record changes at source after approval: the snapshot stays, and the change is reported.
        self.incident('lost_time_injury', LAST_MONTH + timedelta(days=2))
        snapshot.refresh_from_db()
        self.assertEqual(self.figure(snapshot.data, 'incidents_lti'), 0)
        changes = changes_since_approval(snapshot, compute(self.org.id, LAST_MONTH))
        self.assertIn('Lost-time injuries', {c['label'] for c in changes})

    def test_correction_becomes_the_next_revision(self):
        report = self.ready_report()
        first = ReportService.approve(report=report, by=self.hse)
        with self.assertRaisesMessage(ReportServiceError, 'what is being corrected'):
            ReportService.start_correction(report=report, reason=' ', by=self.hse)
        ReportService.start_correction(report=report, reason='LTI reported late', by=self.hse)
        report.refresh_from_db()
        self.assertEqual((report.status, report.revision_number), ('draft', 2))
        second = ReportService.approve(report=report, by=self.hse)
        self.assertEqual(second.revision_number, 2)
        self.assertEqual(second.data['correction_reason'], 'LTI reported late')
        self.assertEqual(ReportSnapshot.objects.get(pk=first.pk).revision_number, 1)

    def test_baselines_use_approved_reports_only(self):
        self.pi(TWO_AGO)
        earlier = self.ready_report(TWO_AGO)
        ReportService.approve(report=earlier, by=self.hse)
        self.pi(LAST_MONTH)
        self.pi(LAST_MONTH)
        base = baselines(self.org.id, LAST_MONTH)
        self.assertEqual(base['pi_accepted'], {'previous': 1, 'average': 1.0, 'months': 1})
        self.assertNotIn(LAST_MONTH.strftime('%Y-%m'), str(base))


class AccessTests(ReportTestCase):

    def url(self, month=LAST_MONTH, suffix=''):
        return f'{API}/monthly-reports/{month:%Y-%m}/{suffix}'

    def test_viewers_see_approved_reports_only(self):
        report = self.ready_report()
        observer = client_for(self.observer)
        self.assertEqual(observer.get(self.url()).status_code, 404)
        self.assertEqual(observer.get(f'{API}/monthly-reports/').json(), [])
        with self.captureOnCommitCallbacks(execute=True):
            ReportService.approve(report=report, by=self.hse)
        body = observer.get(self.url()).json()
        self.assertEqual(body['approved']['narrative']['executive_summary'], 'A quiet month.')
        self.assertNotIn('live', body)
        pdf = observer.get(self.url(suffix='snapshots/1/pdf/'))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(b''.join(pdf.streaming_content)[:5], b'%PDF-')
        self.assertEqual(observer.patch(self.url(), {'executive_summary': 'x'}, format='json').status_code, 403)
        self.assertEqual(observer.post(self.url(suffix='approve/')).status_code, 403)

    def test_staff_have_no_access(self):
        self.assertEqual(client_for(self.tech).get(f'{API}/monthly-reports/').status_code, 403)

    def test_hse_preview_and_draft_summary(self):
        self.ready_report()
        client = client_for(self.hse)
        preview = client.get(self.url(suffix='preview-pdf/'))
        self.assertEqual((preview.status_code, preview.content[:5]), (200, b'%PDF-'))
        self.assertIn('potential incidents were accepted', client.get(self.url(suffix='draft-summary/')).json()['text'])
        body = client.get(self.url()).json()
        self.assertEqual(body['report']['status'], 'draft')
        self.assertTrue(all(c['ok'] for c in body['readiness']))

    def test_other_organizations_see_their_own_month(self):
        report = self.ready_report()
        ReportService.approve(report=report, by=self.hse)
        outsider = make_member(make_org('report-other'), 'hse_manager', 'olga-rep')
        body = client_for(outsider).get(self.url()).json()
        self.assertIsNone(body['report'])
        self.assertIsNone(body['approved'])
        self.assertEqual(client_for(outsider).get(self.url(suffix='snapshots/1/pdf/')).status_code, 404)

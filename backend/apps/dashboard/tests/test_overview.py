"""
Overview (milestone 7). Synthetic data only.

Rules covered: the attention queue counts each source and links to its
filtered list; items appear only to members who can act on them and only when
there is something to do; last month's report stays in the queue until
approved; "at a glance" matches the monthly report's figures, and a missing
input is None, never 0; links to lists the viewer can't open are withheld;
other organizations' records never count.
"""
import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.core.testing import client_for, make_member, make_org
from apps.corrective_actions.constants import CAStatus
from apps.corrective_actions.models import CorrectiveAction
from apps.corrective_actions.services import CorrectiveActionService
from apps.incidents.models import Incident
from apps.monthly_reports.constants import ReportStatus
from apps.monthly_reports.models import MonthlyReport
from apps.monthly_reports.services import compute
from apps.observations.services import PotentialIncidentService, month_start

TODAY = timezone.localdate()
THIS_MONTH = month_start(TODAY)
LAST_MONTH = month_start(THIS_MONTH - timedelta(days=1))
URL = '/api/v1/dashboard/'


class OverviewTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('overview-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-ov')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-ov')
        cls.staff = make_member(cls.org, 'staff', 'sam-ov')
        cls.other_org = make_org('overview-other')
        cls.other_hse = make_member(cls.other_org, 'hse_manager', 'olu-ov')

    def get(self, user, **params):
        return client_for(user).get(URL, params)

    def items(self, user):
        response = self.get(user)
        self.assertEqual(response.status_code, 200)
        return {i['key']: i for i in response.json()['attention']}

    def glance(self, user, month=None):
        response = self.get(user, **({'month': month} if month else {}))
        self.assertEqual(response.status_code, 200)
        return {r['key']: r for r in response.json()['glance']['rows']}

    def submit_pi(self, reporter):
        pi, _ = PotentialIncidentService.submit(reporter=reporter, data={
            'client_submission_id': uuid.uuid4(), 'observation_type': 'unsafe_condition', 'title': 'Synthetic PI',
            'description': 'x', 'occurred_at': timezone.now() - timedelta(hours=1),
        })
        return pi

    def action(self, status=CAStatus.OPEN, **data):
        ca = CorrectiveActionService.create_ca(data={'title': 'Synthetic action', **data}, created_by=self.hse)
        CorrectiveAction.objects.filter(pk=ca.pk).update(status=status)
        return ca


class AttentionTests(OverviewTestCase):

    def test_pis_awaiting_review_link_to_the_filtered_queue(self):
        self.submit_pi(self.staff)
        self.submit_pi(self.staff)
        item = self.items(self.hse)['pis_to_review']
        self.assertEqual(item['count'], 2)
        self.assertEqual(item['to'], '/potential-incidents?status=submitted')
        self.assertIn('Oldest submitted', item['detail'])

    def test_reviewed_pis_leave_the_queue(self):
        pi = self.submit_pi(self.staff)
        PotentialIncidentService.accept(pi=pi, reviewer=self.hse)
        self.assertNotIn('pis_to_review', self.items(self.hse))

    def test_actions_to_verify_effectiveness_and_overdue(self):
        self.action(CAStatus.IMPLEMENTED)
        self.action(CAStatus.VERIFIED)
        self.action(CAStatus.VERIFIED, effectiveness_requirement='not_applicable', effectiveness_na_reason='Admin fix')
        self.action(CAStatus.OPEN, target_date=TODAY - timedelta(days=3))
        self.action(CAStatus.OPEN, target_date=TODAY)  # due today is not overdue
        items = self.items(self.hse)
        self.assertEqual(items['actions_to_verify']['count'], 1)
        self.assertEqual(items['actions_to_verify']['to'], '/corrective-actions?status=implemented')
        self.assertEqual(items['effectiveness_reviews']['count'], 1)
        self.assertEqual(items['actions_overdue']['count'], 1)
        self.assertIn('3 days late', items['actions_overdue']['detail'])

    def test_completed_work_awaiting_verification_is_not_overdue(self):
        ca = self.action(CAStatus.IMPLEMENTED, target_date=TODAY - timedelta(days=3))
        CorrectiveAction.objects.filter(pk=ca.pk).update(completed_at=timezone.now())
        self.action(CAStatus.IN_PROGRESS, target_date=TODAY - timedelta(days=3))
        # The queue, the month's figure and the list it links to agree.
        self.assertEqual(self.items(self.hse)['actions_overdue']['count'], 1)
        self.assertEqual(self.glance(self.hse)['actions_overdue']['value'], 1)
        listed = client_for(self.hse).get('/api/v1/corrective-actions/', {'overdue': 'true'}).json()
        self.assertEqual(listed['count'], 1)

    def test_decisions_come_before_dated_work(self):
        self.action(CAStatus.OPEN, target_date=TODAY - timedelta(days=1))
        self.submit_pi(self.staff)
        keys = [i['key'] for i in self.get(self.hse).json()['attention']]
        self.assertLess(keys.index('pis_to_review'), keys.index('actions_overdue'))

    def test_last_months_report_stays_until_approved(self):
        item = self.items(self.hse)['monthly_report']
        self.assertEqual(item['to'], f'/monthly-reports/{LAST_MONTH:%Y-%m}')
        self.assertIn('Still needed', item['detail'])
        MonthlyReport.objects.create(organization=self.org, month=LAST_MONTH, status=ReportStatus.APPROVED,
                                     created_by=self.hse)
        self.assertNotIn('monthly_report', self.items(self.hse))

    def test_observer_sees_no_work_they_cannot_do(self):
        self.submit_pi(self.staff)
        self.action(CAStatus.IMPLEMENTED)
        self.assertEqual(self.items(self.observer), {})

    def test_staff_have_no_overview(self):
        self.assertEqual(self.get(self.staff).status_code, 403)

    def test_other_organizations_records_never_count(self):
        self.submit_pi(make_member(self.other_org, 'staff', 'oscar-ov'))
        self.assertNotIn('pis_to_review', self.items(self.hse))
        self.assertEqual(self.items(self.other_hse)['pis_to_review']['count'], 1)


class GlanceTests(OverviewTestCase):

    def test_figures_match_the_monthly_report(self):
        for kind in ('injury', 'first_aid', 'lost_time_injury'):
            Incident.objects.create(
                organization=self.org, title='Synthetic', incident_type=kind, date_of_incident=TODAY,
                description='x', reported_by=self.hse, reference_number=f'INC-{uuid.uuid4().hex[:8]}',
            )
        rows = self.glance(self.hse)
        figures = {f['key']: f['value'] for f in compute(self.org.id, THIS_MONTH)['figures']}
        self.assertEqual(rows['incidents_recordable']['value'], figures['incidents_recordable'])
        self.assertEqual(rows['incidents_recordable']['value'], 2)  # first aid excluded
        self.assertEqual(rows['incidents_lti']['value'], 1)

    def test_missing_input_is_not_entered_never_zero(self):
        rows = self.glance(self.hse)
        self.assertIsNone(rows['input:toolbox_talks']['value'])
        self.assertIsNone(rows['ltifr']['value'])
        self.assertEqual(rows['ltifr']['note'], 'Needs hours worked')

    def test_overdue_this_month_is_as_of_today(self):
        self.action(CAStatus.OPEN, target_date=TODAY - timedelta(days=1))
        self.action(CAStatus.OPEN, target_date=TODAY)  # due today, still within the month: not overdue yet
        self.assertEqual(self.glance(self.hse)['actions_overdue']['value'], 1)

    def test_figures_link_to_their_filtered_lists(self):
        rows = self.glance(self.hse)
        self.assertEqual(rows['actions_overdue']['to'], '/corrective-actions?overdue=1')
        self.assertIn(f'date_from={THIS_MONTH:%Y-%m-%d}', rows['incidents_lti']['to'])
        self.assertIn('incident_type=lost_time_injury', rows['incidents_lti']['to'])

    def test_observer_gets_figures_without_links_to_records_or_drafts(self):
        rows = self.glance(self.observer)
        self.assertIsNone(rows['actions_overdue']['to'])
        self.assertIsNone(rows['incidents_recordable']['to'])
        self.assertIsNone(rows['input:toolbox_talks']['to'])
        report = self.get(self.observer).json()['glance']['report']
        self.assertIsNone(report['link'])  # no approved revision yet

    def test_month_parameter(self):
        self.assertEqual(self.get(self.hse, month=f'{LAST_MONTH:%Y-%m}').json()['glance']['month'],
                         f'{LAST_MONTH:%Y-%m}')
        next_month = month_start(THIS_MONTH + timedelta(days=32))
        self.assertEqual(self.get(self.hse, month=f'{next_month:%Y-%m}').status_code, 400)
        self.assertEqual(self.get(self.hse, month='soon').status_code, 400)

    def test_report_status(self):
        report = self.get(self.hse, month=f'{LAST_MONTH:%Y-%m}').json()['glance']['report']
        self.assertEqual(report['state'], 'not_approved')
        self.assertEqual(self.get(self.hse).json()['glance']['report']['state'], 'in_progress')


class TenantGlanceTests(OverviewTestCase):

    def test_glance_counts_only_own_organization(self):
        Incident.objects.create(
            organization=self.other_org, title='Other', incident_type='injury', date_of_incident=TODAY,
            description='x', reported_by=self.other_hse, reference_number=f'INC-{uuid.uuid4().hex[:8]}',
        )
        self.assertEqual(self.glance(self.hse)['incidents_recordable']['value'], 0)
        self.assertEqual(self.glance(self.other_hse)['incidents_recordable']['value'], 1)

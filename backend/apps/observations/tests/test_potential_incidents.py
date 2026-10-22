"""
Potential incidents (milestone 3). Synthetic data only.

GPS rules covered: staff submit PIs (four types, photos); network retries never
duplicate a report or a photo; only accepted reports earn credit, in their
submission month; accepted duplicates earn credit but share one issue and its
actions; targets are effective-dated per job role (technician 2,
management/admin 1); the league ranks by achievement with shared ranks.
"""
import uuid
from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import JobRole, Notification
from apps.accounts.services import AccessService
from apps.core.testing import client_for, make_member, make_org, make_site, make_user, result_ids
from apps.observations.models import Issue, PotentialIncident, PITarget
from apps.observations.services import (
    LeagueService, ObservationServiceError, PotentialIncidentService, TargetService, month_start,
)

PNG = bytes.fromhex(
    '89504e470d0a1a0a0000000d4948445200000001000000010806000000'
    '1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082'
)


def pi_payload(**overrides):
    payload = {
        'client_submission_id': str(uuid.uuid4()),
        'observation_type': 'unsafe_condition',
        'impacts': ['safety', 'assets'],
        'title': 'Leaking nozzle (synthetic)',
        'description': 'Fuel dripping when holstered.',
        'immediate_action': 'Pump isolated, cones placed.',
        'location_detail': 'Dispenser 3',
        'occurred_at': (timezone.now() - timedelta(hours=1)).isoformat(),
    }
    payload.update(overrides)
    return payload


class PITestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('pi-org')
        cls.site = make_site(cls.org, 'Synthetic Station A')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-pi')
        cls.tech = make_member(cls.org, 'staff', 'tom-tech')
        cls.tech2 = make_member(cls.org, 'staff', 'tia-tech')
        cls.manager = make_member(cls.org, 'management_observer', 'mo-manager')
        cls.technician = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        cls.management = JobRole.objects.create(organization=cls.org, name='Management', code='management')
        jan = date(2026, 1, 1)
        for user, role in ((cls.tech, cls.technician), (cls.tech2, cls.technician), (cls.manager, cls.management)):
            AccessService.assign_job_role(user=user, job_role=role, effective_from=jan, assigned_by=None)
        TargetService.schedule(organization_id=cls.org.id, job_role=cls.technician, monthly_target=2,
                               effective_from=jan, created_by=cls.hse)
        TargetService.schedule(organization_id=cls.org.id, job_role=cls.management, monthly_target=1,
                               effective_from=jan, created_by=cls.hse)

    def submit(self, user=None, expect=201, **overrides):
        response = client_for(user or self.tech).post('/api/v1/potential-incidents/', pi_payload(**overrides), format='json')
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()

    def act(self, pi_id, verb, user=None, **data):
        return client_for(user or self.hse).post(f'/api/v1/potential-incidents/{pi_id}/{verb}/', data, format='json')


class SubmissionTests(PITestCase):

    def test_retried_submission_returns_the_original(self):
        payload = pi_payload()
        client = client_for(self.tech)
        first = client.post('/api/v1/potential-incidents/', payload, format='json')
        second = client.post('/api/v1/potential-incidents/', payload, format='json')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()['id'], second.json()['id'])
        self.assertEqual(PotentialIncident.objects.filter(reported_by=self.tech).count(), 1)

    def test_same_client_id_from_another_reporter_is_a_different_report(self):
        payload = pi_payload()
        client_for(self.tech).post('/api/v1/potential-incidents/', payload, format='json')
        other = client_for(self.tech2).post('/api/v1/potential-incidents/', payload, format='json')
        self.assertEqual(other.status_code, 201)

    def test_concurrent_retry_race_returns_existing(self):
        payload = pi_payload()
        original = self.submit(**{k: v for k, v in payload.items()})
        real_filter = PotentialIncident.objects.filter
        calls = {'n': 0}

        def first_lookup_misses(*args, **kwargs):
            calls['n'] += 1
            if calls['n'] == 1:  # simulate the race: the pre-check sees nothing
                return PotentialIncident.objects.none()
            return real_filter(*args, **kwargs)

        with mock.patch.object(PotentialIncident.objects, 'filter', side_effect=first_lookup_misses):
            response = client_for(self.tech).post('/api/v1/potential-incidents/', payload, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['id'], original['id'])

    def test_reference_and_credit_month(self):
        body = self.submit(site=str(self.site.id))
        self.assertRegex(body['reference_number'], r'^PI-\d{4}-0001$')
        self.assertEqual(body['credit_month'], month_start(timezone.localdate()).isoformat())
        self.assertEqual(body['status'], 'submitted')
        self.assertEqual(body['impacts'], ['safety', 'assets'])

    def test_validation(self):
        self.submit(expect=400, observation_type='rumour')
        self.submit(expect=400, impacts=['morale'])
        self.submit(expect=400, occurred_at=(timezone.now() + timedelta(days=1)).isoformat())
        other_site = make_site(make_org('pi-other-site'))
        self.submit(expect=400, site=str(other_site.id))

    def test_photo_upload_is_idempotent(self):
        pi = self.submit()
        upload_id = str(uuid.uuid4())
        url = f"/api/v1/potential-incidents/{pi['id']}/photos/"
        client = client_for(self.tech)
        send = lambda: client.post(url, {'file': SimpleUploadedFile('p.png', PNG, 'image/png'),
                                         'client_upload_id': upload_id}, format='multipart')
        first, second = send(), send()
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        self.assertEqual(first.json()['id'], second.json()['id'])
        detail = client.get(f"/api/v1/potential-incidents/{pi['id']}/").json()
        self.assertEqual(len(detail['photos']), 1)

    def test_photo_rules(self):
        pi = self.submit()
        url = f"/api/v1/potential-incidents/{pi['id']}/photos/"
        not_image = client_for(self.tech).post(url, {
            'file': SimpleUploadedFile('a.pdf', b'%PDF', 'application/pdf'), 'client_upload_id': str(uuid.uuid4()),
        }, format='multipart')
        self.assertEqual(not_image.status_code, 400)
        someone_else = client_for(self.tech2).post(url, {
            'file': SimpleUploadedFile('p.png', PNG, 'image/png'), 'client_upload_id': str(uuid.uuid4()),
        }, format='multipart')
        self.assertEqual(someone_else.status_code, 404)  # not visible to them at all


class VisibilityTests(PITestCase):

    def test_staff_see_only_their_own_reports(self):
        mine = self.submit()
        theirs = self.submit(user=self.tech2)
        self.assertEqual(result_ids(client_for(self.tech).get('/api/v1/potential-incidents/')), {mine['id']})
        self.assertEqual(client_for(self.tech).get(f"/api/v1/potential-incidents/{theirs['id']}/").status_code, 404)
        self.assertTrue({mine['id'], theirs['id']} <= result_ids(client_for(self.hse).get('/api/v1/potential-incidents/')))

    def test_observers_can_submit(self):
        self.submit(user=self.manager)

    def test_only_hse_reviews(self):
        pi = self.submit()
        for verb, data in (('accept', {}), ('reject', {'reason': 'x'}), ('request-info', {'reason': 'x'})):
            self.assertEqual(self.act(pi['id'], verb, user=self.tech, **data).status_code, 403)
        self.assertEqual(client_for(self.tech).get('/api/v1/issues/').status_code, 403)
        self.assertEqual(client_for(self.tech).get('/api/v1/potential-incidents/counts/').status_code, 403)


class ReviewTests(PITestCase):

    def test_accept_creates_an_issue_and_notifies(self):
        pi = self.submit(site=str(self.site.id))
        body = self.act(pi['id'], 'accept').json()
        self.assertEqual(body['status'], 'accepted')
        self.assertFalse(body['is_duplicate'])
        issue = Issue.objects.get(id=body['issue']['id'])
        self.assertEqual((issue.title, issue.site), (pi['title'], self.site))
        self.assertTrue(Notification.objects.filter(user=self.tech, title='Your report was accepted').exists())

    def test_duplicate_shares_issue_and_both_earn_credit(self):
        first = self.act(self.submit()['id'], 'accept').json()
        second_pi = self.submit(user=self.tech2)
        second = self.act(second_pi['id'], 'accept', issue=first['issue']['id']).json()
        self.assertTrue(second['is_duplicate'])
        self.assertEqual(second['issue']['id'], first['issue']['id'])
        rows = {r.user_id: r for r in LeagueService.rows(self.org.id, month_start(timezone.localdate()))}
        self.assertEqual((rows[str(self.tech.id)].accepted, rows[str(self.tech2.id)].accepted), (1, 1))
        summary = LeagueService.summary(self.org.id, month_start(timezone.localdate()), list(rows.values()))
        self.assertEqual((summary['accepted'], summary['unique_issues']), (2, 1))

    def test_cannot_link_to_other_tenants_or_closed_issue(self):
        other = make_org('pi-foreign')
        foreign = Issue.objects.create(organization=other, reference_number='ISS-X', title='x',
                                       observation_type='unsafe_act', created_by=make_user(other, 'hse_manager', 'fo'))
        pi = self.submit()
        self.assertEqual(self.act(pi['id'], 'accept', issue=str(foreign.id)).status_code, 400)
        closed = self.act(self.submit()['id'], 'accept').json()['issue']['id']
        Issue.objects.filter(id=closed).update(status='closed')
        self.assertEqual(self.act(pi['id'], 'accept', issue=closed).status_code, 400)

    def test_reject_needs_reason_and_earns_no_credit(self):
        pi = self.submit()
        self.assertEqual(self.act(pi['id'], 'reject', reason='').status_code, 400)
        body = self.act(pi['id'], 'reject', reason='Maintenance request, not OHS.').json()
        self.assertEqual((body['status'], body['review_note']), ('rejected', 'Maintenance request, not OHS.'))
        row = next(r for r in LeagueService.rows(self.org.id, month_start(timezone.localdate())) if r.user_id == str(self.tech.id))
        self.assertEqual(row.accepted, 0)

    def test_info_request_round_trip(self):
        pi = self.submit()
        self.assertEqual(self.act(pi['id'], 'request-info', reason='Which dispenser?').json()['status'], 'info_requested')
        self.assertEqual(self.act(pi['id'], 'respond', user=self.tech2, response='x').status_code, 404)
        body = self.act(pi['id'], 'respond', user=self.tech, response='Dispenser 4', location_detail='Dispenser 4').json()
        self.assertEqual((body['status'], body['location_detail']), ('submitted', 'Dispenser 4'))
        self.assertEqual(
            [h['to_status'] for h in body['status_history']], ['submitted', 'info_requested', 'submitted'],
        )

    def test_reopening_a_decision_removes_credit(self):
        pi = self.submit()
        self.act(pi['id'], 'accept')
        self.assertEqual(self.act(pi['id'], 'reopen-review', reason='Wrong issue').json()['status'], 'submitted')
        row = next(r for r in LeagueService.rows(self.org.id, month_start(timezone.localdate())) if r.user_id == str(self.tech.id))
        self.assertEqual((row.accepted, row.pending), (0, 1))


class CreditAndLeagueTests(PITestCase):

    def make_pi(self, user, submitted: datetime, status='accepted'):
        pi, _ = PotentialIncidentService.submit(data={
            'client_submission_id': uuid.uuid4(), 'observation_type': 'unsafe_act', 'title': 't',
            'description': 'd', 'occurred_at': submitted,
        }, reporter=user)
        PotentialIncident.objects.filter(pk=pi.pk).update(
            submitted_at=submitted, credit_month=month_start(submitted.date()), status=status,
        )
        return pi

    def test_credit_counts_in_submission_month_even_if_accepted_later(self):
        september = datetime(2026, 9, 30, 22, tzinfo=dt_timezone.utc)
        self.make_pi(self.tech, september, status='submitted')
        pi = PotentialIncident.objects.get(reported_by=self.tech)
        PotentialIncidentService.accept(pi=pi, reviewer=self.hse)  # accepted "in October"
        sep = {r.user_id: r for r in LeagueService.rows(self.org.id, date(2026, 9, 1))}
        self.assertEqual(sep[str(self.tech.id)].accepted, 1)

    def test_targets_by_job_role_and_ranking(self):
        oct_ = datetime(2026, 10, 5, tzinfo=dt_timezone.utc)
        self.make_pi(self.tech, oct_)
        self.make_pi(self.tech, oct_)          # 2/2 = 100 %
        self.make_pi(self.tech2, oct_)         # 1/2 = 50 %
        self.make_pi(self.manager, oct_)       # 1/1 = 100 %
        self.make_pi(self.tech2, oct_, status='rejected')
        rows = LeagueService.rows(self.org.id, date(2026, 10, 1))
        by = {r.user_id: r for r in rows}
        self.assertEqual((by[str(self.tech.id)].target, by[str(self.manager.id)].target), (2, 1))
        # Ties share rank 1, alphabetical: "Mo" before "Tom"; 50 % ranks 3rd.
        self.assertEqual([(r.name.split()[0], r.rank) for r in rows[:3]], [('Mo', 1), ('Tom', 1), ('Tia', 3)])
        self.assertTrue(by[str(self.tech.id)].met)
        self.assertFalse(by[str(self.tech2.id)].met)
        self.assertIsNone(by[str(self.hse.id)].target)  # no job role, no default target: unranked
        summary = LeagueService.summary(self.org.id, date(2026, 10, 1), rows)
        self.assertEqual((summary['total_target'], summary['accepted'], summary['participation_pct']), (5, 4, 80))

    def test_target_changes_are_effective_dated(self):
        TargetService.schedule(organization_id=self.org.id, job_role=self.technician, monthly_target=3,
                               effective_from=date(2026, 11, 1), created_by=self.hse)
        self.assertEqual(TargetService.target_on(self.org.id, self.technician.id, date(2026, 10, 31)).monthly_target, 2)
        self.assertEqual(TargetService.target_on(self.org.id, self.technician.id, date(2026, 11, 1)).monthly_target, 3)
        with self.assertRaises(ObservationServiceError):
            TargetService.schedule(organization_id=self.org.id, job_role=self.technician, monthly_target=4,
                                   effective_from=date(2026, 10, 1), created_by=self.hse)
        with self.assertRaises(ObservationServiceError):
            TargetService.schedule(organization_id=self.org.id, job_role=self.technician, monthly_target=4,
                                   effective_from=date(2027, 1, 15), created_by=self.hse)

    def test_default_target_applies_without_job_role_target(self):
        TargetService.schedule(organization_id=self.org.id, job_role=None, monthly_target=1,
                               effective_from=date(2026, 1, 1), created_by=self.hse)
        row = next(r for r in LeagueService.rows(self.org.id, date(2026, 10, 1)) if r.user_id == str(self.hse.id))
        self.assertEqual(row.target, 1)

    def test_job_role_change_uses_role_held_at_month_end(self):
        AccessService.assign_job_role(user=self.tech, job_role=self.management,
                                      effective_from=date(2026, 10, 15), assigned_by=None)
        row = next(r for r in LeagueService.rows(self.org.id, date(2026, 10, 1)) if r.user_id == str(self.tech.id))
        self.assertEqual(row.target, 1)
        sep = next(r for r in LeagueService.rows(self.org.id, date(2026, 9, 1)) if r.user_id == str(self.tech.id))
        self.assertEqual(sep.target, 2)

    def test_league_api_open_to_members_targets_api_hse_only(self):
        body = client_for(self.tech).get('/api/v1/pi-league/?month=2026-10').json()
        self.assertEqual(body['me']['target'], 2)
        self.assertEqual(client_for(self.tech).get('/api/v1/pi-league/?month=bad').status_code, 400)
        self.assertEqual(client_for(self.tech).get('/api/v1/pi-targets/').status_code, 200)
        payload = {'job_role': str(self.technician.id), 'monthly_target': 3, 'effective_from': '2027-01-01'}
        self.assertEqual(client_for(self.tech).post('/api/v1/pi-targets/', payload, format='json').status_code, 403)
        self.assertEqual(client_for(self.hse).post('/api/v1/pi-targets/', payload, format='json').status_code, 201)
        self.assertEqual(PITarget.objects.get(job_role=self.technician, effective_from=date(2026, 1, 1)).effective_to,
                         date(2026, 12, 31))


class IssueTests(PITestCase):

    def test_issue_actions_and_closure(self):
        issue_id = self.act(self.submit()['id'], 'accept').json()['issue']['id']
        issue = Issue.objects.get(id=issue_id)
        response = client_for(self.hse).post('/api/v1/corrective-actions/', {
            'title': 'Replace nozzle', 'source_type': 'issue', 'source_issue': issue_id,
            'assigned_to': str(self.tech.id),
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        detail = client_for(self.hse).get(f'/api/v1/issues/{issue_id}/').json()
        self.assertEqual(len(detail['actions']), 1)
        self.assertEqual(len(detail['reports']), 1)
        close = client_for(self.hse).post(f'/api/v1/issues/{issue_id}/close/', {'reason': 'Fixed'}, format='json')
        self.assertEqual(close.status_code, 400)  # action still open
        # Actions close through their own lifecycle (tested in corrective_actions).
        issue.corrective_actions.update(status='closed')
        self.assertEqual(client_for(self.hse).post(f'/api/v1/issues/{issue_id}/close/', {'reason': ''}, format='json').status_code, 400)
        closed = client_for(self.hse).post(f'/api/v1/issues/{issue_id}/close/', {'reason': 'Nozzle replaced'}, format='json')
        self.assertEqual(closed.json()['status'], 'closed')

    def test_action_cannot_link_another_tenants_issue(self):
        other = make_org('pi-foreign-2')
        foreign = Issue.objects.create(organization=other, reference_number='ISS-Y', title='x',
                                       observation_type='unsafe_act', created_by=make_user(other, 'hse_manager', 'fy'))
        response = client_for(self.hse).post('/api/v1/corrective-actions/', {
            'title': 'x', 'source_type': 'issue', 'source_issue': str(foreign.id),
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('source_issue', response.json())

    def test_possible_duplicates_same_type_and_site(self):
        same = self.act(self.submit(site=str(self.site.id))['id'], 'accept').json()['issue']['id']
        self.act(self.submit(site=str(self.site.id), observation_type='unsafe_act')['id'], 'accept')
        pi = self.submit(site=str(self.site.id))
        dupes = client_for(self.hse).get(f"/api/v1/potential-incidents/{pi['id']}/possible-duplicates/").json()
        self.assertEqual([d['id'] for d in dupes], [same])

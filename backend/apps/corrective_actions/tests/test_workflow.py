"""
Shared action tracker workflow (milestone 2). These replace the M1 tests that
pinned the old behaviour (completion auto-advanced on field presence, a fully
effective review closed the action, and the last closed action auto-closed
its investigation).

GPS rules covered here:
- completion, HSE verification and the effectiveness review are separate;
- an effectiveness review can be marked not applicable, with a reason;
- external actions: notification never closes; a GPS site verification
  completes them and HSE verifies and closes;
- an investigation stays open until its closure review is recorded;
- one notification per assignment;
- source links are validated; audit-finding actions go through the service.
"""
from datetime import date

from django.test import TestCase

from apps.accounts.models import Notification
from apps.audits.models import Audit, AuditFinding
from apps.core.testing import client_for, make_member, make_org, make_user, result_ids
from apps.corrective_actions.constants import CAStatus
from apps.corrective_actions.models import CorrectiveAction
from apps.investigations.constants import InvestigationStatus
from apps.investigations.models import Investigation
from apps.investigations.services import InvestigationService

TODAY = date.today().isoformat()


class ActionTrackerTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('ca-flow')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-ca')
        cls.assignee = make_member(cls.org, 'staff', 'eric-ca')
        cls.technician = make_member(cls.org, 'staff', 'tia-tech')
        cls.bystander = make_member(cls.org, 'staff', 'ben-bystander')

    def setUp(self):
        self.hse_client = client_for(self.hse)
        self.assignee_client = client_for(self.assignee)

    def raise_ca(self, expect=201, **extra):
        response = self.hse_client.post('/api/v1/corrective-actions/', {
            'title': 'Replace worn hose', 'assigned_to': str(self.assignee.id),
            'planned_action': 'Replace and test.', **extra,
        }, format='json')
        self.assertEqual(response.status_code, expect, response.content)
        return response.json() if expect != 201 else response.json()['id']

    def raise_external(self, **extra):
        return self.raise_ca(
            responsibility='external', external_party='Site owner (synthetic)',
            follow_up_owner=str(self.technician.id), **extra,
        )

    def transition(self, client, ca_id, new_status, comment=''):
        return client.post(f'/api/v1/corrective-actions/{ca_id}/transition/',
                           {'new_status': new_status, 'comment': comment}, format='json')

    def complete(self, ca_id):
        """Assignee starts, records what was done, then marks the action complete."""
        self.assertEqual(self.transition(self.assignee_client, ca_id, 'in_progress').status_code, 200)
        self.assignee_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {
            'implementation_evidence': 'Job card attached.',
        }, format='json')
        response = self.transition(self.assignee_client, ca_id, 'implemented')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def verify(self, ca_id):
        response = self.transition(self.hse_client, ca_id, 'verified', 'Checked on the job card.')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def review(self, ca_id, rating, **extra):
        return self.hse_client.post(f'/api/v1/corrective-actions/{ca_id}/effectiveness-reviews/', {
            'review_date': TODAY, 'rating': rating, **extra,
        }, format='json')

    def status_of(self, ca_id):
        return CorrectiveAction.objects.get(id=ca_id).status


class InternalActionTests(ActionTrackerTestCase):

    def test_editing_never_moves_the_status(self):
        ca_id = self.raise_ca()
        self.assignee_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {
            'implementation_date': TODAY, 'implementation_evidence': 'Done.',
        }, format='json')
        self.assertEqual(self.status_of(ca_id), CAStatus.OPEN)

    def test_completion_needs_a_description_of_the_work(self):
        ca_id = self.raise_ca()
        self.transition(self.assignee_client, ca_id, 'in_progress')
        response = self.transition(self.assignee_client, ca_id, 'implemented')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.status_of(ca_id), CAStatus.IN_PROGRESS)

    def test_completion_is_not_verification_or_closure(self):
        ca_id = self.raise_ca()
        body = self.complete(ca_id)
        self.assertEqual(body['status'], CAStatus.IMPLEMENTED)
        self.assertEqual(body['completed_by']['id'], str(self.assignee.id))
        self.assertIsNone(body['verified_by'])
        self.assertEqual(self.transition(self.assignee_client, ca_id, 'verified').status_code, 403)
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 400)

    def test_effectiveness_review_only_after_verification(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.assertEqual(self.review(ca_id, 'fully_effective').status_code, 400)
        self.verify(ca_id)
        self.assertEqual(self.review(ca_id, 'fully_effective').status_code, 201)

    def test_fully_effective_review_does_not_close(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.verify(ca_id)
        self.assertEqual(self.review(ca_id, 'fully_effective').json()['status'], CAStatus.VERIFIED)
        response = self.transition(self.hse_client, ca_id, 'closed')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['status'], CAStatus.CLOSED)

    def test_cannot_close_verified_action_without_review(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.verify(ca_id)
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 400)
        self.assertEqual(self.status_of(ca_id), CAStatus.VERIFIED)

    def test_assignee_cannot_review_or_close(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.verify(ca_id)
        review = self.assignee_client.post(f'/api/v1/corrective-actions/{ca_id}/effectiveness-reviews/', {
            'review_date': TODAY, 'rating': 'fully_effective',
        }, format='json')
        self.assertEqual(review.status_code, 403)
        self.assertEqual(self.transition(self.assignee_client, ca_id, 'closed').status_code, 403)

    def test_ineffective_review_returns_action_to_in_progress(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.verify(ca_id)
        response = self.review(ca_id, 'not_effective', next_review_date=TODAY)
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body['status'], CAStatus.IN_PROGRESS)
        self.assertIsNone(body['completed_by'])
        self.assertIsNone(body['verified_by'])

    def test_review_before_a_later_verification_does_not_count(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.verify(ca_id)
        self.review(ca_id, 'fully_effective')
        self.assertEqual(self.transition(self.hse_client, ca_id, 'in_progress', 'Redo').status_code, 200)
        self.complete_again(ca_id)
        self.verify(ca_id)
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 400)

    def complete_again(self, ca_id):
        response = self.transition(self.assignee_client, ca_id, 'implemented')
        self.assertEqual(response.status_code, 200, response.content)

    def test_only_hse_sends_completed_work_back(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.assertEqual(self.transition(self.assignee_client, ca_id, 'in_progress').status_code, 403)

    def test_effectiveness_not_applicable_needs_reason(self):
        response = self.raise_ca(expect=400, effectiveness_requirement='not_applicable')
        self.assertIn('effectiveness_na_reason', response)

    def test_effectiveness_not_applicable_closes_after_verification(self):
        ca_id = self.raise_ca(effectiveness_requirement='not_applicable',
                              effectiveness_na_reason='One-off housekeeping task.')
        self.complete(ca_id)
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 400)  # not verified yet
        self.verify(ca_id)
        self.assertEqual(self.review(ca_id, 'fully_effective').status_code, 400)
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 200)

    def test_only_hse_changes_effectiveness_requirement(self):
        ca_id = self.raise_ca()
        response = self.assignee_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {
            'effectiveness_requirement': 'not_applicable', 'effectiveness_na_reason': 'x',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(CorrectiveAction.objects.get(id=ca_id).effectiveness_requirement, 'required')

    def test_every_transition_is_recorded_in_history(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.verify(ca_id)
        self.review(ca_id, 'fully_effective')
        self.transition(self.hse_client, ca_id, 'closed')
        history = self.hse_client.get(f'/api/v1/corrective-actions/{ca_id}/history/').json()
        self.assertEqual(
            [row['to_status'] for row in history],
            [CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.IMPLEMENTED, CAStatus.VERIFIED, CAStatus.CLOSED],
        )


class ExternalActionTests(ActionTrackerTestCase):

    def test_external_needs_party_and_follow_up_owner(self):
        response = self.raise_ca(expect=400, responsibility='external')
        self.assertIn('external_party', response)
        self.assertIn('follow_up_owner', response)

    def notify(self, ca_id, client=None):
        return (client or client_for(self.technician)).post(
            f'/api/v1/corrective-actions/{ca_id}/external-notifications/',
            {'notified_party': 'Site owner (synthetic)', 'method': 'email', 'notified_on': TODAY},
            format='json',
        )

    def visit(self, ca_id, outcome, client=None):
        return (client or client_for(self.technician)).post(
            f'/api/v1/corrective-actions/{ca_id}/site-verifications/',
            {'visited_on': TODAY, 'outcome': outcome, 'notes': 'Synthetic visit.'},
            format='json',
        )

    def test_notification_alone_never_completes_or_closes(self):
        ca_id = self.raise_external()
        response = self.notify(ca_id)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['status'], CAStatus.OPEN)
        self.assertEqual(len(response.json()['external_notifications']), 1)
        self.transition(self.assignee_client, ca_id, 'in_progress')
        # Even with the work described, only a site verification completes it.
        self.assignee_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {
            'implementation_evidence': 'Owner says it is fixed.',
        }, format='json')
        for client in (self.assignee_client, self.hse_client):
            response = self.transition(client, ca_id, 'implemented')
            self.assertEqual(response.status_code, 400)
            self.assertIn('site verification', response.json()['detail'])
        self.assertEqual(self.status_of(ca_id), CAStatus.IN_PROGRESS)

    def test_follow_up_owner_sees_the_action(self):
        ca_id = self.raise_external()
        self.assertIn(ca_id, result_ids(client_for(self.technician).get('/api/v1/corrective-actions/')))
        self.assertNotIn(ca_id, result_ids(client_for(self.bystander).get('/api/v1/corrective-actions/')))

    def test_only_follow_up_owner_or_hse_records_site_visit(self):
        ca_id = self.raise_external()
        self.assertEqual(self.visit(ca_id, 'corrected', client=self.assignee_client).status_code, 403)
        self.assertEqual(self.status_of(ca_id), CAStatus.OPEN)

    def test_uncorrected_visit_changes_nothing(self):
        ca_id = self.raise_external()
        response = self.visit(ca_id, 'not_corrected')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['status'], CAStatus.OPEN)

    def test_site_verification_then_hse_verification_then_closure(self):
        ca_id = self.raise_external()
        self.notify(ca_id)
        body = self.visit(ca_id, 'corrected').json()
        self.assertEqual(body['status'], CAStatus.IMPLEMENTED)
        self.assertEqual(body['completed_by']['id'], str(self.technician.id))
        self.assertEqual(self.transition(client_for(self.technician), ca_id, 'verified').status_code, 403)
        self.verify(ca_id)
        self.review(ca_id, 'fully_effective')
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 200)

    def test_hse_verification_needs_a_corrected_latest_visit(self):
        ca_id = self.raise_external()
        self.visit(ca_id, 'corrected')
        # A later visit finds the problem back: HSE cannot verify.
        CorrectiveAction.objects.filter(id=ca_id).update(status=CAStatus.IN_PROGRESS)
        self.visit(ca_id, 'not_corrected')
        CorrectiveAction.objects.filter(id=ca_id).update(status=CAStatus.IMPLEMENTED)
        self.assertEqual(self.transition(self.hse_client, ca_id, 'verified').status_code, 400)

    def test_internal_actions_have_no_external_records(self):
        ca_id = self.raise_ca()
        self.assertEqual(self.notify(ca_id, client=self.hse_client).status_code, 400)


class InvestigationClosureTests(ActionTrackerTestCase):

    def make_investigation(self):
        investigation = InvestigationService.create_investigation(
            data={'title': 'Hose failure', 'lead_investigator': self.hse}, created_by=self.hse,
        )
        Investigation.objects.filter(id=investigation.id).update(
            status=InvestigationStatus.RECOMMENDATIONS_ISSUED,
        )
        return investigation

    def close_action(self, ca_id):
        self.complete(ca_id)
        self.verify(ca_id)
        self.review(ca_id, 'fully_effective')
        self.assertEqual(self.transition(self.hse_client, ca_id, 'closed').status_code, 200)

    def test_last_action_closing_does_not_close_investigation(self):
        investigation = self.make_investigation()
        ca_id = self.raise_ca(source_type='investigation', source_investigation=str(investigation.id))
        before = Notification.objects.filter(user=self.hse, title__startswith='All actions closed').count()
        self.close_action(ca_id)
        investigation.refresh_from_db()
        self.assertEqual(investigation.status, InvestigationStatus.RECOMMENDATIONS_ISSUED)
        after = Notification.objects.filter(user=self.hse, title__startswith='All actions closed').count()
        self.assertEqual(after - before, 1)

    def test_investigation_close_needs_review_and_closed_actions(self):
        investigation = self.make_investigation()
        ca_id = self.raise_ca(source_type='investigation', source_investigation=str(investigation.id))
        url = f'/api/v1/investigations/{investigation.id}/transition/'
        self.hse_client.patch(f'/api/v1/investigations/{investigation.id}/',
                              {'closure_review': 'Causes addressed by the new hose standard.'}, format='json')
        self.assertEqual(self.hse_client.post(url, {'new_status': 'closed'}, format='json').status_code, 400)
        self.close_action(ca_id)
        response = self.hse_client.post(url, {'new_status': 'closed'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)

    def test_investigation_close_refused_without_review(self):
        investigation = self.make_investigation()
        response = self.hse_client.post(f'/api/v1/investigations/{investigation.id}/transition/',
                                        {'new_status': 'closed'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('closure review', response.json()['detail'])


class NotificationTests(ActionTrackerTestCase):

    def assigned_count(self, user):
        return Notification.objects.filter(user=user, notification_type='ca_assigned').count()

    def test_one_notification_per_assignment(self):
        ca_id = self.raise_ca()
        self.assertEqual(self.assigned_count(self.assignee), 1)
        for title in ('Edit one', 'Edit two'):
            self.hse_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {'title': title}, format='json')
        self.complete(ca_id)
        self.assertEqual(self.assigned_count(self.assignee), 1)
        self.hse_client.patch(f'/api/v1/corrective-actions/{ca_id}/',
                              {'assigned_to': str(self.bystander.id)}, format='json')
        self.assertEqual(self.assigned_count(self.bystander), 1)
        self.assertEqual(self.assigned_count(self.assignee), 1)

    def test_lead_investigator_notified_once(self):
        investigation = InvestigationService.create_investigation(
            data={'title': 'Slip', 'lead_investigator': self.assignee}, created_by=self.hse,
        )
        self.hse_client.patch(f'/api/v1/investigations/{investigation.id}/', {'scope': 'Yard'}, format='json')
        count = Notification.objects.filter(user=self.assignee, notification_type='investigation_assigned').count()
        self.assertEqual(count, 1)


class SourceLinkTests(ActionTrackerTestCase):

    def test_source_type_needs_its_link(self):
        response = self.raise_ca(expect=400, source_type='investigation')
        self.assertIn('source_investigation', response)

    def test_link_must_match_source_type(self):
        investigation = InvestigationService.create_investigation(
            data={'title': 'x', 'lead_investigator': self.hse}, created_by=self.hse,
        )
        response = self.raise_ca(expect=400, source_type='other', source_investigation=str(investigation.id))
        self.assertIn('source_investigation', response)

    def test_other_tenants_record_rejected(self):
        other = make_org('ca-other')
        other_hse = make_user(other, 'hse_manager', 'olive-other')
        audit = Audit.objects.create(organization=other, title='a', planned_date=date.today(), created_by=other_hse)
        finding = AuditFinding.objects.create(audit=audit, title='f', description='d')
        response = self.raise_ca(expect=400, source_type='audit', source_audit_finding=str(finding.id))
        self.assertIn('source_audit_finding', response)

    def test_audit_finding_action_goes_through_the_tracker(self):
        audit = Audit.objects.create(organization=self.org, title='a', planned_date=date.today(), created_by=self.hse)
        finding = AuditFinding.objects.create(audit=audit, title='Guard missing', description='d')
        response = self.hse_client.post(f'/api/v1/audits/{audit.id}/findings/{finding.id}/raise-ca/')
        self.assertEqual(response.status_code, 201, response.content)
        ca = CorrectiveAction.objects.get(id=response.json()['ca_id'])
        self.assertEqual(ca.source_audit_finding, finding)
        self.assertEqual(list(ca.status_history.values_list('to_status', flat=True)), [CAStatus.OPEN])
        detail = self.hse_client.get(f'/api/v1/corrective-actions/{ca.id}/').json()
        self.assertEqual(detail['source']['path'], f'/audits/{audit.id}')

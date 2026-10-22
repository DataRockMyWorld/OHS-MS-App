"""
Characterization tests for the existing corrective-action workflow, pinned
before the GPS shared action tracker replaces it (milestone 2).

The last test documents current behaviour the GPS requirements reject: closing
an investigation's last action auto-closes the investigation without any
investigation review. When milestone 2 changes that, update the test to the
new rule rather than deleting it.
"""
from datetime import date

from django.test import TestCase

from apps.core.testing import client_for, make_org, make_user
from apps.corrective_actions.constants import CAStatus
from apps.corrective_actions.models import CorrectiveAction
from apps.investigations.constants import InvestigationStatus
from apps.investigations.models import Investigation
from apps.investigations.services import InvestigationService


class CorrectiveActionWorkflowTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('ca-flow')
        cls.hse = make_user(cls.org, 'hse_manager', 'hana-ca')
        cls.assignee = make_user(cls.org, 'employee', 'eric-ca')

    def setUp(self):
        self.hse_client = client_for(self.hse)
        self.assignee_client = client_for(self.assignee)

    def raise_ca(self, **extra):
        response = self.hse_client.post('/api/v1/corrective-actions/', {
            'title': 'Replace worn hose', 'assigned_to': str(self.assignee.id),
            'planned_action': 'Replace and test.', **extra,
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()['id']

    def complete(self, ca_id):
        """Assignee records implementation; auto-advance moves the CA to implemented."""
        self.hse_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {'planned_action': 'Replace and test.'},
                              format='json')
        response = self.assignee_client.patch(f'/api/v1/corrective-actions/{ca_id}/', {
            'implementation_date': date.today().isoformat(),
            'implementation_evidence': 'Job card attached.',
        }, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def review(self, ca_id, rating, **extra):
        return self.hse_client.post(f'/api/v1/corrective-actions/{ca_id}/effectiveness-reviews/', {
            'review_date': date.today().isoformat(), 'rating': rating, **extra,
        }, format='json')

    def test_completion_does_not_close_the_action(self):
        ca_id = self.raise_ca()
        self.assertEqual(self.complete(ca_id)['status'], CAStatus.IMPLEMENTED)

    def test_cannot_close_without_fully_effective_review(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        response = self.hse_client.post(
            f'/api/v1/corrective-actions/{ca_id}/transition/', {'new_status': 'closed'}, format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(CorrectiveAction.objects.get(id=ca_id).status, CAStatus.IMPLEMENTED)

    def test_assignee_cannot_record_effectiveness_or_close(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        review = self.assignee_client.post(f'/api/v1/corrective-actions/{ca_id}/effectiveness-reviews/', {
            'review_date': date.today().isoformat(), 'rating': 'fully_effective',
        }, format='json')
        self.assertEqual(review.status_code, 403)
        close = self.assignee_client.post(
            f'/api/v1/corrective-actions/{ca_id}/transition/', {'new_status': 'closed'}, format='json',
        )
        self.assertEqual(close.status_code, 400)
        self.assertEqual(CorrectiveAction.objects.get(id=ca_id).status, CAStatus.IMPLEMENTED)

    def test_ineffective_review_returns_action_to_in_progress(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        response = self.review(ca_id, 'not_effective', next_review_date=date.today().isoformat())
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['status'], CAStatus.IN_PROGRESS)

    def test_every_transition_is_recorded_in_history(self):
        ca_id = self.raise_ca()
        self.complete(ca_id)
        self.review(ca_id, 'fully_effective')
        history = self.hse_client.get(f'/api/v1/corrective-actions/{ca_id}/history/').json()
        self.assertEqual(
            [row['to_status'] for row in history],
            [CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.IMPLEMENTED, CAStatus.CLOSED],
        )

    def test_current_behaviour_last_action_auto_closes_investigation(self):
        """Pinned current behaviour, to be replaced in milestone 2 (see module docstring)."""
        investigation = InvestigationService.create_investigation(
            data={'title': 'Hose failure', 'lead_investigator': self.hse}, created_by=self.hse,
        )
        Investigation.objects.filter(id=investigation.id).update(
            status=InvestigationStatus.RECOMMENDATIONS_ISSUED,
        )
        ca_id = self.raise_ca(source_type='investigation', source_investigation=str(investigation.id))
        self.complete(ca_id)
        self.review(ca_id, 'fully_effective')

        investigation.refresh_from_db()
        self.assertEqual(investigation.status, InvestigationStatus.CLOSED)

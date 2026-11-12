"""
Control of documented information (milestone 4), following GPS-HSP-750.
Synthetic data only.

Rules covered: permanent IDs by the HSP-750 patterns; Rev 0 is the first
approved issue; approval is recorded with evidence and the right authority
(or a delegation); the author is never the sole reviewer and approver; files
are fixed once approved; staff see only the current revision; superseded and
draft files are restricted; reviews move the review date; change requests,
controlled copies, external documents and records retention.
"""
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.models import JobRole, Notification
from apps.accounts.services import AccessService
from apps.core.testing import client_for, make_member, make_org
from apps.documents.models import Document, DocumentRevision, DistributionRecord, RecordFile
from apps.documents.services import (
    DocumentService, DocumentServiceError, RecordService, add_months, attention, revision_states,
)

TODAY = timezone.localdate()
API = '/api/v1'


def pdf(name='procedure.pdf', body=b'synthetic'):
    return SimpleUploadedFile(name, b'%PDF-1.4\n' + body, content_type='application/pdf')


class DocumentTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('doc-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-doc')
        cls.officer = make_member(cls.org, 'staff', 'otto-officer', extra=[Capability.DOCUMENTS_MAINTAIN])
        cls.tech = make_member(cls.org, 'staff', 'tom-doc')
        cls.manager = make_member(cls.org, 'management_observer', 'mo-doc')
        cls.viewer = make_member(cls.org, 'staff', 'vic-doc', extra=[Capability.REGISTERS_VIEW])
        cls.technician = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        AccessService.assign_job_role(user=cls.tech, job_role=cls.technician, effective_from=date(2026, 1, 1),
                                      assigned_by=None)
        DocumentService.update_settings(organization_id=cls.org.id, data={'id_prefix': 'gps'}, by=cls.hse)

    def register(self, number='GPS-HSP-750', category='system_procedure', by=None, **extra):
        data = {'doc_number': number, 'title': 'Control of Documented Information', 'category': category,
                'owner_role': 'HSE Manager', **extra}
        return DocumentService.create(organization_id=self.org.id, data=data, by=by or self.hse)

    def draft(self, document):
        return document.revisions.get(status__in=['draft', 'approved'])

    def approval(self, **overrides):
        data = {
            'technical_reviewer_name': 'Ops Reviewer', 'technical_reviewer_role': 'Operations Manager',
            'technical_reviewed_on': TODAY - timedelta(days=3), 'ohs_reviewed_on': TODAY - timedelta(days=2),
            'approver_name': 'Synthetic MD', 'approver_role': 'Managing Director', 'approved_on': TODAY - timedelta(days=1),
        }
        data.update(overrides)
        return data

    def approve(self, revision, evidence=True, **overrides):
        return DocumentService.record_approval(
            revision=revision, data=self.approval(**overrides),
            evidence=pdf('signed-approval-page.pdf') if evidence else None, by=self.hse,
        )

    def issue(self, document, effective=None, **release):
        """Upload, approve (just before it takes effect) and release the open revision."""
        effective = effective or TODAY
        revision = self.draft(document)
        if not revision.file:
            DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        if revision.revision_number > 0 and not revision.change_summary:
            DocumentService.update_revision(revision=revision, data={'change_summary': '§6 updated.'}, by=self.hse)
        signed = min(effective, TODAY)
        self.approve(revision, approver_role=document.approval_authority, approved_on=signed,
                     technical_reviewed_on=signed - timedelta(days=2), ohs_reviewed_on=signed - timedelta(days=1))
        return DocumentService.release(revision=revision, effective_date=effective, by=self.hse, **release)


class NumberingTests(DocumentTestCase):

    def suggest(self, **kwargs):
        return DocumentService.suggest_number(organization_id=self.org.id, **kwargs)

    def test_patterns_follow_hsp_750(self):
        self.assertEqual(self.suggest(category='system_procedure', clause='750')['suggestion'], 'GPS-HSP-750')
        self.assertIsNone(self.suggest(category='system_procedure', clause='75')['suggestion'])
        self.assertEqual(self.suggest(category='operational_sop')['suggestion'], 'GPS-OPS-SOP01')
        self.assertEqual(self.suggest(category='work_instruction')['suggestion'], 'GPS-OPS-WI01')
        self.assertEqual(self.suggest(category='functional_sop')['suggestion'], 'GPS-HSE-SOP01')
        self.assertIsNone(self.suggest(category='policy')['suggestion'])

    def test_sequences_and_forms_follow_their_parent(self):
        procedure = self.register()
        sop = self.register('GPS-OPS-SOP01', 'operational_sop')
        self.assertEqual(self.suggest(category='operational_sop')['suggestion'], 'GPS-OPS-SOP02')
        self.assertEqual(self.suggest(category='form', parent=procedure)['suggestion'], 'GPS-HSF-750-01')
        self.register('GPS-HSF-750-01', 'form', parent=procedure)
        self.assertEqual(self.suggest(category='form', parent=procedure)['suggestion'], 'GPS-HSF-750-02')
        self.assertEqual(self.suggest(category='form', parent=sop)['suggestion'], 'GPS-OPS-SOP01-F01')
        self.assertIn('already registered', self.suggest(category='system_procedure', clause='750')['note'])

    def test_no_prefix_means_ids_are_entered_by_hand(self):
        other = make_org('no-prefix')
        self.assertIsNone(DocumentService.suggest_number(organization_id=other.id, category='operational_sop')['suggestion'])

    def test_ids_are_unique_normalized_and_never_reused(self):
        document = self.register('gps-hsp-750')
        self.assertEqual(document.doc_number, 'GPS-HSP-750')
        self.assertEqual(self.draft(document).revision_number, 0)
        with self.assertRaisesMessage(DocumentServiceError, 'never reused'):
            self.register('GPS-HSP-750')
        with self.assertRaises(DocumentServiceError):
            self.register('GPS HSP/751')

    def test_type_defaults_the_approval_authority(self):
        self.assertEqual(self.register().approval_authority, 'Managing Director')
        self.assertEqual(self.register('GPS-OPS-WI01', 'work_instruction').approval_authority, 'Operations Manager')
        self.assertEqual(self.register('GPS-HSF-750-01', 'form').approval_authority, 'HSE Manager')
        with self.assertRaisesMessage(DocumentServiceError, 'approval authority'):
            self.register('GPS-HSE-SOP01', 'functional_sop')


class ApprovalTests(DocumentTestCase):

    def setUp(self):
        self.document = self.register()
        self.revision = self.draft(self.document)

    def test_only_real_pdfs_are_controlled_copies(self):
        fake = SimpleUploadedFile('x.pdf', b'not a pdf', content_type='application/pdf')
        with self.assertRaisesMessage(DocumentServiceError, 'not a valid PDF'):
            DocumentService.upload(revision=self.revision, kind='file', file=fake, by=self.hse)
        word = SimpleUploadedFile('x.docx', b'PK', content_type='application/octet-stream')
        with self.assertRaises(DocumentServiceError):
            DocumentService.upload(revision=self.revision, kind='file', file=word, by=self.hse)
        DocumentService.upload(revision=self.revision, kind='source', file=word, by=self.hse)

    def test_approval_needs_the_file_evidence_and_reviews(self):
        with self.assertRaisesMessage(DocumentServiceError, 'Upload the PDF'):
            self.approve(self.revision)
        DocumentService.upload(revision=self.revision, kind='file', file=pdf(), by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'approval evidence'):
            self.approve(self.revision, evidence=False)
        with self.assertRaisesMessage(DocumentServiceError, 'technical review'):
            self.approve(self.revision, technical_reviewer_name='')
        with self.assertRaisesMessage(DocumentServiceError, 'OHS review'):
            self.approve(self.revision, ohs_reviewed_on=None)
        with self.assertRaisesMessage(DocumentServiceError, 'future'):
            self.approve(self.revision, approved_on=TODAY + timedelta(days=1))
        approved = self.approve(self.revision)
        self.assertEqual(approved.status, 'approved')
        self.assertEqual(approved.ohs_reviewer, self.hse)

    def test_the_type_authority_approves_unless_delegated(self):
        DocumentService.upload(revision=self.revision, kind='file', file=pdf(), by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'Managing Director approves'):
            self.approve(self.revision, approver_role='Operations Manager')
        approved = self.approve(self.revision, approver_role='Operations Manager',
                                delegation_reference='MD delegation 2026-03, cross-functional SOPs')
        self.assertEqual(approved.status, 'approved')

    def test_author_may_not_be_sole_reviewer_and_approver(self):
        form = self.register('GPS-HSF-750-01', 'form', title='Document change request')
        revision = self.draft(form)
        me = self.hse.full_name
        DocumentService.update_revision(revision=revision, data={'author': self.hse, 'author_name': me}, by=self.hse)
        DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'sole reviewer and approver'):
            self.approve(revision, technical_reviewer_name=me.upper(), approver_name=f' {me} ', approver_role='HSE Manager')
        # The process owner confirming practical use is a second person.
        approved = self.approve(revision, technical_reviewer_name='Synthetic Warehouse Officer',
                                approver_name=me, approver_role='HSE Manager')
        self.assertEqual(approved.status, 'approved')

    def test_files_are_fixed_once_approved(self):
        DocumentService.upload(revision=self.revision, kind='file', file=pdf(), by=self.hse)
        self.approve(self.revision)
        with self.assertRaisesMessage(DocumentServiceError, 'fixed'):
            DocumentService.upload(revision=self.revision, kind='file', file=pdf(), by=self.hse)
        DocumentService.return_to_draft(revision=self.revision, reason='Wrong page attached', by=self.hse)
        self.revision.refresh_from_db()
        self.assertEqual(self.revision.status, 'draft')
        self.assertEqual(self.revision.approver_name, '')
        self.assertFalse(self.revision.approval_evidence)

    def test_revisions_need_a_change_summary_and_editorial_needs_a_delegation(self):
        self.issue(self.document)
        revision = DocumentService.start_revision(document=self.document, by=self.hse, change_type='editorial')
        self.assertEqual(revision.revision_number, 1)
        DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'changed sections'):
            self.approve(revision)
        DocumentService.update_revision(revision=revision, data={'change_summary': 'Typo in §4.'}, by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'delegation'):
            self.approve(revision)
        self.approve(revision, technical_reviewer_name='', technical_reviewed_on=None,
                     delegation_reference='HSE Manager editorial delegation')

    def test_external_documents_are_checked_not_approved(self):
        manual = self.register('MFR-PUMP-01', 'external', issuer='Synthetic Pumps Ltd', title='Pump manual')
        edition = self.draft(manual)
        with self.assertRaisesMessage(DocumentServiceError, 'checked, not approved'):
            self.approve(edition)
        with self.assertRaisesMessage(DocumentServiceError, 'edition'):
            DocumentService.release(revision=edition, effective_date=TODAY, by=self.hse)
        DocumentService.update_revision(revision=edition, by=self.hse, data={
            'edition': '2025', 'technical_reviewer_name': 'Senior Tech', 'technical_reviewed_on': TODAY,
        })
        with self.assertRaisesMessage(DocumentServiceError, 'link'):
            DocumentService.release(revision=edition, effective_date=TODAY, by=self.hse)
        DocumentService.upload(revision=edition, kind='file', file=pdf('manual.pdf'), by=self.hse)
        released = DocumentService.release(revision=edition, effective_date=TODAY, by=self.hse)
        self.assertEqual(revision_states(manual)[released.id].state, 'current')


class ReleaseTests(DocumentTestCase):

    def test_release_schedules_then_supersedes(self):
        document = self.register()
        rev0 = self.issue(document, effective=TODAY - timedelta(days=30))
        self.assertEqual(rev0.review_due, add_months(rev0.effective_date, 24))
        DocumentService.start_revision(document=document, by=self.hse)
        rev1 = self.issue(document, effective=TODAY + timedelta(days=5))
        states = revision_states(document)
        self.assertEqual((states[rev0.id].state, states[rev1.id].state), ('current', 'scheduled'))
        later = revision_states(document, today=TODAY + timedelta(days=5))
        self.assertEqual((later[rev0.id].state, later[rev1.id].state), ('superseded', 'current'))
        self.assertEqual(later[rev0.id].superseded_on, TODAY + timedelta(days=5))

    def test_effective_date_rules(self):
        document = self.register()
        revision = self.draft(document)
        DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'Record the approval'):
            DocumentService.release(revision=revision, effective_date=TODAY, by=self.hse)
        self.approve(revision)
        with self.assertRaisesMessage(DocumentServiceError, 'before the approval date'):
            DocumentService.release(revision=revision, effective_date=TODAY - timedelta(days=10), by=self.hse)
        DocumentService.release(revision=revision, effective_date=TODAY + timedelta(days=10), by=self.hse)
        DocumentService.start_revision(document=document, by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'takes effect on'):
            self.issue(document, effective=TODAY + timedelta(days=2))

    def test_release_notifies_the_audience_and_records_distribution(self):
        everyone = self.register()
        self.issue(everyone)
        notified = set(Notification.objects.filter(title='New document issued').values_list('user_id', flat=True))
        self.assertTrue({self.tech.id, self.manager.id, self.hse.id} <= notified)
        self.assertEqual(DistributionRecord.objects.filter(revision__document=everyone).count(), len(notified))

        Notification.objects.all().delete()
        technicians = self.register('GPS-OPS-WI01', 'work_instruction', audience_all=False,
                                    audience_job_roles=[self.technician])
        self.issue(technicians)
        notified = set(Notification.objects.values_list('user_id', flat=True))
        self.assertEqual(notified, {self.tech.id})

    def test_editorial_releases_do_not_notify(self):
        document = self.register()
        self.issue(document)
        Notification.objects.all().delete()
        revision = DocumentService.start_revision(document=document, by=self.hse, change_type='editorial',
                                                  change_summary='Typo.')
        DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        self.approve(revision, delegation_reference='Editorial delegation')
        DocumentService.release(revision=revision, effective_date=TODAY, by=self.hse)
        self.assertFalse(Notification.objects.exists())

    def test_temporary_instructions_expire(self):
        document = self.register('GPS-TI-01', 'temporary_instruction', approval_authority='Operations Manager')
        revision = self.draft(document)
        DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        self.approve(revision, approver_role='Operations Manager', technical_reviewer_name='', ohs_reviewed_on=None)
        with self.assertRaisesMessage(DocumentServiceError, 'validity period'):
            DocumentService.release(revision=revision, effective_date=TODAY, by=self.hse)
        DocumentService.release(revision=revision, effective_date=TODAY, valid_until=TODAY + timedelta(days=7),
                                by=self.hse)
        self.assertEqual(revision_states(document)[revision.id].state, 'current')
        self.assertEqual(revision_states(document, today=TODAY + timedelta(days=8))[revision.id].state, 'expired')

    def test_id_and_title_stay_fixed_once_issued(self):
        document = self.register()
        DocumentService.update(document=document, data={'title': 'Renamed before issue'}, by=self.hse)
        self.issue(document)
        with self.assertRaisesMessage(DocumentServiceError, 'stay the same'):
            DocumentService.update(document=document, data={'title': 'Renamed after issue'}, by=self.hse)
        DocumentService.update(document=document, data={'master_location': 'HSE SharePoint / Masters'}, by=self.hse)

    def test_withdrawal_cancels_preparation_and_notifies(self):
        document = self.register()
        self.issue(document)
        DocumentService.start_revision(document=document, by=self.hse)
        Notification.objects.all().delete()
        DocumentService.withdraw(document=document, reason='Replaced by GPS-HSP-751', by=self.hse)
        self.assertFalse(document.revisions.filter(status__in=['draft', 'approved']).exists())
        self.assertTrue(Notification.objects.filter(user=self.tech, title='Document withdrawn').exists())
        self.assertNotIn('current', {i.state for i in revision_states(Document.objects.get(pk=document.pk)).values()})


class AccessTests(DocumentTestCase):
    """What each member can see and do through the API."""

    def setUp(self):
        self.document = self.register()
        self.rev0 = self.issue(self.document, effective=TODAY - timedelta(days=10))
        DocumentService.start_revision(document=self.document, by=self.hse)
        self.rev1 = self.issue(self.document, effective=TODAY)
        self.draft_only = self.register('GPS-HSP-610', title='Not issued yet')

    def file_url(self, revision, kind='file'):
        return f'{API}/document-revisions/{revision.id}/file/?kind={kind}'

    def test_staff_library_shows_only_documents_in_effect(self):
        rows = client_for(self.tech).get(f'{API}/documents/').json()
        self.assertEqual([r['doc_number'] for r in rows], ['GPS-HSP-750'])
        self.assertEqual(rows[0]['current']['revision_number'], 1)
        self.assertIsNone(rows[0]['pending'])
        self.assertEqual(client_for(self.tech).get(f'{API}/documents/{self.draft_only.id}/').status_code, 404)

    def test_staff_get_the_current_file_only(self):
        client = client_for(self.tech)
        response = client.get(self.file_url(self.rev1))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content)[:5], b'%PDF-')
        self.assertIn('GPS-HSP-750 Rev 1.pdf', response['Content-Disposition'])
        self.assertEqual(client.get(self.file_url(self.rev0)).status_code, 404)  # superseded: restricted
        self.assertEqual(client.get(self.file_url(self.rev1, 'evidence')).status_code, 404)
        detail = client.get(f'{API}/documents/{self.document.id}/').json()
        self.assertEqual([r['revision_number'] for r in detail['revisions']], [1])
        self.assertNotIn('approval_evidence_name', detail['revisions'][0])
        self.assertIsNone(detail['history'])

    def test_register_viewers_see_history_but_not_restricted_files(self):
        client = client_for(self.viewer)
        numbers = {r['doc_number'] for r in client.get(f'{API}/documents/').json()}
        self.assertEqual(numbers, {'GPS-HSP-750', 'GPS-HSP-610'})
        detail = client.get(f'{API}/documents/{self.document.id}/').json()
        self.assertEqual([r['state'] for r in detail['revisions']], ['current', 'superseded'])
        self.assertEqual(client.get(self.file_url(self.rev0)).status_code, 404)

    def test_controllers_see_everything(self):
        client = client_for(self.hse)
        self.assertEqual(client.get(self.file_url(self.rev0)).status_code, 200)
        self.assertEqual(client.get(self.file_url(self.rev1, 'evidence')).status_code, 200)
        self.assertTrue(client.get(f'{API}/documents/{self.document.id}/').json()['history'])

    def test_hse_officer_maintains_but_does_not_approve_or_release(self):
        client = client_for(self.officer)
        created = client.post(f'{API}/documents/', {
            'doc_number': 'GPS-OPS-SOP01', 'title': 'Site arrival and pre-work', 'category': 'operational_sop',
            'owner_role': 'Operations Manager',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.content)
        revision = created.json()['revisions'][0]
        upload = client.post(f"{API}/document-revisions/{revision['id']}/upload/", {'kind': 'file', 'file': pdf()},
                             format='multipart')
        self.assertEqual(upload.status_code, 200, upload.content)
        approval = client.post(f"{API}/document-revisions/{revision['id']}/record-approval/", {
            **{k: str(v) for k, v in self.approval(approver_role='Operations Manager').items()}, 'evidence': pdf(),
        }, format='multipart')
        self.assertEqual(approval.status_code, 403)
        self.assertEqual(client.get(self.file_url(self.rev0)).status_code, 200)

    def test_staff_cannot_maintain_the_register(self):
        client = client_for(self.tech)
        self.assertEqual(client.post(f'{API}/documents/', {'doc_number': 'X-1'}, format='json').status_code, 403)
        self.assertEqual(client.post(f'{API}/documents/{self.document.id}/withdraw/', {'reason': 'x'},
                                     format='json').status_code, 403)
        self.assertEqual(client.post(f'{API}/document-revisions/{self.rev1.id}/cancel/', {'reason': 'x'},
                                     format='json').status_code, 403)
        self.assertEqual(client.get(f'{API}/documents/attention/').status_code, 403)

    def test_other_organizations_cannot_reach_files(self):
        outsider = make_member(make_org('doc-other'), 'hse_manager', 'olga-other')
        self.assertEqual(client_for(outsider).get(self.file_url(self.rev1)).status_code, 404)
        response = client_for(outsider).post(f'{API}/documents/', {
            'doc_number': 'O-HSF-750-01', 'title': 'Form', 'category': 'form', 'owner_role': 'HSE',
            'parent': str(self.document.id),
        }, format='json')
        self.assertEqual(response.status_code, 400)


class ReviewAndChangeTests(DocumentTestCase):

    def test_no_change_review_moves_the_review_date(self):
        document = self.register()
        revision = self.issue(document, effective=TODAY - timedelta(days=720))
        self.assertEqual(attention(self.org.id)['reviews_due'], 1)
        review = DocumentService.record_review(document=document, by=self.hse, data={
            'reviewed_on': TODAY, 'reviewer_name': 'Process owner', 'trigger': 'periodic', 'outcome': 'no_change',
        })
        revision.refresh_from_db()
        self.assertEqual(revision.review_due, review.next_review_due)
        self.assertGreater(revision.review_due, TODAY + timedelta(days=700))
        self.assertEqual(attention(self.org.id)['reviews_due'], 0)

    def test_change_request_flow(self):
        document = self.register()
        self.issue(document)
        client = client_for(self.tech)
        response = client.post(f'{API}/document-change-requests/', {
            'document': str(document.id), 'description': 'Add tank-top permit step.',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        dcr = response.json()
        self.assertTrue(Notification.objects.filter(user=self.hse, title='Document change request').exists())
        other = make_member(self.org, 'staff', 'sia-staff')
        self.assertEqual(client_for(other).get(f"{API}/document-change-requests/{dcr['id']}/").status_code, 404)
        self.assertEqual(client.post(f"{API}/document-change-requests/{dcr['id']}/accept/").status_code, 403)

        accepted = client_for(self.hse).post(f"{API}/document-change-requests/{dcr['id']}/accept/")
        self.assertEqual(accepted.json()['status'], 'accepted')
        draft = self.draft(document)
        self.assertEqual((draft.revision_number, draft.change_request_id is not None), (1, True))
        self.issue(document)
        self.assertEqual(client.get(f"{API}/document-change-requests/{dcr['id']}/").json()['status'], 'implemented')
        self.assertTrue(Notification.objects.filter(user=self.tech, title__contains='implemented').exists())

    def test_new_document_requests_are_accepted_by_registering(self):
        dcr = client_for(self.tech).post(f'{API}/document-change-requests/', {
            'proposed_title': 'Working at height', 'proposed_category': 'work_instruction',
            'description': 'We need a ladder WI.',
        }, format='json').json()
        refused = client_for(self.hse).post(f"{API}/document-change-requests/{dcr['id']}/accept/")
        self.assertEqual(refused.status_code, 400)
        created = client_for(self.hse).post(f'{API}/documents/', {
            'doc_number': 'GPS-OPS-WI01', 'title': 'Working at height', 'category': 'work_instruction',
            'owner_role': 'Operations Manager', 'change_request': dcr['id'],
        }, format='json')
        self.assertEqual(created.status_code, 201, created.content)
        status = client_for(self.tech).get(f"{API}/document-change-requests/{dcr['id']}/").json()
        self.assertEqual((status['status'], status['document']['doc_number']), ('accepted', 'GPS-OPS-WI01'))

    def test_decline_needs_a_reason(self):
        dcr = client_for(self.tech).post(f'{API}/document-change-requests/', {
            'proposed_title': 'x', 'description': 'y'}, format='json').json()
        url = f"{API}/document-change-requests/{dcr['id']}/decline/"
        self.assertEqual(client_for(self.hse).post(url, {'reason': ''}, format='json').status_code, 400)
        self.assertEqual(client_for(self.hse).post(url, {'reason': 'Covered by HSP-750'}, format='json').json()['status'],
                         'declined')

    def test_controlled_copies_must_be_replaced_after_a_revision(self):
        document = self.register()
        rev0 = self.issue(document)
        with self.assertRaisesMessage(DocumentServiceError, 'replaced'):
            DocumentService.issue_copy(document=document, by=self.hse, data={
                'revision': rev0, 'medium': 'printed', 'holder_name': 'Van 2 crew', 'issued_on': TODAY,
                'replacement_arrangement': '',
            })
        copy = DocumentService.issue_copy(document=document, by=self.hse, data={
            'revision': rev0, 'medium': 'printed', 'holder_name': 'Van 2 crew', 'issued_on': TODAY,
            'replacement_arrangement': 'HSE Officer swaps at next site visit',
        })
        self.assertEqual(copy.copy_number, 1)
        self.assertEqual(attention(self.org.id)['copies_to_replace'], 0)
        DocumentService.start_revision(document=document, by=self.hse)
        self.issue(document)
        self.assertEqual(attention(self.org.id)['copies_to_replace'], 1)
        DocumentService.withdraw_copy(copy=copy, note='Replaced with Rev 1', by=self.officer)
        self.assertEqual(attention(self.org.id)['copies_to_replace'], 0)


class RecordTests(DocumentTestCase):

    def setUp(self):
        self.permits = RecordService.save_class(organization_id=self.org.id, by=self.hse, data={
            'name': 'Permits to work', 'owner_role': 'Operations Manager', 'storage_location': 'GPS OHS app',
            'retention_months': 60, 'retention_rule': '5 years after the work', 'disposal_method': 'Secure deletion',
        })

    def file_record(self, record_date=TODAY):
        return RecordService.create(organization_id=self.org.id, by=self.officer, file=pdf('permit.pdf'), data={
            'record_class': self.permits, 'title': 'Hot work permit, Station A', 'record_date': record_date,
            'responsible_name': 'Synthetic Supervisor', 'job_reference': 'Job 4411 / Dispenser 3',
        })

    def test_retention_and_correction_keep_the_original(self):
        record = self.file_record()
        self.assertEqual(record.retain_until, add_months(TODAY, 60))
        original = record.files.get()
        corrected = RecordService.correct(record=record, corrects=original, file=pdf('permit-v2.pdf'),
                                          note='Missing signature added', by=self.officer)
        self.assertEqual(record.files.count(), 2)
        self.assertEqual(corrected.corrects, original)
        self.assertTrue(RecordFile.objects.get(pk=original.pk).file)

    def test_disposal_only_after_retention_with_authorization(self):
        current = self.file_record()
        with self.assertRaisesMessage(DocumentServiceError, 'Keep this record until'):
            RecordService.dispose(record=current, authorized_by='Ops Manager', note='', by=self.hse)
        old = self.file_record(record_date=TODAY - timedelta(days=5 * 366 + 2))
        self.assertEqual(attention(self.org.id)['records_due_disposal'], 1)
        with self.assertRaisesMessage(DocumentServiceError, 'authorization'):
            RecordService.dispose(record=old, authorized_by='', note='', by=self.hse)
        stored = old.files.get()
        path = stored.file.name
        RecordService.dispose(record=old, authorized_by='Ops Manager (email 3 Nov)', note='', by=self.hse)
        stored.refresh_from_db()
        self.assertFalse(stored.file)
        self.assertFalse(stored.file.storage.exists(path))
        self.assertEqual(stored.sha256, RecordFile.objects.get(pk=stored.pk).sha256)  # the log keeps the fingerprint
        with self.assertRaises(DocumentServiceError):
            RecordService.dispose(record=old, authorized_by='x', note='', by=self.hse)

    def test_records_are_limited_to_members_who_see_all_records(self):
        record = self.file_record()
        self.assertEqual(client_for(self.tech).get(f'{API}/records/').status_code, 403)
        self.assertEqual(client_for(self.manager).get(f'{API}/records/{record.id}/').status_code, 403)
        file_id = record.files.get().id
        self.assertEqual(client_for(self.hse).get(f'{API}/records/{record.id}/files/{file_id}/').status_code, 200)
        self.assertEqual(client_for(self.tech).post(f'{API}/record-classes/', {}, format='json').status_code, 403)

"""
Legal and other requirements register (GPS-HSP-613), milestone 10. Synthetic
data only; the workbook is built here in the GPS Rebuilt Rev00 layout.

Rules covered: the workbook imports as it is (sources, obligations, other
requirements, renewals, decisions; actions become tracked actions once);
re-import and export round-trip unchanged; a status label without date and
evidence is not carried forward; compliance only by evaluation with evidence
and a validated applicable obligation; gaps need the finding; history is kept;
applicability reasons; IDs never reused; renewal alerts as the workbook's
formula; word search; the AI assistant (off without a key, proposals only,
accepted through the services, never a compliance result); access.
"""
import io
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.accounts.capabilities import Capability
from apps.context import importer
from apps.context.models import ContextEvent
from apps.context.services import ContextServiceError
from apps.core.testing import client_for, make_member, make_org
from apps.corrective_actions.models import CorrectiveAction
from apps.legal import ai, exporter
from apps.legal.models import AiRequest, Evaluation, LegalSource, Renewal, Requirement
from apps.legal.services import (
    attention, delete_requirement, parse_refs, record_evaluation, renewal_status, save_renewal, save_requirement,
    save_source,
)

TODAY = timezone.localdate()
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
API = '/api/v1/legal'

LEGAL_HEADERS = ['Obligation ID', 'Instrument ID', 'Theme', 'Exact section / clause',
                 'GPS-facing obligation / assessment question', 'Trigger / scope condition', 'Site / operation',
                 'Accountable owner', 'Supporting function(s)', 'Initial applicability proposal',
                 'Validated applicability', 'Applicability justification / legal interpretation', 'Required evidence',
                 'Evaluation cadence', 'Regulator / authority', 'Evidence reference', 'Compliance status',
                 'Last assessed', 'Next review / due', 'Gap / corrective action ID', 'Risk / priority',
                 'Evidence verified by', 'Source URL', 'Legal validation / caution']
SOURCE_HEADERS = ['Source ID', 'Legislation / instrument', 'Citation', 'Topic', 'Source status',
                  'Research / applicability note', 'Legacy location', 'Public source URL', 'Verification']
OTHER_HEADERS = ['Other Req ID', 'Source / party', 'Source type', 'Requirement / expected practice', 'Applies when',
                 'Applicable functions', 'Accountable owner', 'Required evidence', 'Document / clause version',
                 'Applicability status', 'Compliance status', 'Last assessed', 'Next review', 'Action ID',
                 'Source link / record location']
RENEWAL_HEADERS = ['Renewal ID', 'Obligation / other ID', 'Document / approval type',
                   'GPS legal holder / responsible party', 'Asset / premises / vehicle', 'Required?',
                   'Certificate / licence no.', 'Issue date', 'Expiry date', 'Internal review by', 'Accountable owner',
                   'Latest evidence location', 'Days to expiry', 'Status / alert', 'Action ID', 'Notes / applicability']
ACTION_HEADERS = ['Action ID', 'Related legal/other ID', 'Source finding / gap', 'Required action', 'Owner',
                  'Priority', 'Date raised', 'Due date', 'Status', 'Implementation evidence',
                  'Effectiveness verified?', 'Verifier', 'Closed date', 'Escalation / comments']
DECISION_HEADERS = ['Decision ID', 'Obligation IDs', 'Question / trigger', 'Evidence or legal opinion required',
                    'Proposed classification', 'Validated outcome', 'Responsible reviewer', 'Decision date',
                    'Reference / evidence', 'Change impact / follow-up']


def obligation(ref, law, theme, status='Not assessed', last=None, applicability='To validate', reason=''):
    return [ref, law, theme, 'Verify section', f'Synthetic duty about {theme.lower()}', 'Employees', 'All sites',
            'HR', 'HSE', 'Direct', applicability, reason, 'Records', 'Annual', 'Inspectorate', '', status, last, None,
            '', 'To prioritise', '', 'https://example.test/act', 'Confirm clause']


def legal_workbook(legal=None, actions=None) -> bytes:
    wb = Workbook()
    dash = wb.active
    dash.title = '01 DASHBOARD'
    dash['A1'] = 'LEGAL AND OTHER REQUIREMENTS  |  GPS COMPLIANCE DASHBOARD'
    sheets = {
        '03 COMPLIANCE REGISTER': (LEGAL_HEADERS, legal if legal is not None else [
            obligation('GPS-LR-001', 'LAW01', 'Worker safety'),
            obligation('GPS-LR-002', 'LAW02', 'Fire certification', applicability='Conditional',
                       reason='Only premises GPS occupies'),
        ]),
        '04 LEGAL SOURCES': (SOURCE_HEADERS, [
            ['LAW01', 'Synthetic Labour Act', 'Act 1', 'Employment', 'Current', 'Note', '', 'https://example.test/1',
             'Reviewed'],
            ['LAW02', 'Synthetic Fire Regulations', 'L.I. 2', 'Fire', 'Current', 'Note', '', '', 'Verify'],
        ]),
        '05 OTHER REQUIREMENTS': (OTHER_HEADERS, [
            ['OR-001', 'Synthetic Client', 'Client HSE', 'Complete the daily prevention plan', 'Client sites',
             'Operations', 'Operations', 'Plan', 'Edition to confirm', 'Direct', 'Not assessed', None, None, '',
             'Client copy'],
        ]),
        '06 RENEWALS & PERMITS': (RENEWAL_HEADERS, [
            ['REN-001', 'GPS-LR-002', 'Fire certificate', 'Verify occupier', 'Head office', 'To validate', '', None,
             None, None, 'Administration', '', '=IF(I5="","",I5-TODAY())', '=IF(F5="","NOT ASSESSED","x")', '', ''],
        ]),
        '07 ACTIONS & GAPS': (ACTION_HEADERS, actions if actions is not None else [
            ['ACT-LEG-001', 'LAW02 / GPS-LR-002', 'Fire certificate not evidenced', 'Confirm fire certificates',
             'Administration', 'High', None, None, 'Open', '', 'No', '', None, 'Add renewals'],
        ]),
        '08 APPLICABILITY REVIEW': (DECISION_HEADERS, [
            ['APR-001', 'GPS-LR-001 to GPS-LR-002', 'Which premises need certificates?', 'Addresses', '', '',
             'HSE', None, '', 'Expiry tracker'],
        ]),
    }
    for title, (headers, rows) in sheets.items():
        ws = wb.create_sheet(title)
        if title != '04 LEGAL SOURCES':
            ws['A1'] = title
            ws['A2'] = 'Proposed GPS-HSF-615-01 • Draft, for validation'
        for i, h in enumerate(headers, start=1):
            ws.cell(row=4, column=i, value=h)
        for r, values in enumerate(rows, start=5):
            for i, v in enumerate(values, start=1):
                ws.cell(row=r, column=i, value=v)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


class LegalTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('legal-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-legal')
        cls.viewer = make_member(cls.org, 'staff', 'vic-legal', extra=[Capability.REGISTERS_VIEW])
        cls.staff = make_member(cls.org, 'staff', 'sam-legal')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-legal')

    def upload(self, content, name='GPS_Legal_Register_Rev00.xlsx'):
        return importer.upload(organization_id=self.org.id, by=self.hse,
                               file=SimpleUploadedFile(name, content, content_type=XLSX))

    def load(self, content=None):
        return importer.apply(self.upload(content or legal_workbook()), by=self.hse)

    def source(self, code='LAW09'):
        existing = LegalSource.objects.filter(organization=self.org, code=code, is_deleted=False).first()
        return existing or save_source(organization_id=self.org.id, by=self.hse,
                                       data={'code': code, 'title': f'Synthetic Act {code}'})

    def req(self, **data):
        return save_requirement(organization_id=self.org.id, by=self.hse,
                                data={'source': self.source(), 'requirement': 'Synthetic duty', **data})

    def evaluate(self, r, **data):
        return record_evaluation(requirement=r, by=self.hse, data={'evaluated_on': TODAY, **data})


class ImportTests(LegalTestCase):

    def test_reads_the_gps_workbook(self):
        batch = self.upload(legal_workbook())
        self.assertEqual((batch.register, batch.document_number, batch.revision), ('legal', 'GPS-HSF-615-01', '00'))
        self.assertEqual(batch.preview['counts'], {'new': 8, 'changed': 0, 'unchanged': 0, 'error': 0})
        self.assertNotIn('01 DASHBOARD', batch.preview['sheets'])
        importer.apply(batch, by=self.hse)
        lr2 = Requirement.objects.get(organization=self.org, ref='GPS-LR-002')
        self.assertEqual((lr2.source.code, lr2.applicability, lr2.proposed_applicability, lr2.status),
                         ('LAW02', 'conditional', 'direct', 'not_assessed'))
        self.assertEqual(Requirement.objects.get(organization=self.org, ref='OR-001').kind, 'other')
        self.assertEqual(Renewal.objects.get(organization=self.org, ref='REN-001').requirement, lr2)
        decision = self.org.legal_decisions.get(ref='APR-001')
        self.assertEqual(sorted(decision.requirements.values_list('ref', flat=True)), ['GPS-LR-001', 'GPS-LR-002'])
        # The workbook action is now a tracked action linked to its obligation.
        action = CorrectiveAction.objects.get(organization=self.org, source_reference='ACT-LEG-001')
        self.assertEqual((action.source_legal_review, action.priority, action.status), (lr2, 'high', 'open'))

    def test_re_import_and_export_round_trip_unchanged(self):
        self.load()
        again = self.upload(legal_workbook())
        self.assertEqual(again.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': 8, 'error': 0})
        importer.discard(again, by=self.hse)
        content, _ = exporter.export(organization=self.org, by=self.hse)
        back = self.upload(content, name='export.xlsx')
        self.assertEqual(back.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': 8, 'error': 0})
        self.assertEqual(CorrectiveAction.objects.filter(organization=self.org).count(), 1)  # actions not duplicated

    def test_export_keeps_the_workbook_colours_and_formulas(self):
        self.load()
        wb = load_workbook(io.BytesIO(exporter.export(organization=self.org, by=self.hse)[0]))
        reg = wb['03 COMPLIANCE REGISTER']
        fills = {rule.formula[0]: rule.dxf.fill.fgColor.rgb[-6:] for cf in reg.conditional_formatting for rule in cf.rules}
        self.assertEqual(fills['$Q5="Compliant"'], 'DDF1E3')
        self.assertEqual(fills['$Q5="Not assessed"'], 'FFF2CC')
        self.assertEqual(wb['06 RENEWALS & PERMITS']['M5'].value, '=IF(I5="","",I5-TODAY())')
        self.assertTrue(wb['01 DASHBOARD']['D5'].value.startswith('=COUNTIF('))

    def test_a_status_label_alone_is_not_carried_forward(self):
        self.load(legal_workbook(legal=[obligation('GPS-LR-001', 'LAW01', 'Worker safety', status='Compliant')]))
        r = Requirement.objects.get(organization=self.org, ref='GPS-LR-001')
        self.assertEqual(r.status, 'not_assessed')
        self.assertFalse(Evaluation.objects.filter(requirement=r).exists())

    def test_a_dated_status_with_evidence_becomes_an_evaluation(self):
        row = obligation('GPS-LR-001', 'LAW01', 'Worker safety', status='Noncompliant', last=TODAY - timedelta(days=3),
                         applicability='Direct')
        row[15] = 'Inspection report IR-7'
        batch = self.load(legal_workbook(legal=[row]))
        r = Requirement.objects.get(organization=self.org, ref='GPS-LR-001')
        self.assertEqual((r.status, r.last_assessed, r.evidence_reference),
                         ('non_compliant', TODAY - timedelta(days=3), 'Inspection report IR-7'))
        self.assertTrue(Evaluation.objects.get(requirement=r).from_import)
        self.assertEqual(next(x for x in batch.result['rows'] if x['ref'] == 'GPS-LR-001')['status'], 'new')
        # The file now saying "Not assessed" does not undo the evaluation.
        self.load(legal_workbook(legal=[obligation('GPS-LR-001', 'LAW01', 'Worker safety', applicability='Direct')]))
        r.refresh_from_db()
        self.assertEqual(r.status, 'non_compliant')

    def test_unknown_instrument_is_a_row_error(self):
        batch = self.upload(legal_workbook(legal=[obligation('GPS-LR-001', 'LAW99', 'Worker safety')]))
        row = next(x for x in batch.preview['rows'] if x['ref'] == 'GPS-LR-001')
        self.assertEqual(row['status'], 'error')
        self.assertIn('LAW99', row['messages'][0])


class EvaluationTests(LegalTestCase):

    def test_compliant_needs_validated_applicability_and_evidence(self):
        r = self.req()
        with self.assertRaisesMessage(ContextServiceError, 'Validate the applicability'):
            self.evaluate(r, status='compliant', evidence_examined='Records')
        r = save_requirement(organization_id=self.org.id, by=self.hse, requirement=r, data={'applicability': 'direct'})
        with self.assertRaisesMessage(ContextServiceError, 'never treated as compliant'):
            self.evaluate(r, status='compliant')
        self.evaluate(r, status='compliant', evidence_examined='Signed registers, 3 of 3 sites')
        r.refresh_from_db()
        self.assertEqual((r.status, r.last_assessed, r.review_due), ('compliant', TODAY, TODAY + timedelta(days=182)))

    def test_gap_needs_finding_and_na_needs_the_decision(self):
        r = self.req()
        with self.assertRaisesMessage(ContextServiceError, 'Describe the gap'):
            self.evaluate(r, status='non_compliant')
        with self.assertRaisesMessage(ContextServiceError, 'applicability decision'):
            self.evaluate(r, status='not_applicable')
        with self.assertRaisesMessage(ContextServiceError, 'future'):
            self.evaluate(r, status='non_compliant', finding='x', evaluated_on=TODAY + timedelta(days=1))

    def test_history_is_kept_and_an_older_result_does_not_replace_the_latest(self):
        r = self.req(applicability='direct')
        self.evaluate(r, status='non_compliant', finding='No register at Kumasi')
        self.evaluate(r, status='compliant', evidence_examined='Register', evaluated_on=TODAY - timedelta(days=30))
        r.refresh_from_db()
        self.assertEqual(r.status, 'non_compliant')
        self.assertEqual(list(r.evaluations.values_list('status', flat=True)), ['non_compliant', 'compliant'])
        self.assertTrue(ContextEvent.objects.filter(entry_id=r.pk, kind='evaluated').exists())
        self.assertEqual(attention(self.org.id)['gaps'], 1)

    def test_conditional_and_not_applicable_need_the_reason(self):
        with self.assertRaisesMessage(ContextServiceError, 'Record why'):
            self.req(applicability='conditional')
        r = self.req(applicability='not_applicable', applicability_reason='GPS operates no pressure vessels')
        self.evaluate(r, status='not_applicable')
        self.assertEqual(attention(self.org.id)['not_assessed'], 0)

    def test_ids_are_never_reused(self):
        first = self.req()
        self.assertEqual(first.ref, 'GPS-LR-001')
        delete_requirement(first, by=self.hse)
        self.assertEqual(self.req().ref, 'GPS-LR-002')
        other = save_requirement(organization_id=self.org.id, by=self.hse,
                                 data={'kind': 'other', 'party': 'Client', 'requirement': 'Daily plan'})
        self.assertEqual(other.ref, 'OR-001')
        with self.assertRaisesMessage(ContextServiceError, 'Name the source or party'):
            save_requirement(organization_id=self.org.id, by=self.hse, data={'kind': 'other', 'requirement': 'x'})


class RenewalAndSearchTests(LegalTestCase):

    def test_renewal_alerts_follow_the_workbook_formula(self):
        def status(**data):
            r = save_renewal(organization_id=self.org.id, by=self.hse,
                             data={'document_type': 'Roadworthiness', 'required': 'Yes', **data})
            return renewal_status(r, TODAY)[1]
        self.assertEqual(status(required=''), 'NOT ASSESSED')
        self.assertEqual(status(), 'DATE MISSING')
        self.assertEqual(status(expiry_date=TODAY - timedelta(days=1)), 'EXPIRED')
        self.assertEqual(status(expiry_date=TODAY + timedelta(days=30)), 'DUE ≤30 DAYS')
        self.assertEqual(status(expiry_date=TODAY + timedelta(days=45)), 'DUE ≤60 DAYS')
        self.assertEqual(status(expiry_date=TODAY + timedelta(days=61)), 'CURRENT')
        self.assertEqual(attention(self.org.id)['renewals_expired'], 1)

    def test_word_search_and_filters(self):
        self.req(theme='Fire certification', sites='Kumasi')
        self.req(theme='Fire prevention', sites='Accra')
        res = client_for(self.viewer).get(f'{API}/requirements/', {'q': 'fire kumasi'})
        self.assertEqual([r['theme'] for r in res.json()], ['Fire certification'])
        res = client_for(self.viewer).get(f'{API}/requirements/', {'q': 'synthetic act law09'})
        self.assertEqual(len(res.json()), 2)  # finds through the instrument too

    def test_parse_refs(self):
        self.assertEqual(parse_refs('GPS-LR-029 to GPS-LR-032'), ['GPS-LR-029', 'GPS-LR-030', 'GPS-LR-031', 'GPS-LR-032'])
        self.assertEqual(parse_refs('LAW17 / GPS-LR-029, OR-002'), ['GPS-LR-029', 'OR-002'])


def fake_response(payload: dict):
    return SimpleNamespace(stop_reason='end_turn', model='claude-opus-5-5', _request_id='req_test',
                           content=[SimpleNamespace(type='text', text=json.dumps(payload))])


@override_settings(ANTHROPIC_API_KEY='test-key')
class AiTests(LegalTestCase):

    def run_ai(self, user, kind, prompt, payload, source_note='Gazette, 1 Nov'):
        with mock.patch('apps.legal.ai.anthropic.Anthropic') as client, self.captureOnCommitCallbacks(execute=True):
            client.return_value.beta.messages.create.return_value = fake_response(payload)
            res = client_for(user).post(f'{API}/ai/', {'kind': kind, 'prompt': prompt, 'source_note': source_note},
                                        format='json')
        self.assertEqual(res.status_code, 202, res.content)
        return AiRequest.objects.get(pk=res.json()['id']), client.return_value.beta.messages.create

    def test_ask_cites_only_existing_refs_and_caches_the_register(self):
        r = self.req(theme='Fire certification')
        req, create = self.run_ai(self.viewer, 'ask', 'Which fire duties apply?',
                                  {'answer': 'One.', 'refs': [r.ref, 'GPS-LR-999'], 'caveats': ''})
        self.assertEqual((req.status, req.result['refs']), ('done', [r.ref]))
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs['model'], 'claude-opus-5-5')
        self.assertEqual(kwargs['system'][1]['cache_control'], {'type': 'ephemeral'})
        self.assertIn('Fire certification', kwargs['system'][1]['text'])
        self.assertNotIn(self.hse.full_name, kwargs['system'][1]['text'])  # no personal names sent

    def test_update_proposals_are_accepted_one_by_one_through_the_rules(self):
        r = self.req(theme='Road safety')
        payload = {'summary': 'New regulations.', 'verify': 'Check the gazette.', 'suggestions': [
            {'action': 'update', 'ref': r.ref, 'kind': 'legal', 'source_code': '',
             'changes': [{'field': 'clause', 'value': 'reg. 12'}], 'reason': 'Amended', 'quote': 'Regulation 12 …'},
            {'action': 'add_requirement', 'ref': '', 'kind': 'legal', 'source_code': 'LAW09',
             'changes': [{'field': 'requirement', 'value': 'Keep tyre records'},
                         {'field': 'proposed_applicability', 'value': 'direct'}], 'reason': 'New', 'quote': '…'},
        ]}
        with self.assertRaises(AssertionError):  # readers cannot propose updates
            self.run_ai(self.viewer, 'update', 'Gazette text', payload)
        req, _ = self.run_ai(self.hse, 'update', 'Gazette text', payload)
        hse = client_for(self.hse)
        self.assertEqual(client_for(self.viewer).post(f'{API}/ai/{req.id}/accept/', {'index': 0}).status_code, 404)
        res = hse.post(f'{API}/ai/{req.id}/accept/', {'index': 1}, format='json')
        self.assertEqual(res.status_code, 200, res.content)
        new = Requirement.objects.get(organization=self.org, ref=res.json()['saved_ref'])
        # New obligations wait for HSE's own applicability decision and evaluation.
        self.assertEqual((new.applicability, new.proposed_applicability, new.status),
                         ('to_validate', 'direct', 'not_assessed'))
        self.assertTrue(ContextEvent.objects.filter(entry_id=new.pk, kind='ai', note__contains='Gazette').exists())
        self.assertEqual(hse.post(f'{API}/ai/{req.id}/accept/', {'index': 1}, format='json').status_code, 400)
        r.refresh_from_db()
        self.assertEqual(r.clause, '')  # suggestion 0 not accepted, nothing changed

    def test_the_schema_cannot_set_compliance(self):
        fields = ai.PROPOSE_SCHEMA['properties']['suggestions']['items']['properties']['changes']['items'][
            'properties']['field']['enum']
        self.assertFalse({'applicability', 'last_assessed', 'evidence_reference'} & set(fields))
        self.assertNotIn('status', ai.SUGGESTIBLE)  # 'status' is only a source's status

    @override_settings(ANTHROPIC_API_KEY='')
    def test_off_without_a_key(self):
        res = client_for(self.viewer).post(f'{API}/ai/', {'kind': 'ask', 'prompt': 'x'}, format='json')
        self.assertEqual(res.status_code, 503)
        self.assertFalse(client_for(self.viewer).get(f'{API}/summary/').json()['ai_enabled'])


class AccessTests(LegalTestCase):

    def test_readers_read_hse_writes(self):
        r = self.req()
        self.assertEqual(client_for(self.viewer).get(f'{API}/requirements/{r.id}/').status_code, 200)
        for user in (self.viewer, self.staff, self.observer):
            client = client_for(user)
            self.assertIn(client.patch(f'{API}/requirements/{r.id}/', {'theme': 'x'}, format='json').status_code,
                          (403, 404))
            self.assertIn(client.post(f'{API}/requirements/{r.id}/evaluate/',
                                      {'status': 'non_compliant', 'finding': 'x', 'evaluated_on': str(TODAY)},
                                      format='json').status_code, (403, 404))
        for user in (self.staff, self.observer):
            self.assertEqual(client_for(user).get(f'{API}/requirements/').status_code, 403)
        res = client_for(self.hse).post(f'{API}/requirements/{r.id}/evaluate/',
                                        {'status': 'non_compliant', 'finding': 'Missing', 'evaluated_on': str(TODAY)},
                                        format='json')
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()['evaluations'][0]['status'], 'non_compliant')

"""
Context registers (GPS-HSP-400) and risks & opportunities (GPS-HSP-610), milestone 8.
Synthetic data only; the workbooks are built here in the GPS layout.

Rules covered: the GPS workbooks import as they are (header found by name,
section rows set SWOT, notes skipped); a preview changes nothing; re-imports
match on ref, change only the columns present and never delete; 420 refs map
to IP-I/IP-E by name; a 610 row links to its source and refuses a mismatched
party; export → import is unchanged; refs are permanent; the band comes from
the matrix cell; predicted ≠ verified residual; closing needs a verified
effective review; access follows registers.view / ohs.manage.
"""
import io
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.accounts.capabilities import Capability
from apps.context import exporter, importer
from apps.context.models import (
    RegisterControl,
    ContextEvent, ContextIssue, ImportBatch, InterestedParty, MatrixCell, QuarterlyReview, RiskOrOpportunity,
)
from apps.context.services import (
    ContextServiceError, RegisterService, attention, last_completed_quarter, matrix, rating, record_quarter,
    record_residual, save_matrix, save_review, save_scope,
)
from apps.core.models import Department
from apps.core.testing import client_for, make_member, make_org
from apps.corrective_actions.services import CorrectiveActionService

TODAY = timezone.localdate()
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
API = '/api/v1/context'


# ── Synthetic GPS workbooks ─────────────────────────────────────────────────────

def _cover(wb, number, revision='03', state='For internal review', approval='Approval date: not recorded'):
    ws = wb.active
    ws.title = 'Cover Page'
    ws['C4'] = 'SYNTHETIC TEST ORG'
    ws['C16'], ws['D16'], ws['E16'] = '02', 'Earlier issue', '01.10.2026'
    ws['C17'], ws['D17'], ws['E17'], ws['H17'] = revision, 'Assigned departments', '06.11.2026', 'Approved'
    for col, text in zip('CDEFGH', ('Rev', 'Reason of Issue', 'Date', 'Prepared', 'Checked', 'Approved')):
        ws[f'{col}18'] = text
    ws['C25'] = f'DOCUMENT NUMBER: {number}'
    ws['C31'] = f'Revision: {revision} | {state}'
    ws['E31'], ws['G31'], ws['H31'] = 'Prepared By: Test Preparer', 'Checked By: Test Checker', 'Approved by: Test Approver'
    ws['C32'], ws['C33'] = 'Revision Date: 06.11.2026', approval
    ws['E33'], ws['G33'], ws['H33'] = 'Function: HSE Manager', 'Function: Operations Manager', 'Function: MD'


def _data_sheet(wb, title, heading, headers, sections):
    """sections: [(section label or None, [row values])]; a note row follows, as in the GPS files."""
    ws = wb.create_sheet(title)
    ws['B2'] = heading
    ws.merge_cells('B2:H3')
    ws['B4'] = 'GPS-OHS-XXX-001'
    for i, h in enumerate(headers, start=2):
        ws.cell(row=6, column=i, value=h)
    r = 7
    for label, rows in sections:
        if label:
            ws.cell(row=r, column=2, value=label)
            ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8)
            r += 1
        for values in rows:
            for i, v in enumerate(values, start=2):
                ws.cell(row=r, column=i, value=v)
            r += 1
    ws.cell(row=r + 1, column=4, value='NOTE: Proposed entries require validation by process owners.')
    return ws


ISSUE_HEADERS = ['REF NO.', 'DATE (DD/MM/YYYY)', '{} ISSUES', 'EFFECT ON OHSMS', 'ACTION',
                 'EXPECTED RESULT / EFFECTIVENESS EVIDENCE', 'FINAL STATUS (OPEN/CLOSED/NA)', 'RESPONSIBLE DEPARTMENT(S)']


def issue_row(ref, text, status='Open', resp='Operations (Lead); HSE'):
    return [ref, '02/11/2026', text, f'Effect of {ref}', f'Action for {ref}', f'Result for {ref}', status, resp]


def issues_workbook(internal=None, external=None, **cover) -> bytes:
    wb = Workbook()
    _cover(wb, 'GPS-HSF-410-001', **cover)
    internal = internal if internal is not None else [
        ('STRENGTHS', [issue_row('INT-01', 'Committed leadership')]),
        ('WEAKNESSES', [issue_row('INT-04', 'Proactive activities miss targets'),
                        issue_row('INT-05', 'Inconsistent PPE use', resp='Operations (Lead); HSE; Finance / Stores')]),
    ]
    external = external if external is not None else [
        ('OPPORTUNITIES', [issue_row('EXT-01', 'External training providers', resp='HSE (Lead); HR')]),
        ('THREATS', [issue_row('EXT-06', 'Variable site conditions')]),
    ]
    _data_sheet(wb, 'Internal Issues - OH&S', 'INTERNAL ISSUES MONITORING TRACKER',
                [h.format('INTERNAL') for h in ISSUE_HEADERS], internal)
    _data_sheet(wb, 'External Issues - OH&S', 'EXTERNAL ISSUES MONITORING TRACKER',
                [h.format('EXTERNAL') for h in ISSUE_HEADERS], external)
    return _bytes(wb)


PARTY_HEADERS = ['REF NO.', 'INTERESTED PARTIES', 'NEEDS & EXPECTATIONS (OH&S)', 'ISSUES RELATED TO NEEDS & EXPECTATIONS',
                 'POSSIBLE OH&S RISK OR OPPORTUNITY', 'LEGAL REQUIREMENTS (TO VERIFY)', 'OTHER REQUIREMENTS / COMMITMENTS',
                 'PRIORITY']


def party_row(ref, name, priority='Manage closely'):
    return [ref, name, f'Needs of {name}', 'Issues', 'Risk: x', 'Act 651 — verify', 'Policy', priority]


def parties_workbook(internal, external) -> bytes:
    wb = Workbook()
    _cover(wb, 'GPS-HSF-420-001', '01')
    note = 'One consolidated GPS register. Relevance is limited to OH&S needs and expectations.'
    _data_sheet(wb, 'Internal Interested Parties', 'INTERNAL INTERESTED PARTIES', PARTY_HEADERS, [(note, internal)])
    _data_sheet(wb, 'External Interested Parties', 'EXTERNAL INTERESTED PARTIES', PARTY_HEADERS, [(note, external)])
    return _bytes(wb)


RISK_TAIL = ['RISKS', 'Probability', 'Likely Effect', 'Risk Rating', 'ACTIONS TO ADDRESS RISKS', 'Probability',
             'Likely Effect', 'Risk Rating', 'OPPORTUNITIES', 'ACTIONS TO ACHIEVE OPPORTUNITIES', 'Responsibility',
             'DATE LAST REVIEWED', 'COMMENTS', 'Key Performance Criteria',
             'Expected Results based on Planned Actions & Mitigations', 'Q1', 'Q2', 'Q3', 'Q4',
             'Referenced documented evidence of review', 'Required Action for Ineffectiveness (where applicable)']


def risk_tail(risk='Injury from weak controls', p=4, e=3, pp=2, pe=3, opp='', q1=''):
    return [risk, p, e, '=E7*F7', f'Actions for {risk}', pp, pe, '=I7*J7', opp, 'Opp actions', 'Operations (Lead); HSE',
            None, 'Input to be scored', 'KPC', 'Expected', q1, None, None, None, 'Evidence ref', None]


def risks_workbook(internal=(), external=(), parties=()) -> bytes:
    wb = Workbook()
    _cover(wb, 'HSEF-610-001', '0')
    _data_sheet(wb, 'Internal Issues-HSE', 'INTERNAL ISSUES (SWOT – GPS OH&S)', ['Ref. No.', 'ISSUES'] + RISK_TAIL,
                [(None, list(internal))])
    _data_sheet(wb, 'External Issues-HSE', 'EXTERNAL ISSUES', ['Ref. No.', 'ISSUES'] + RISK_TAIL, [(None, list(external))])
    _data_sheet(wb, 'Interested Parties-HSE', 'RISKS ON INTERESTED PARTIES',
                ['Ref. No.', 'INTERESTED PARTY', 'NEEDS & EXPECTATION', 'ISSUES'] + RISK_TAIL, [(None, list(parties))])
    return _bytes(wb)


def _bytes(wb) -> bytes:
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


class ContextTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('context-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-ctx')
        cls.viewer = make_member(cls.org, 'staff', 'vic-ctx', extra=[Capability.REGISTERS_VIEW])
        cls.staff = make_member(cls.org, 'staff', 'sam-ctx')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-ctx')
        cls.other_org = make_org('context-other')
        cls.other_hse = make_member(cls.other_org, 'hse_manager', 'olu-ctx')

    def upload(self, content: bytes, name='register.xlsx', **kw):
        return importer.upload(organization_id=self.org.id, file=SimpleUploadedFile(name, content, content_type=XLSX),
                               by=self.hse, **kw)

    def load(self, content: bytes, **kw):
        return importer.apply(self.upload(content, **kw), by=self.hse)

    def issue(self, ref='', scope='internal', **data):
        return RegisterService.save(ContextIssue, organization_id=self.org.id, by=self.hse,
                                    data={'ref': ref, 'scope': scope, 'description': 'Synthetic issue', **data})

    def risk(self, **data):
        return RegisterService.save(RiskOrOpportunity, organization_id=self.org.id, by=self.hse,
                                    data={'risk': 'Synthetic risk', **data})


# ── Import ──────────────────────────────────────────────────────────────────────

class IssueImportTests(ContextTestCase):

    def test_reads_the_gps_layout(self):
        batch = self.upload(issues_workbook())
        self.assertEqual(batch.register, 'issues')
        self.assertEqual(batch.document_number, 'GPS-HSF-410-001')
        self.assertEqual(batch.revision, '03')
        self.assertEqual(batch.preview['counts'], {'new': 5, 'changed': 0, 'unchanged': 0, 'error': 0})
        importer.apply(batch, by=self.hse)
        int4 = ContextIssue.objects.get(organization=self.org, ref='INT-04')
        self.assertEqual((int4.scope, int4.swot, int4.recorded_on), ('internal', 'weakness', date(2026, 11, 2)))
        self.assertEqual(ContextIssue.objects.get(organization=self.org, ref='EXT-06').swot, 'threat')
        self.assertEqual(ContextIssue.objects.filter(organization=self.org).count(), 5)  # note rows skipped

    def test_preview_changes_nothing(self):
        batch = self.upload(issues_workbook())
        self.assertFalse(ContextIssue.objects.filter(organization=self.org).exists())
        self.assertEqual(batch.status, 'previewed')
        importer.apply(batch, by=self.hse)
        self.assertEqual(ContextEvent.objects.filter(import_batch=batch, kind='imported').count(), 5)

    def test_unmatched_departments_kept_as_note_unless_added(self):
        Department.objects.create(organization=self.org, name='Operations')
        batch = self.upload(issues_workbook())
        self.assertEqual(batch.preview['unmatched_departments'], ['Finance / Stores', 'HR', 'HSE'])
        importer.apply(batch, by=self.hse)
        int5 = ContextIssue.objects.get(organization=self.org, ref='INT-05')
        self.assertEqual(int5.lead_department.name, 'Operations')
        self.assertEqual(int5.responsibility_note, 'HSE; Finance / Stores')
        self.assertFalse(Department.objects.filter(organization=self.org, name='HSE').exists())

    def test_departments_added_when_asked(self):
        batch = self.upload(issues_workbook(), create_departments=True)
        self.assertIn('Finance / Stores', batch.preview['departments_added'])
        self.assertFalse(Department.objects.filter(organization=self.org).exists())  # preview only
        importer.apply(batch, by=self.hse)
        ext1 = ContextIssue.objects.get(organization=self.org, ref='EXT-01')
        self.assertEqual((ext1.lead_department.name, [d.name for d in ext1.supporting_departments.all()]),
                         ('HSE', ['HR']))

    def test_reimport_matches_on_ref_and_never_deletes(self):
        self.load(issues_workbook())
        changed = issues_workbook(internal=[('STRENGTHS', [issue_row('INT-01', 'Committed and visible leadership')])],
                                  external=[('THREATS', [issue_row('EXT-06', 'Variable site conditions', status='Closed')])])
        batch = self.upload(changed)
        rows = {r['ref']: r for r in batch.preview['rows']}
        self.assertEqual(rows['INT-01']['status'], 'changed')
        self.assertEqual([c['field'] for c in rows['INT-01']['changes']], ['description'])
        self.assertEqual(rows['EXT-06']['changes'][0]['after'], 'closed')
        self.assertEqual(batch.preview['not_in_file'], ['EXT-01', 'INT-04', 'INT-05'])
        importer.apply(batch, by=self.hse)
        self.assertEqual(ContextIssue.objects.filter(organization=self.org, is_deleted=False).count(), 5)

    def test_columns_absent_from_the_file_are_left_alone(self):
        self.load(issues_workbook())
        int1 = ContextIssue.objects.get(organization=self.org, ref='INT-01')
        RegisterService.save(ContextIssue, organization_id=self.org.id, by=self.hse, entry=int1,
                             data={'owner': self.hse, 'monitoring_method': 'Quarterly walk-through'})
        batch = self.load(issues_workbook())
        self.assertEqual(batch.result['counts']['unchanged'], 5)
        int1.refresh_from_db()
        self.assertEqual((int1.owner, int1.monitoring_method), (self.hse, 'Quarterly walk-through'))

    def test_bad_rows_are_reported_and_the_rest_imported(self):
        content = issues_workbook(internal=[('STRENGTHS', [issue_row('INT-01', 'Fine'),
                                                           issue_row('INT-02', 'Bad status', status='Maybe')])],
                                  external=[])
        batch = self.load(content)
        rows = {r['ref']: r for r in batch.result['rows']}
        self.assertEqual(rows['INT-02']['status'], 'error')
        self.assertIn("'Maybe' is not a valid status", rows['INT-02']['messages'][0])
        self.assertTrue(ContextIssue.objects.filter(organization=self.org, ref='INT-01').exists())
        self.assertFalse(ContextIssue.objects.filter(organization=self.org, ref='INT-02').exists())

    def test_rejects_files_that_are_not_registers(self):
        with self.assertRaises(ContextServiceError):
            self.upload(b'not a workbook')
        wb = Workbook()
        wb.active['A1'] = 'Nothing here'
        with self.assertRaisesMessage(ContextServiceError, 'No register sheet found'):
            self.upload(_bytes(wb))
        with self.assertRaisesMessage(ContextServiceError, '.xlsx'):
            self.upload(issues_workbook(), name='register.csv')

    def test_an_applied_import_cannot_be_applied_again(self):
        batch = self.load(issues_workbook())
        with self.assertRaises(ContextServiceError):
            importer.apply(batch, by=self.hse)


class PartyAndRiskImportTests(ContextTestCase):

    def test_420_refs_map_to_ip_refs_by_name_then_number(self):
        RegisterService.save(InterestedParty, organization_id=self.org.id, by=self.hse,
                             data={'ref': 'IP-I-05', 'scope': 'internal', 'name': 'HSE function'})
        batch = self.load(parties_workbook(
            internal=[party_row('INT-01', 'Workers'), party_row('INT-04', 'HSE function')],
            external=[party_row('EXT-07', 'OEMs', priority='Keep informed')],
        ))
        refs = {r['file_ref']: r['ref'] for r in batch.result['rows']}
        self.assertEqual(refs, {'INT-01': 'IP-I-01', 'INT-04': 'IP-I-05', 'EXT-07': 'IP-E-07'})
        oem = InterestedParty.objects.get(organization=self.org, ref='IP-E-07')
        self.assertEqual((oem.scope, oem.priority), ('external', 'keep_informed'))
        self.assertEqual(InterestedParty.objects.filter(organization=self.org).count(), 3)

    def test_610_links_rows_to_their_sources_and_adds_missing_parties(self):
        self.load(issues_workbook())
        batch = self.load(risks_workbook(
            internal=[['INT-04', 'Proactive activities miss targets'] + risk_tail(q1='Partially effective')],
            parties=[['IP-E-06', 'Calibration providers', 'Traceable records', 'Overdue calibration'] + risk_tail()],
        ))
        self.assertEqual(batch.result['counts']['new'], 2)
        entry = RiskOrOpportunity.objects.get(organization=self.org, ref='INT-04')
        self.assertEqual(entry.source_issue.ref, 'INT-04')
        self.assertEqual((entry.probability, entry.effect, entry.predicted_probability), (4, 3, 2))
        review = entry.quarterly_reviews.get()
        self.assertEqual((review.year, review.quarter, review.rating), (TODAY.year, 1, 'partially_effective'))
        party = InterestedParty.objects.get(organization=self.org, ref='IP-E-06')
        self.assertEqual((party.name, party.needs_expectations), ('Calibration providers', 'Traceable records'))
        self.assertEqual(batch.result['sources_added'], ['IP-E-06 Calibration providers'])

    def test_610_refuses_a_party_ref_with_a_different_name(self):
        RegisterService.save(InterestedParty, organization_id=self.org.id, by=self.hse,
                             data={'ref': 'IP-I-04', 'scope': 'internal', 'name': 'HSE function'})
        batch = self.load(risks_workbook(parties=[['IP-I-04', 'Process owners', '', ''] + risk_tail()]))
        row = batch.result['rows'][0]
        self.assertEqual(row['status'], 'error')
        self.assertIn('import 610 before 420', row['messages'][0])
        self.assertFalse(RiskOrOpportunity.objects.filter(organization=self.org).exists())

    def test_scores_outside_1_to_5_are_errors(self):
        self.load(issues_workbook())
        batch = self.upload(risks_workbook(internal=[['INT-04', 'x'] + risk_tail(p=7)]))
        self.assertIn('7 is outside 1–5', batch.preview['rows'][0]['messages'][0])


class RoundTripTests(ContextTestCase):

    def test_export_then_import_is_unchanged(self):
        self.load(issues_workbook())
        self.load(risks_workbook(internal=[['INT-04', 'x'] + risk_tail(q1='Effective')],
                                 parties=[['IP-E-01', 'Clients', 'Safe work', 'Pressure'] + risk_tail(opp='Client rules')]))
        self.load(parties_workbook(internal=[party_row('INT-01', 'Workers')], external=[party_row('EXT-01', 'Clients')]))
        int1 = ContextIssue.objects.get(organization=self.org, ref='INT-01')
        RegisterService.save(ContextIssue, organization_id=self.org.id, by=self.hse, entry=int1,
                             data={'owner': self.hse, 'review_due': TODAY + timedelta(days=60), 'swot': ''})
        self.risk(opportunity='Standalone idea', risk='', opportunity_priority='medium')
        for register, expected in (('issues', 5), ('parties', 2), ('risks', 3)):
            content, name = exporter.export(register=register, organization=self.org, by=self.hse)
            with self.subTest(register):
                batch = self.upload(content, name=name)
                self.assertEqual(batch.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': expected, 'error': 0},
                                 [r for r in batch.preview['rows'] if r['status'] != 'unchanged'])
                self.assertEqual(batch.preview['not_in_file'], [])

    def test_template_is_the_layout_without_rows(self):
        self.load(issues_workbook())
        content, name = exporter.export(register='issues', organization=self.org, by=self.hse, blank=True)
        self.assertIn('template', name)
        wb = load_workbook(io.BytesIO(content))
        self.assertEqual(wb.sheetnames, ['Cover Page', 'Internal Issues - OH&S', 'External Issues - OH&S'])
        self.assertEqual(wb['Internal Issues - OH&S']['B6'].value, 'REF NO.')
        self.assertEqual(self.upload(content).preview['counts']['new'], 0)


# ── Document control (cover page) ───────────────────────────────────────────────

class DocumentControlTests(ContextTestCase):

    def control(self):
        return RegisterControl.objects.get(organization=self.org, register='issues')

    def test_approved_cover_is_recorded_without_inventing_a_date(self):
        batch = self.load(issues_workbook(state='Final — approved'))
        c = self.control()
        self.assertEqual((c.document_number, c.revision, c.status, c.revision_date),
                         ('GPS-HSF-410-001', '03', 'approved', date(2026, 11, 6)))
        self.assertEqual((c.prepared_by, c.checked_by, c.approved_by_name), ('Test Preparer', 'Test Checker', 'Test Approver'))
        self.assertEqual((c.prepared_function, c.approver_function), ('HSE Manager', 'MD'))
        self.assertIsNone(c.approved_on)
        self.assertIn('not recorded', c.approval_note)
        self.assertEqual(c.revision_reason, 'Assigned departments')
        self.assertEqual([r['rev'] for r in c.revisions], ['02', '03'])
        self.assertEqual(batch.result['control']['status'], 'new')
        self.assertIn('no approval date', ' '.join(batch.result['control']['messages']))
        self.assertTrue(ContextEvent.objects.filter(entry_id=c.id, kind='approved').exists())
        self.assertEqual(batch.result['counts']['new'], 5)  # the cover is not counted as a register row

    def test_an_older_revision_never_replaces_a_newer_one(self):
        self.load(issues_workbook(state='Final — approved'))
        batch = self.upload(issues_workbook(revision='02', state='Draft'))
        self.assertIn('Document control is kept', ' '.join(batch.preview['control']['messages']))
        importer.apply(batch, by=self.hse)
        self.assertEqual((self.control().revision, self.control().status), ('03', 'approved'))

    def test_a_new_revision_starts_unapproved(self):
        self.load(issues_workbook(state='Final — approved'))
        client_for(self.hse).patch(f'{API}/control/issues/', {'approved_on': '2026-11-10'}, format='json')
        self.load(issues_workbook(revision='04', state='For internal review', approval=''))
        c = self.control()
        self.assertEqual((c.revision, c.status, c.approved_on), ('04', 'draft', None))

    def test_export_carries_the_cover_and_imports_back_unchanged(self):
        self.load(issues_workbook(state='Final — approved'))
        content, name = exporter.export(register='issues', organization=self.org, by=self.hse)
        cover = load_workbook(io.BytesIO(content))['Cover Page']
        self.assertEqual(cover['C25'].value, 'DOCUMENT NUMBER: GPS-HSF-410-001')
        self.assertIn('approved', cover['C31'].value)
        batch = self.upload(content, name=name)
        self.assertEqual(batch.preview['control']['status'], 'unchanged', batch.preview['control'])

    def test_api_read_complete_and_refuse(self):
        self.load(issues_workbook(state='Final — approved'))
        hse, viewer = client_for(self.hse), client_for(self.viewer)
        self.assertEqual(viewer.get(f'{API}/summary/').json()['controls']['issues']['status'], 'approved')
        self.assertEqual(viewer.get(f'{API}/control/issues/').status_code, 200)
        self.assertEqual(viewer.patch(f'{API}/control/issues/', {'approved_on': '2026-11-10'}, format='json').status_code, 403)
        self.assertEqual(client_for(self.staff).get(f'{API}/control/issues/').status_code, 403)
        self.assertEqual(hse.get(f'{API}/control/legal/').status_code, 404)
        future = (timezone.localdate() + timedelta(days=3)).isoformat()
        self.assertEqual(hse.patch(f'{API}/control/issues/', {'approved_on': future}, format='json').status_code, 400)
        r = hse.patch(f'{API}/control/issues/', {'approved_on': '2026-11-10', 'approval_note': ''}, format='json')
        self.assertEqual(r.json()['approved_on'], '2026-11-10')
        self.assertEqual(client_for(self.other_hse).get(f'{API}/control/issues/').json()['recorded'], False)


# ── Register rules ──────────────────────────────────────────────────────────────

class RegisterRuleTests(ContextTestCase):

    def test_refs_are_assigned_and_never_reused(self):
        first = self.issue()
        self.assertEqual(first.ref, 'INT-01')
        self.assertEqual(self.issue(scope='external').ref, 'EXT-01')
        RegisterService.delete(first, by=self.hse)
        self.assertEqual(self.issue().ref, 'INT-02')
        party = RegisterService.save(InterestedParty, organization_id=self.org.id, by=self.hse,
                                     data={'scope': 'external', 'name': 'Regulator'})
        self.assertEqual(party.ref, 'IP-E-01')
        self.assertEqual(self.risk().ref, 'RO-01')
        self.assertEqual(self.risk(source_issue=self.issue()).ref, 'INT-03')

    def test_duplicate_ref_rejected(self):
        self.issue(ref='INT-09')
        with self.assertRaisesMessage(ContextServiceError, 'INT-09 is already in the register'):
            self.issue(ref='int-09')

    def test_delete_is_soft_and_blocked_while_a_risk_entry_exists(self):
        issue = self.issue()
        entry = self.risk(source_issue=issue)
        with self.assertRaisesMessage(ContextServiceError, 'delete that first'):
            RegisterService.delete(issue, by=self.hse)
        RegisterService.delete(entry, by=self.hse)
        RegisterService.delete(issue, by=self.hse)
        self.assertTrue(ContextIssue.objects.get(pk=issue.pk).is_deleted)

    def test_band_comes_from_the_matrix_cell(self):
        lookup = matrix(self.org.id)
        self.assertEqual(rating(lookup, 1, 5)['label'], 'Acceptable')   # 5
        self.assertEqual(rating(lookup, 2, 3)['label'], 'Medium')       # 6
        self.assertEqual(rating(lookup, 4, 4)['label'], 'High')         # 16
        save_matrix(organization_id=self.org.id, by=self.hse,
                    cells=[{'probability': 1, 'effect': 5, 'band': 'medium'}])
        self.assertEqual(rating(matrix(self.org.id), 1, 5)['label'], 'Medium')
        self.assertEqual(MatrixCell.objects.filter(organization=self.org).count(), 25)
        self.assertTrue(ContextEvent.objects.filter(ref='MATRIX', changes__has_key='P1×E5').exists())

    def test_ratings_need_both_scores(self):
        with self.assertRaisesMessage(ContextServiceError, 'Give both probability and likely effect'):
            self.risk(probability=3)

    def test_closing_needs_a_verified_effective_review(self):
        entry = self.risk(probability=4, effect=3)
        with self.assertRaisesMessage(ContextServiceError, 'Close only after effectiveness is verified'):
            RegisterService.save(RiskOrOpportunity, organization_id=self.org.id, by=self.hse, entry=entry,
                                 data={'status': 'closed'})
        year, quarter = last_completed_quarter(TODAY)
        record_quarter(entry=entry, year=year, quarter=quarter, rating='not_effective', evidence='Lapses continue',
                       reviewed_on=TODAY, by=self.hse)
        with self.assertRaises(ContextServiceError):
            RegisterService.save(RiskOrOpportunity, organization_id=self.org.id, by=self.hse, entry=entry,
                                 data={'status': 'closed'})
        record_quarter(entry=entry, year=TODAY.year, quarter=(TODAY.month - 1) // 3 + 1, rating='effective',
                       evidence='Sustained compliance observed', reviewed_on=TODAY, by=self.hse)
        RegisterService.save(RiskOrOpportunity, organization_id=self.org.id, by=self.hse, entry=entry,
                             data={'status': 'closed'})

    def test_ineffective_review_needs_findings(self):
        entry = self.risk()
        with self.assertRaisesMessage(ContextServiceError, 'Record what was found'):
            record_quarter(entry=entry, year=TODAY.year, quarter=1, rating='not_effective', evidence='',
                           reviewed_on=None, by=self.hse)

    def test_future_quarter_refused(self):
        with self.assertRaisesMessage(ContextServiceError, 'has not started'):
            record_quarter(entry=self.risk(), year=TODAY.year + 1, quarter=1, rating='effective', evidence='',
                           reviewed_on=None, by=self.hse)

    def test_residual_is_verified_only_after_an_effectiveness_review(self):
        entry = self.risk(probability=4, effect=3, predicted_probability=2, predicted_effect=3)
        self.assertIsNone(entry.residual_probability)  # the prediction is not a residual rating
        with self.assertRaisesMessage(ContextServiceError, 'after a quarterly effectiveness review'):
            record_residual(entry=entry, probability=2, effect=3, basis='Checked', assessed_on=TODAY, by=self.hse)
        record_quarter(entry=entry, year=TODAY.year, quarter=1, rating='effective', evidence='', reviewed_on=None,
                       by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'State the implementation'):
            record_residual(entry=entry, probability=2, effect=3, basis=' ', assessed_on=TODAY, by=self.hse)
        record_residual(entry=entry, probability=2, effect=3, basis='Site checks Q1', assessed_on=TODAY, by=self.hse)
        entry.refresh_from_db()
        self.assertEqual((entry.residual_probability, entry.residual_assessed_by), (2, self.hse))

    def test_deferring_an_opportunity_needs_a_reason(self):
        with self.assertRaisesMessage(ContextServiceError, 'reason for deferring'):
            self.risk(risk='', opportunity='Pilot tool', opportunity_decision='defer')
        self.risk(risk='', opportunity='Pilot tool', opportunity_decision='defer', decision_reason='Budget in 2027')

    def test_history_records_field_changes(self):
        issue = self.issue()
        RegisterService.save(ContextIssue, organization_id=self.org.id, by=self.hse, entry=issue,
                             data={'status': 'closed'})
        event = ContextEvent.objects.filter(entry_id=issue.pk, kind='updated').get()
        self.assertEqual(event.changes, {'status': ['open', 'closed']})

    def test_missing_hsp400_details_are_listed(self):
        self.issue(description='Bare issue')
        rows = client_for(self.hse).get(f'{API}/issues/', {'incomplete': '1'}).json()
        self.assertEqual(rows[0]['missing'], ['source or evidence', 'affected process', 'owner', 'monitoring method',
                                              'review date'])
        self.issue(source_evidence='Inspection', affected_process='Field work', owner=self.hse,
                   monitoring_method='Observation', review_due=TODAY)
        self.assertEqual(len(client_for(self.hse).get(f'{API}/issues/', {'incomplete': '1'}).json()), 1)

    def test_context_review_and_scope(self):
        with self.assertRaisesMessage(ContextServiceError, 'reasons for the climate'):
            save_review(organization_id=self.org.id, by=self.hse, data={
                'held_on': TODAY, 'participants': 'Mgmt, Ops', 'worker_input': 'Toolbox talk', 'climate_relevant': True})
        review = save_review(organization_id=self.org.id, by=self.hse, data={
            'held_on': TODAY, 'participants': 'Mgmt, Ops', 'worker_input': 'Toolbox talk', 'climate_relevant': True,
            'climate_reasons': 'Heat and flooding affect field work'})
        self.assertEqual(review.next_review_due, TODAY + timedelta(days=365))
        with self.assertRaisesMessage(ContextServiceError, 'Name who approved'):
            save_scope(organization_id=self.org.id, by=self.hse, data={'scope_statement': 'Pump work', 'approved_on': TODAY})

    def test_actions_can_be_raised_from_an_entry(self):
        entry = self.risk()
        action = CorrectiveActionService.create_ca(data={'title': 'Pre-start check', 'source_type': 'context_risk',
                                                         'source_context_risk': entry}, created_by=self.hse)
        detail = client_for(self.hse).get(f'{API}/risks/{entry.id}/').json()
        self.assertEqual(detail['actions'][0]['reference_number'], action.reference_number)
        ca = client_for(self.hse).get(f'/api/v1/corrective-actions/{action.id}/').json()
        self.assertEqual(ca['source']['path'], f'/context/risks/{entry.id}')


class AttentionTests(ContextTestCase):

    def test_counts(self):
        self.issue(review_due=TODAY - timedelta(days=1))
        entry = self.risk()
        RiskOrOpportunity.objects.filter(pk=entry.pk).update(created_at=timezone.now() - timedelta(days=200))
        counts = attention(self.org.id)
        self.assertEqual((counts['reviews_due'], counts['reviews_overdue']), (1, 1))
        self.assertEqual(counts['incomplete'], 2)
        self.assertEqual(counts['quarter_reviews_due'], 1)
        self.assertTrue(counts['context_review_due'])  # no context review on record yet
        year, quarter = last_completed_quarter(TODAY)
        QuarterlyReview.objects.create(organization=self.org, entry=entry, year=year, quarter=quarter,
                                       rating='effective', reviewed_by=self.hse)
        self.assertEqual(attention(self.org.id)['quarter_reviews_due'], 0)

    def test_overview_lists_register_work(self):
        self.issue(review_due=TODAY)
        keys = {i['key'] for i in client_for(self.hse).get('/api/v1/dashboard/').json()['attention']}
        self.assertTrue({'context_reviews_due', 'context_incomplete', 'context_review'} <= keys)


# ── Access ──────────────────────────────────────────────────────────────────────

class AccessTests(ContextTestCase):

    def test_readers_read_and_only_hse_writes(self):
        issue = self.issue()
        for user in (self.viewer,):
            client = client_for(user)
            self.assertEqual(client.get(f'{API}/issues/').status_code, 200)
            self.assertEqual(client.get(f'{API}/export/issues/').status_code, 200)
            self.assertEqual(client.post(f'{API}/issues/', {'scope': 'internal', 'description': 'x'}).status_code, 403)
            self.assertEqual(client.patch(f'{API}/issues/{issue.id}/', {'status': 'closed'}).status_code, 403)
            self.assertEqual(client.put(f'{API}/matrix/', {'cells': []}, format='json').status_code, 403)
        for user in (self.staff, self.observer):
            self.assertEqual(client_for(user).get(f'{API}/issues/').status_code, 403)

    def test_imports_are_for_the_hse_manager(self):
        upload = SimpleUploadedFile('r.xlsx', issues_workbook(), content_type=XLSX)
        self.assertEqual(client_for(self.viewer).post(f'{API}/imports/', {'file': upload}).status_code, 403)
        upload.seek(0)
        response = client_for(self.hse).post(f'{API}/imports/', {'file': upload})
        self.assertEqual(response.status_code, 201, response.content)
        batch_id = response.json()['id']
        self.assertEqual(client_for(self.other_hse).post(f'{API}/imports/{batch_id}/apply/').status_code, 404)
        self.assertEqual(client_for(self.hse).post(f'{API}/imports/{batch_id}/apply/').json()['status'], 'applied')

    def test_other_organizations_never_see_or_match_entries(self):
        self.load(issues_workbook())
        self.assertEqual(client_for(self.other_hse).get(f'{API}/issues/').json(), [])
        other = importer.upload(organization_id=self.other_org.id, by=self.other_hse,
                                file=SimpleUploadedFile('r.xlsx', issues_workbook(), content_type=XLSX))
        self.assertEqual(other.preview['counts']['new'], 5)
        self.assertEqual(ImportBatch.objects.filter(organization=self.other_org).count(), 1)

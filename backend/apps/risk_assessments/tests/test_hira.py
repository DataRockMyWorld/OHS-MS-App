"""
HIRA register (GPS-HSP-612), milestone 9. Synthetic data only; the workbook is
built here in the GPS HIRA Operations Rev02 layout.

Rules covered: the workbook imports as it is (one area per assessment sheet,
other sheets skipped, repeated source refs kept, unscored rows stay unscored);
re-importing the original matches rows without IDs; export keeps the Excel
colours and round-trips; entry IDs are never reused; scores 1–5 in pairs; the
residual effect is not lowered without a basis; a High residual risk cannot be
accepted; conditional acceptance needs its controls; changing the residual
rating clears control verification; the matrix heat map and filters; access.
"""
import io
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.accounts.capabilities import Capability
from apps.context import importer
from apps.context.services import ContextServiceError
from apps.core.testing import client_for, make_member, make_org
from apps.corrective_actions.services import CorrectiveActionService
from apps.risk_assessments import exporter
from apps.context.control import controls
from apps.context.models import ContextEvent
from apps.risk_assessments.models import Hazard, HazardAssessment, ValidationAction
from apps.risk_assessments.services import (
    attention, delete_hazard, retire_assessment, save_assessment, save_hazard, save_review, save_validation,
    verify_controls,
)

TODAY = timezone.localdate()
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
API = '/api/v1/hira'
HEADERS = ['Ref (source)', 'Location / Activity', 'Hazard', 'Hazardous Event / Exposure', 'Causes / Triggers',
           'Human Injury or Ill Health Consequences', 'Initial Probability (1–5)', 'Initial Effect (1–5)',
           'Initial Rating', 'Existing Preventive Controls', 'Existing Protective Controls',
           'Residual Probability (1–5)', 'Residual Effect (1–5)', 'Residual Rating', 'Risk Band',
           'Further Controls / Action', 'Responsible Function', 'Review Status']


def row(ref, activity, hazard, event, ip=4, ie=5, rp=2, re=5, status='Provisional – verify controls'):
    return [ref, activity, hazard, event, 'Causes', 'Injury', ip, ie, '=G6*H6', 'Preventive', 'Protective', rp, re,
            '=L6*M6', '=IF(N6="","Not scored","x")', 'Further action', 'Operations / HSE', status]


def hira_workbook(head_office=None, field_work=None) -> bytes:
    wb = Workbook()
    start = wb.active
    start.title = 'START HERE - OH&S'
    start['A1'] = 'SYNTHETIC | CONSOLIDATED HUMAN OH&S HIRA'
    start['B4'] = 'GPS HIRA | Synthetic | Rev02 – FOR VALIDATION'
    sheets = {
        'OH&S Head Office': head_office if head_office is not None else [
            row('H0-01', 'Main Building', 'Electrical Hazard', 'Electrocution from exposed wiring'),
            row('H0-01', 'Main Building', 'Spillage of liquid on floors', 'Slipping on wet floor', 4, 3, 2, 3),
            row('HO-03', 'Forecourt', 'Moving Vehicles', 'Collision during parking', 4, 5, 3, 5),
        ],
        'OH&S Field Work': field_work if field_work is not None else [
            row('S-03', 'Tank Top work', 'Confined Space work', '', 4, 5, 4, 5, 'HOLD – do not enter'),
            row('', 'Read and record totalizer readings', 'Spills / vehicle movement', 'Slip or vehicle strike',
                None, None, None, None, 'Reassess'),
        ],
    }
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        ws['A1'] = f'{title.upper()} | HUMAN OH&S HAZARD IDENTIFICATION AND RISK ASSESSMENT'
        ws.merge_cells('A1:R2')
        ws['A3'] = 'Initial and residual ratings are indicative for validation; proposed actions are not credited.'
        for i, h in enumerate(HEADERS, start=1):
            ws.cell(row=5, column=i, value=h)
        for r, values in enumerate(rows, start=6):
            for i, v in enumerate(values, start=1):
                ws.cell(row=r, column=i, value=v)
    gaps = wb.create_sheet('Assessment Basis & Gaps')
    gaps['A1'] = 'Priority'
    gaps['B1'] = 'Finding / action'
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


CONSOLIDATED = ['Master ID', 'Category', 'Source area', 'Source reference', 'Activity / location', 'Hazard',
                'Event / exposure', 'Causes / triggers', 'Human consequences', 'Persons / functions exposed',
                'Initial P', 'Initial E', 'Initial rating', 'Existing preventive controls (reported)',
                'Existing protective controls (reported)', 'Current or forecast residual P', 'Residual E',
                'Residual rating', 'Risk band', 'Additional controls / actions', 'Action owner',
                'Status / verification', 'Original source']


def master(ref, src, activity, hazard, event, ip=4, ie=5, rp=2, rpe=5, area='OH&S Head Office'):
    return [ref, 'A. Shared site', area, src, activity, hazard, event, 'Causes', 'Injury', 'Office staff', ip, ie,
            '=K5*L5', 'Preventive', 'Protective', rp, rpe, '=P5*Q5', 'Medium', 'Further action', 'HSE',
            'Provisional – verify controls', 'Operations Rev02 workbook']


def consolidated_workbook(tabs=None, validation=None, revision='00') -> bytes:
    """GPS-HSF-612-001 layout: cover, START HERE, activity tabs A …, source map, validation actions."""
    wb = Workbook()
    cover = wb.active
    cover.title = 'Cover Page'
    cover['C7'] = 'SYNTHETIC LIMITED'
    for col, v in zip('CDEFGH', ('1', 'Historical draft', '25.10.2026', 'Pat Prepare', 'Chris Check', 'Alex Approve')):
        cover[f'{col}18'] = v
    for col, v in zip('CDEFGH', ('Rev', 'Reason of Issue', 'Date', 'Prepared', 'Checked', 'Approved')):
        cover[f'{col}19'] = v
    cover['C26'] = 'DOCUMENT NUMBER: GPS-HSF-612-001'
    cover['C32'] = f'Revision: {revision} | Final — approved'
    cover['E32'], cover['G32'], cover['I32'] = 'Prepared By: Pat Prepare', 'Checked By: Chris Check', 'Approved by: Alex Approve'
    cover['C33'] = 'Revision date: not recorded'
    cover['C34'] = 'Recorded approval: 25.10.2026'
    cover['E34'], cover['G34'], cover['I34'] = 'Function: HSE Manager', 'Function: Operations Manager', 'Function: MD'
    wb.create_sheet('START HERE')['A1'] = 'SYNTHETIC | CONSOLIDATED ACTIVITY-BASED OH&S HIRA'
    for title, rows in (tabs if tabs is not None else {
        'A - Field & Station': [
            master('GPS-HIRA-001', 'H0-01', 'Main Building', 'Electrical Hazard', 'Electrocution from exposed wiring'),
            master('GPS-HIRA-002', 'HO-03', 'Forecourt', 'Moving Vehicles', 'Collision during parking', 4, 5, 3, 5),
        ],
        'B - Technical Works': [
            master('GPS-HIRA-003', 'S-03', 'Tank Top work', 'Confined Space work; Hydrocarbon vapors', '', 4, 5, 4, 5,
                   area='OH&S Field Work'),
            master('GPS-HIRA-004', 'HSE-01', 'OHS planning', 'Workload pressure', 'Fatigue', 3, 3, 2, 3,
                   area='HSE Department'),
        ],
    }).items():
        ws = wb.create_sheet(title)
        ws['A1'] = f'GPS CONSOLIDATED HIRA  |  {title.upper()}'
        ws['A2'] = f'{len(rows)} entries  |  5×5 GPS matrix  |  initial & residual scores provisional for validation'
        for i, h in enumerate(CONSOLIDATED, start=1):
            ws.cell(row=4, column=i, value=h)
        for r, values in enumerate(rows, start=5):
            for i, v in enumerate(values, start=1):
                ws.cell(row=r, column=i, value=v)
    smap = wb.create_sheet('PROCESS & SOURCE MAP')
    for i, h in enumerate(['HIRA ID', 'Activity category tab', 'Original source area', 'Source reference'], start=1):
        smap.cell(row=3, column=i, value=h)
    val = wb.create_sheet('VALIDATION ACTIONS')
    for i, h in enumerate(['#', 'Area', 'Required action', 'Owner', 'Status', 'Verification note'], start=1):
        val.cell(row=3, column=i, value=h)
    for r, values in enumerate(validation if validation is not None else [
        ['01', 'Finance / Stores', 'Validate coverage for procurement.', 'Finance / HSE', 'Pending', 'Not yet.'],
        ['02', 'All ratings', 'Validate ratings after control verification.', 'HSE', 'Deferred', ''],
    ], start=4):
        for i, v in enumerate(values, start=1):
            val.cell(row=r, column=i, value=v)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


class HiraTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('hira-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-hira')
        cls.viewer = make_member(cls.org, 'staff', 'vic-hira', extra=[Capability.REGISTERS_VIEW])
        cls.staff = make_member(cls.org, 'staff', 'sam-hira')
        cls.observer = make_member(cls.org, 'management_observer', 'mo-hira')

    def upload(self, content, name='GPS_HIRA.xlsx'):
        return importer.upload(organization_id=self.org.id, by=self.hse,
                               file=SimpleUploadedFile(name, content, content_type=XLSX))

    def load(self, content=None):
        return importer.apply(self.upload(content or hira_workbook()), by=self.hse)

    def area(self, title='Stores', code='ST'):
        existing = HazardAssessment.objects.filter(organization=self.org, code=code, is_deleted=False).first()
        return existing or save_assessment(organization_id=self.org.id, by=self.hse, data={'title': title, 'code': code})

    def hazard(self, area=None, **data):
        return save_hazard(organization_id=self.org.id, by=self.hse,
                           data={'assessment': area or self.area(), 'hazard': 'Synthetic hazard', **data})


class ImportTests(HiraTestCase):

    def test_reads_the_gps_hira_layout(self):
        batch = self.upload(hira_workbook())
        self.assertEqual(batch.register, 'hira')
        self.assertEqual(batch.revision, '02')
        self.assertEqual(batch.preview['counts']['new'], 5)
        self.assertEqual(batch.preview['sheets'], ['OH&S Head Office', 'OH&S Field Work'])  # other sheets skipped
        importer.apply(batch, by=self.hse)
        areas = {a.code: a.title for a in HazardAssessment.objects.filter(organization=self.org)}
        self.assertEqual(areas, {'HO': 'Head Office', 'FW': 'Field Work'})
        rows = list(Hazard.objects.filter(organization=self.org).order_by('ref').values_list('ref', 'source_ref'))
        self.assertEqual(rows, [('FW-001', 'S-03'), ('FW-002', ''), ('HO-001', 'H0-01'), ('HO-002', 'H0-01'),
                                ('HO-003', 'HO-03')])
        unscored = Hazard.objects.get(organization=self.org, ref='FW-002')
        self.assertIsNone(unscored.initial_probability)  # never 0
        self.assertEqual(unscored.review_status, 'Reassess')

    def test_reimporting_the_original_matches_rows_without_ids(self):
        self.load()
        again = self.upload(hira_workbook())
        self.assertEqual(again.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': 5, 'error': 0})
        changed = hira_workbook(head_office=[
            row('H0-01', 'Main Building', 'Electrical Hazard', 'Electrocution from exposed wiring', rp=3),
            row('H0-01', 'Main Building', 'Spillage of liquid on floors', 'Slipping on wet floor', 4, 3, 2, 3),
        ])
        batch = self.upload(changed)
        rows = {r['ref']: r for r in batch.preview['rows']}
        self.assertEqual([c['field'] for c in rows['HO-001']['changes']], ['residual_probability'])
        self.assertEqual(batch.preview['not_in_file'], ['HO-003'])  # kept, not deleted

    def test_export_keeps_the_excel_colours_and_round_trips(self):
        self.load()
        content, name = exporter.export(organization=self.org, by=self.hse)
        wb = load_workbook(io.BytesIO(content))
        self.assertEqual(wb.sheetnames, ['Cover Page', 'START HERE', 'GPS 5x5 RISK MATRIX', 'HO - Head Office',
                                         'FW - Field Work', 'PROCESS & SOURCE MAP', 'VALIDATION ACTIONS'])
        ws = wb['HO - Head Office']
        self.assertEqual([c.value for c in ws[4]][:23], [n for n, _ in exporter.GPS_COLUMNS])
        self.assertEqual(ws['M5'].fill.fgColor.rgb[-6:], 'FF0000')   # initial 4×5 = 20 High: red
        self.assertEqual(ws['R5'].fill.fgColor.rgb[-6:], 'FFFF00')   # residual 2×5 = 10 Medium: yellow
        self.assertEqual(ws['S5'].value, 'Medium')
        self.assertEqual(ws['S5'].fill.fgColor.rgb[-6:], 'FFF2CC')   # band column tint
        rules = {str(cf.sqref): [r.dxf.fill.fgColor.rgb[-6:] for r in cf.rules] for cf in ws.conditional_formatting}
        self.assertEqual(rules['M5:M7'], ['00B050', 'FFFF00', 'FF0000'])
        legend = wb['GPS 5x5 RISK MATRIX']
        self.assertEqual((legend['B13'].value, legend['A13'].fill.fgColor.rgb[-6:]), ('Acceptable', '00B050'))
        batch = self.upload(content, name=name)
        self.assertEqual(batch.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': 5, 'error': 0})


class ConsolidatedRegisterTests(HiraTestCase):
    """The approved register GPS-HSF-612-001 (milestone 13)."""

    def test_reads_the_approved_register(self):
        batch = self.upload(consolidated_workbook())
        self.assertEqual((batch.register, batch.document_number, batch.revision), ('hira', 'GPS-HSF-612-001', '00'))
        self.assertEqual(batch.preview['counts']['new'], 4)
        self.assertEqual(batch.preview['sheets'], ['A - Field & Station', 'B - Technical Works'])  # map, validation skipped
        importer.apply(batch, by=self.hse)
        areas = {a.code: a.title for a in HazardAssessment.objects.filter(organization=self.org)}
        self.assertEqual(areas, {'A': 'Field & Station', 'B': 'Technical Works'})
        h = Hazard.objects.get(organization=self.org, ref='GPS-HIRA-004')
        self.assertEqual((h.source_area, h.source_ref, h.category, h.original_source, h.persons_exposed),
                         ('HSE Department', 'HSE-01', 'A. Shared site', 'Operations Rev02 workbook', 'Office staff'))
        c = controls(self.org.id)['hira']
        self.assertEqual((c['document_number'], c['revision'], c['status'], c['approved_by_name'], c['approved_on']),
                         ('GPS-HSF-612-001', '00', 'approved', 'Alex Approve', '2026-10-25'))
        items = {v.number: v for v in ValidationAction.objects.filter(organization=self.org)}
        self.assertEqual(sorted(items), ['01', '02'])
        self.assertEqual((items['02'].status, items['01'].owner), ('deferred', 'Finance / HSE'))
        # A new entry after the import takes the next master number, whatever its tab.
        self.assertEqual(self.hazard(area=HazardAssessment.objects.get(organization=self.org, code='B')).ref, 'GPS-HIRA-005')

    def test_rev02_entries_continue_under_their_master_ids(self):
        self.load()  # Rev02: HO-001 … HO-003, FW-001, FW-002
        ho1 = Hazard.objects.get(organization=self.org, ref='HO-001')
        verify_controls(hazard=ho1, evidence='Wiring inspected', verified_on=TODAY, by=self.hse)
        events_before = ContextEvent.objects.filter(entry_id=ho1.pk).count()
        batch = self.upload(consolidated_workbook())
        rows = {r['ref']: r for r in batch.preview['rows']}
        self.assertEqual(rows['GPS-HIRA-001']['status'], 'changed')
        self.assertIn('HO-001 becomes GPS-HIRA-001', rows['GPS-HIRA-001']['messages'][0])
        self.assertIn('FW-001 becomes GPS-HIRA-003', rows['GPS-HIRA-003']['messages'][0])  # merged row, same task
        self.assertEqual(rows['GPS-HIRA-004']['status'], 'new')
        self.assertEqual(batch.preview['not_in_file'], ['FW-002', 'HO-002'])  # listed, not deleted
        importer.apply(batch, by=self.hse)
        moved = Hazard.objects.get(pk=ho1.pk)
        self.assertEqual((moved.ref, moved.previous_ref, moved.assessment.code), ('GPS-HIRA-001', 'HO-001', 'A'))
        self.assertEqual(moved.controls_verified_on, TODAY)  # verification kept: residual unchanged
        self.assertGreater(ContextEvent.objects.filter(entry_id=ho1.pk).count(), events_before)
        self.assertTrue(Hazard.objects.filter(organization=self.org, ref='HO-002', is_deleted=False).exists())
        # Removing the leftovers empties the old area, which can then be retired.
        for ref in ('HO-002', 'FW-002'):
            delete_hazard(Hazard.objects.get(organization=self.org, ref=ref), by=self.hse)
        head_office = HazardAssessment.objects.get(organization=self.org, code='HO')
        retire_assessment(head_office, by=self.hse)
        self.assertTrue(HazardAssessment.objects.get(pk=head_office.pk).is_deleted)
        # Importing the same register again changes nothing.
        again = self.upload(consolidated_workbook())
        self.assertEqual(again.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': 4, 'error': 0})

    def test_an_area_with_entries_is_not_retired(self):
        h = self.hazard()
        with self.assertRaises(ContextServiceError):
            retire_assessment(h.assessment, by=self.hse)

    def test_export_round_trips_the_approved_layout(self):
        self.load(consolidated_workbook())
        content, name = exporter.export(organization=self.org, by=self.hse)
        self.assertTrue(name.startswith('GPS-HSF-612-001_HIRA_'))
        wb = load_workbook(io.BytesIO(content))
        self.assertEqual(wb.sheetnames, ['Cover Page', 'START HERE', 'GPS 5x5 RISK MATRIX', 'A - Field & Station',
                                         'B - Technical Works', 'PROCESS & SOURCE MAP', 'VALIDATION ACTIONS'])
        self.assertEqual(wb['A - Field & Station']['A5'].value, 'GPS-HIRA-001')
        batch = self.upload(content, name=name)
        self.assertEqual(batch.preview['counts'], {'new': 0, 'changed': 0, 'unchanged': 4, 'error': 0})
        self.assertEqual(batch.preview['control']['status'], 'unchanged')
        self.assertEqual({v['status'] for v in batch.preview['validation']}, {'unchanged'})

    def test_validation_actions(self):
        self.load(consolidated_workbook())
        item = ValidationAction.objects.get(organization=self.org, number='01')
        with self.assertRaises(ContextServiceError):  # done needs the evidence
            save_validation(organization_id=self.org.id, by=self.hse, action=item, data={'status': 'done', 'note': ''})
        with self.assertRaises(ContextServiceError):  # the workbook's note ('Not yet.') is not evidence
            save_validation(organization_id=self.org.id, by=self.hse, action=item, data={'status': 'done'})
        self.assertEqual(ValidationAction.objects.get(pk=item.pk).status, 'pending')
        added = save_validation(organization_id=self.org.id, by=self.hse, data={'action': 'Check stores racking'})
        self.assertEqual((added.number, added.status), ('03', 'pending'))
        self.assertEqual(attention(self.org.id)['validation_open'], 3)
        url = f'{API}/validation/{item.id}/'
        self.assertEqual(client_for(self.viewer).get(f'{API}/validation/').status_code, 200)
        self.assertEqual(client_for(self.viewer).patch(url, {'status': 'done'}, format='json').status_code, 403)
        self.assertEqual(client_for(self.staff).get(f'{API}/validation/').status_code, 403)
        done = client_for(self.hse).patch(url, {'status': 'done', 'note': 'Stores walk-through, 2 Dec'}, format='json')
        self.assertEqual((done.status_code, done.json()['status_display']), (200, 'Done'))
        self.assertEqual(attention(self.org.id)['validation_open'], 2)


class RuleTests(HiraTestCase):

    def test_entry_ids_are_permanent(self):
        area = self.area()
        first = self.hazard(area)
        self.assertEqual(first.ref, 'ST-001')
        delete_hazard(first, by=self.hse)
        self.assertEqual(self.hazard(area).ref, 'ST-002')

    def test_scores_in_pairs_from_1_to_5(self):
        with self.assertRaisesMessage(ContextServiceError, 'Give both probability and likely effect'):
            self.hazard(initial_probability=4)
        with self.assertRaises(ContextServiceError):
            self.hazard(initial_probability=6, initial_effect=2)

    def test_residual_effect_not_lowered_without_a_basis(self):
        with self.assertRaisesMessage(ContextServiceError, 'controls usually reduce likelihood'):
            self.hazard(initial_probability=4, initial_effect=5, residual_probability=2, residual_effect=3)
        self.hazard(initial_probability=4, initial_effect=5, residual_probability=2, residual_effect=3,
                    severity_basis='Engineered barrier verified: credible outcome now a minor injury')

    def test_high_residual_cannot_be_accepted(self):
        h = self.hazard(residual_probability=4, residual_effect=5)
        with self.assertRaisesMessage(ContextServiceError, 'cannot be accepted'):
            save_hazard(organization_id=self.org.id, by=self.hse, hazard=h, data={'acceptance': 'accepted'})
        save_hazard(organization_id=self.org.id, by=self.hse, hazard=h, data={'acceptance': 'not_accepted'})

    def test_conditional_acceptance_states_its_controls_and_records_who(self):
        h = self.hazard(residual_probability=3, residual_effect=3)
        with self.assertRaisesMessage(ContextServiceError, 'interim controls'):
            save_hazard(organization_id=self.org.id, by=self.hse, hazard=h, data={'acceptance': 'conditional'})
        save_hazard(organization_id=self.org.id, by=self.hse, hazard=h,
                    data={'acceptance': 'conditional', 'acceptance_note': 'Barricade and spotter until resurfaced'})
        h.refresh_from_db()
        self.assertEqual((h.accepted_by, h.accepted_on), (self.hse, TODAY))

    def test_acceptance_needs_a_residual_rating(self):
        with self.assertRaisesMessage(ContextServiceError, 'Rate the residual risk'):
            self.hazard(acceptance='accepted')

    def test_changing_the_residual_rating_clears_verification(self):
        h = self.hazard(residual_probability=2, residual_effect=3)
        verify_controls(hazard=h, evidence='Site inspection 10 Nov', verified_on=TODAY, by=self.hse)
        h.refresh_from_db()
        self.assertEqual(h.controls_verified_on, TODAY)
        save_hazard(organization_id=self.org.id, by=self.hse, hazard=h, data={'residual_probability': 3})
        h.refresh_from_db()
        self.assertIsNone(h.controls_verified_on)

    def test_verification_needs_evidence_and_a_rating(self):
        with self.assertRaisesMessage(ContextServiceError, 'Rate the residual risk'):
            verify_controls(hazard=self.hazard(), evidence='x', verified_on=TODAY, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'Record the evidence'):
            verify_controls(hazard=self.hazard(residual_probability=2, residual_effect=2), evidence=' ',
                            verified_on=TODAY, by=self.hse)

    def test_six_monthly_review(self):
        review = save_review(organization_id=self.org.id, by=self.hse,
                             data={'held_on': TODAY, 'reviewers': 'HSE, Operations Manager'})
        self.assertEqual(review.next_review_due, TODAY + timedelta(days=182))

    def test_actions_link_to_the_hazard(self):
        h = self.hazard()
        action = CorrectiveActionService.create_ca(data={'title': 'Install barrier', 'source_type': 'risk_assessment',
                                                         'source_risk_assessment': h}, created_by=self.hse)
        self.assertEqual(client_for(self.hse).get(f'{API}/hazards/{h.id}/').json()['actions'][0]['id'], str(action.id))
        ca = client_for(self.hse).get(f'/api/v1/corrective-actions/{action.id}/').json()
        self.assertEqual(ca['source']['path'], f'/hira/hazards/{h.id}')


class MatrixAndAttentionTests(HiraTestCase):

    def test_heat_map_and_cell_filter(self):
        self.load()
        heat = client_for(self.hse).get(f'{API}/summary/').json()['heat']
        self.assertEqual(heat['initial'], {'4-5': 3, '4-3': 1, 'unscored': 1})
        self.assertEqual(heat['residual'], {'2-5': 1, '2-3': 1, '3-5': 1, '4-5': 1, 'unscored': 1})
        rows = client_for(self.hse).get(f'{API}/hazards/', {'cell': '4-5', 'which': 'initial'}).json()
        self.assertEqual(len(rows), 3)
        self.assertEqual([r['ref'] for r in client_for(self.hse).get(f'{API}/hazards/', {'band': 'high'}).json()], ['FW-001'])
        self.assertEqual(rows[0]['initial']['tone'], 'high')

    def test_attention_and_overview(self):
        self.load()
        counts = attention(self.org.id)
        self.assertEqual((counts['high_residual'], counts['unscored'], counts['awaiting_acceptance']), (1, 1, 4))
        self.assertTrue(counts['hira_review_due'])
        keys = {i['key'] for i in client_for(self.hse).get('/api/v1/dashboard/').json()['attention']}
        self.assertTrue({'hira_high_residual', 'hira_acceptance', 'hira_unscored', 'hira_review'} <= keys)


class AccessTests(HiraTestCase):

    def test_readers_read_only_hse_writes(self):
        h = self.hazard()
        viewer = client_for(self.viewer)
        self.assertEqual(viewer.get(f'{API}/hazards/').status_code, 200)
        self.assertEqual(viewer.get(f'{API}/summary/').status_code, 200)
        self.assertEqual(viewer.get('/api/v1/context/export/hira/').status_code, 200)
        self.assertEqual(viewer.patch(f'{API}/hazards/{h.id}/', {'hazard': 'x'}).status_code, 403)
        self.assertEqual(viewer.post(f'{API}/hazards/{h.id}/verify/', {'evidence': 'x', 'verified_on': TODAY}).status_code, 403)
        for user in (self.staff, self.observer):
            self.assertEqual(client_for(user).get(f'{API}/hazards/').status_code, 403)

    def test_other_organizations_never_see_or_match_hazards(self):
        self.load()
        other_org = make_org('hira-other')
        other_hse = make_member(other_org, 'hse_manager', 'olu-hira')
        self.assertEqual(client_for(other_hse).get(f'{API}/hazards/').json(), [])
        batch = importer.upload(organization_id=other_org.id, by=other_hse,
                                file=SimpleUploadedFile('h.xlsx', hira_workbook(), content_type=XLSX))
        self.assertEqual(batch.preview['counts']['new'], 5)

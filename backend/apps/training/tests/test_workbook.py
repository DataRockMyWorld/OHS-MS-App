"""
Import and export of GPS-HRF-720-004 and -009 (milestone 17), on a synthetic workbook
built here in the workbook's layout. Covered: preview saves nothing; IDs match rows;
Closed / Gap / N/A / blank; conditional cells assessed become assignments; N/A without
a reason is noted; plan rows link to their competency only when the names agree;
month-only delivery rows; nothing is deleted; export → import changes nothing.
"""
import io
from datetime import datetime

from django.test import TestCase
from openpyxl import Workbook

from apps.core.testing import client_for, make_member, make_org
from apps.training.models import (
    AuthorizationTask, CompetenceRecord, CompetenceRequirement, Employee, TaskAuthorization, TrainingSession,
    WorkerApplicability,
)
from apps.training.services import summary
from apps.training.workbook import export_720_004, export_720_009, import_workbook

API = '/api/v1/training'


def sheet(wb, title, header, rows, top=('GPS | x', None)):
    ws = wb.create_sheet(title)
    ws.append([top[0]])
    ws.append([top[1]])
    ws.append(header)
    for r in rows:
        ws.append(r)
    return ws


def synthetic_720_004(extra_employee=False) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    cover = wb.create_sheet('Cover Page')
    cover.append(['DOCUMENT NUMBER: HRF-720-004'])
    cover.append(['Revision: 0', 'Prepared By: Pat Preparer', 'Checked By: Opal Ops', 'Approved by: Opal Ops'])
    employees = [['E001', 'Ada Synthetic', 'Technician', 'Technician', 'Active', None],
                 ['E002', 'Ben Synthetic', 'Stores Officer', 'Stores', 'Active', None]]
    if extra_employee:
        employees.append(['E003', 'Cy Synthetic', 'Technician', None, 'Active', 'Kumasi'])
    sheet(wb, 'Employees', ['Employee ID', 'Name', 'Current role', 'Previous role', 'Roster status',
                            'Additional duties / location'], employees)
    sheet(wb, 'Catalogue', ['ID', 'Competency', 'Category', 'Critical?', 'Refresher months', 'Verification criteria',
                            'Basis / approval'], [
        ['TR-01', 'HSE Induction', 'General', 'No', 0, 'Induction record', 'Proposed — validate'],
        ['TR-02', 'Permit to Work', 'Operational', 'Yes', 12, 'Field verification', 'Proposed — validate'],
        ['TR-03', 'Confined Space Safety', 'Operational', 'Yes', 12, 'Entry assessment', 'Proposed — validate'],
        ['TR-04', 'Working at Height', 'Operational', 'Yes', 12, 'Practical', 'Excluded from current programme'],
    ])
    sheet(wb, 'Role Matrix', ['ID', 'Competency', 'Technician', 'Stores Officer'], [
        ['TR-01', 'HSE Induction', 'M', 'M'], ['TR-02', 'Permit to Work', 'M', 'N/A'],
        ['TR-03', 'Confined Space Safety', 'C', 'C'], ['TR-04', 'Working at Height', 'N/A', 'N/A'],
    ])
    sheet(wb, 'Live Assessment', ['Employee ID', 'Employee', 'Role', 'HSE Induction', 'Permit to Work',
                                  'Confined Space Safety', 'Working at Height', 'Gaps', 'Closed'], [
        ['E001', 'Ada Synthetic', 'Technician', 'Closed', 'Gap', 'Closed', 'N/A', 1, 2],
        ['E002', 'Ben Synthetic', 'Stores Officer', 'N/A', 'N/A', None, 'N/A', 0, 0],
    ])
    sheet(wb, 'Training Records', ['Record ID', 'Employee ID', 'Competency ID', 'Training date', 'Provider / method',
                                   'Certificate / evidence', 'Assessment method', 'Effectiveness review date', 'Result',
                                   'Assessor', 'Follow-up action', 'Expiry date'], [
        ['REC-001', 'E001', 'TR-01', datetime(2023, 11, 11), None, 'Induction record', None, None, 'Competent',
         'HSE Manager', None, None],
    ])
    sheet(wb, 'Plan Register', ['ID', 'Training topic', 'Baseline gaps', 'Target group / participants', 'Facilitator',
                                'Planned date', 'Budget GHS', 'Status', 'Evidence / effectiveness', 'Actual date',
                                'Programme year'], [
        ['TR-02', 'Permit to Work', 1, 'Employees with gaps', 'External provider — TBD', datetime(2027, 5, 12), 1500,
         'Planned', 'Attendance records', None, 2027],
        ['TR-03', 'Weights and Measurements', 0, None, 'Internal', datetime(2027, 8, 26), None, 'Planned', None, None, 2027],
        ['TR-09', 'Vibration Awareness', 2, None, None, None, None, 'Not scheduled', None, None, 2028],
    ])
    d = wb.create_sheet('2026 Delivery')
    d.append(['Month', 'Topic', 'Expected attendance', 'Actual attendance', 'Attendance %', 'Status', 'Evidence'])
    d.append(['FEBRUARY', 'Permit & Green Light Training', 11, 9, 0.818, 'Completed', 'Attendance sheet'])
    d.append(['APRIL', 'Manual Handling', 15, None, None, 'Deferred', None])
    archive = wb.create_sheet('Assessment Archive')
    archive.append(['GPS | Assessment snapshots'])
    archive.append([None])
    archive.append(['Assessment year', 'Snapshot date', 'Employee ID'])
    archive.append([2026, datetime(2026, 12, 6), 'E001'])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def synthetic_720_009() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Authorization Register'
    ws.append(['Employee ID', 'Employee name', 'Task code', 'Scope / model / limits', 'Assessment ref', 'Assessment date',
               'Assessor', 'Rating', 'Critical criteria', 'HSE verification', 'HSE reviewer', 'HSE date',
               'Operations decision', 'Operations approver', 'Authorization date', 'Authorization ref',
               'Risk reassessment due', 'Annual review due', 'Credential expiry (if applicable)', 'Evidence ref',
               'Supervision / restrictions', 'Record state', 'Current status'])
    ws.append(['E001', 'Ada Synthetic', 'T01', 'All forecourts', 'A-1', datetime(2026, 11, 1), 'Opal Ops', 1, 'Passed',
               'Passed', 'Pat HSE', datetime(2026, 11, 2), 'Supervised only', 'Opal Ops', datetime(2026, 11, 3), 'AU-1',
               datetime(2027, 5, 1), datetime(2027, 11, 1), None, 'File 1', 'With E003 present', 'Current', None])
    t = wb.create_sheet('Task Catalogue')
    t.append(['Code', 'Task', 'Technical criteria', 'Critical criteria'])
    t.append(['T01', 'Pre-work preparation', 'Confirm scope', 'Verify permit'])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def as_file(data: bytes, name='workbook.xlsx'):
    f = io.BytesIO(data)
    f.name = name
    return f


class WorkbookTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('workbook-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-wb')

    def run_import(self, data, apply=True):
        return import_workbook(organization_id=self.org.id, file=as_file(data), by=self.hse, apply=apply)

    def test_preview_saves_nothing(self):
        result = self.run_import(synthetic_720_004(), apply=False)
        self.assertFalse(result['applied'])
        parts = {p['key']: p for p in result['parts']}
        self.assertEqual((parts['employees']['new'], parts['catalogue']['new'], parts['plan']['new']), (2, 4, 3))
        self.assertFalse(Employee.objects.filter(organization=self.org).exists())
        self.assertFalse(CompetenceRequirement.objects.filter(organization=self.org).exists())

    def test_import_maps_the_workbook(self):
        result = self.run_import(synthetic_720_004())
        ada, ben = Employee.objects.get(organization=self.org, employee_id='E001'), Employee.objects.get(employee_id='E002')
        reqs = {r.code: r for r in CompetenceRequirement.objects.filter(organization=self.org)}
        self.assertFalse(reqs['TR-04'].in_programme)
        induction = CompetenceRecord.objects.get(employee=ada, requirement=reqs['TR-01'])
        self.assertEqual((induction.competence_state, str(induction.completed_on), induction.workbook_ref),
                         ('verified', '2023-11-11', 'REC-001'))
        permit = CompetenceRecord.objects.get(employee=ada, requirement=reqs['TR-02'])
        self.assertEqual((permit.competence_state, permit.source),
                         ('gap', 'GPS-HRF-720-004 Live Assessment, snapshot 06-12-2026'))
        # Closed on a conditional = the activity is assigned; it shows as verified, evidence date needed.
        self.assertTrue(WorkerApplicability.objects.filter(employee=ada, requirement=reqs['TR-03'], applies='applies').exists())
        # N/A against a mandatory requirement is recorded with "reason to be recorded".
        na = WorkerApplicability.objects.get(employee=ben, requirement=reqs['TR-01'])
        self.assertIn('reason to be recorded', na.reason)
        counts = summary(self.org.id)
        self.assertEqual((counts['closed'], counts['gaps'], counts['not_applicable'], counts['conditional'],
                          counts['evidence_needed']), (2, 1, 1, 1, 1))
        plan = {s.plan_ref: s for s in TrainingSession.objects.filter(organization=self.org, programme_year__gte=2027)}
        self.assertEqual(list(plan['TR-02'].requirements.values_list('code', flat=True)), ['TR-02'])
        self.assertFalse(plan['TR-03'].requirements.exists())  # names disagree
        self.assertEqual(plan['TR-09'].status, 'not_scheduled')
        delivery = TrainingSession.objects.get(organization=self.org, programme_year=2026, status='held')
        self.assertEqual((delivery.date_is_month, delivery.expected_attendance, delivery.actual_attendance), (True, 11, 9))
        messages = ' '.join(result['messages'])
        self.assertIn('TR-09 is not in the catalogue', messages)
        self.assertIn('the catalogue\'s TR-03 is "Confined Space Safety"', messages)
        self.assertIn('no approval date', messages)

    def test_reimport_changes_nothing_and_deletes_nothing(self):
        self.run_import(synthetic_720_004())
        again = self.run_import(synthetic_720_004())
        self.assertEqual(again['total_changes'], 0, again['changes'])
        smaller = self.run_import(synthetic_720_004(extra_employee=True))
        self.assertEqual([c['ref'] for c in smaller['changes'] if c['part'] == 'Employees'], ['E003'])

    def test_blank_cells_never_erase_a_status(self):
        self.run_import(synthetic_720_004())
        ben = Employee.objects.get(organization=self.org, employee_id='E002')
        confined = CompetenceRequirement.objects.get(organization=self.org, code='TR-03')
        CompetenceRecord.objects.create(organization=self.org, employee=ben, requirement=confined, competence_state='gap')
        self.run_import(synthetic_720_004())
        self.assertEqual(CompetenceRecord.objects.get(employee=ben, requirement=confined).competence_state, 'gap')

    def test_export_round_trip(self):
        self.run_import(synthetic_720_004())
        self.run_import(synthetic_720_009())
        a = TaskAuthorization.objects.get(organization=self.org)
        self.assertEqual(a.decision, 'Supervised only')
        for data in (export_720_004(self.org.id), export_720_009(self.org.id)):
            result = self.run_import(data, apply=False)
            self.assertEqual(result['total_changes'], 0, result['changes'])

    def test_api_and_permissions(self):
        officer = make_member(self.org, 'staff', 'kim-wb', extra=['training.maintain'])
        upload = lambda user, apply: client_for(user).post(f'{API}/workbook/import/', {  # noqa: E731
            'file': as_file(synthetic_720_009(), '720-009.xlsx'), 'apply': apply}, format='multipart')
        self.assertEqual(upload(officer, '1').status_code, 403)
        preview = upload(self.hse, '0')
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertFalse(AuthorizationTask.objects.filter(organization=self.org).exists())
        self.assertEqual(upload(self.hse, '1').json()['applied'], True)
        bad = client_for(self.hse).post(f'{API}/workbook/import/', {'file': as_file(b'not excel', 'x.xlsx')},
                                        format='multipart')
        self.assertEqual(bad.status_code, 400)
        export = client_for(officer).get(f'{API}/workbook/export/?file=720-009')
        self.assertEqual(export.status_code, 200)
        self.assertIn('GPS-HRF-720-009', export['Content-Disposition'])

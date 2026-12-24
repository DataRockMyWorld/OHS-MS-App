"""
Export of GPS-HRF-720-004 from the app's records (milestone 18: the app is the record,
so the workbook is exported, not imported). Synthetic data only.
"""
import io

from django.test import TestCase
from openpyxl import load_workbook

from apps.accounts.models import JobRole
from apps.core.testing import client_for, make_member, make_org
from apps.training.services import EmployeeService, RecordService, RequirementService
from apps.training.workbook import export_720_004

API = '/api/v1/training'


class WorkbookExportTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('workbook-org')
        cls.hse = make_member(cls.org, 'hse_manager', 'hse-wb')
        role = JobRole.objects.create(organization=cls.org, name='Technician', code='technician')
        cls.ada = EmployeeService.save(organization_id=cls.org.id, by=cls.hse, data={'name': 'Ada Synthetic', 'job_role': role})
        cls.induction = RequirementService.save(organization_id=cls.org.id, by=cls.hse,
                                                data={'name': 'HSE Induction', 'levels': {role: 'M'}})
        RecordService.record_assessment(organization_id=cls.org.id, employee=cls.ada, requirement=cls.induction, by=cls.hse,
                                        data={'state': 'verified', 'assessed_on': cls.hse.date_joined.date(),
                                              'assessor_name': 'Synthetic Senior Tech', 'method': 'practical'})

    def test_export_holds_the_workbook_sheets_and_records(self):
        wb = load_workbook(io.BytesIO(export_720_004(self.org.id)))
        for name in ('Cover Page', 'Employees', 'Catalogue', 'Role Matrix', 'Live Assessment'):
            self.assertIn(name, wb.sheetnames)
        values = [c for row in wb['Live Assessment'].iter_rows(values_only=True) for c in row]
        self.assertIn('Ada Synthetic', values)
        self.assertIn('Closed', values)

    def test_api(self):
        staff = make_member(self.org, 'staff', 'staff-wb')
        self.assertEqual(client_for(staff).get(f'{API}/workbook/export/').status_code, 403)
        export = client_for(self.hse).get(f'{API}/workbook/export/')
        self.assertEqual(export.status_code, 200)
        self.assertIn('GPS-HRF-720-004', export['Content-Disposition'])
        self.assertEqual(client_for(self.hse).post(f'{API}/workbook/import/', {}).status_code, 404)

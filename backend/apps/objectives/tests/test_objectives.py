"""
Objectives, targets and programmes register (GPS-HSF-620), milestone 11.
Synthetic data only; both workbook layouts are built here.

Rules covered: the workbook's assessment formula, overrides with a reason,
missing is never 0, weighted scores leave unscored objectives out, the PI figure
(accepted only, capped per member, none without targets), approval locks the
plan, closing needs conclusions, numbers are never reused, both layouts import
and round-trip unchanged, an import never approves a proposed register, the
overview queue, and access.
"""
import io
from datetime import date, datetime
from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import Workbook, load_workbook

from apps.context import importer
from apps.context.models import ContextEvent
from apps.context.services import ContextServiceError
from apps.core.testing import client_for, make_member, make_org
from apps.dashboard.services import attention as overview
from apps.objectives import exporter
from apps.objectives.importer import due_in, parse_target, split_steps
from apps.objectives.models import Indicator, Measurement, Objective, ObjectiveYear
from apps.objectives.services import (
    approve_year, assess, attention, close_year, create_year, delete_objective, latest, pi_figure, record_measurement,
    record_score, save_indicator, save_objective, save_step, update_year, weighted_score,
)
from apps.observations.models import PITarget, PotentialIncident

API = '/api/v1/objectives'


def on(day: date):
    return mock.patch('django.utils.timezone.localdate', return_value=day)


REGISTER_HEADERS = [
    'Sr No', 'Description of Objectives', 'Present Status', 'Set Target', 'Time Frame', 'Derived From',
    'Legal & Other Objectives', 'Action', 'Responsibility', 'Budget', 'Remark', 'Key Performance Criteria',
    'Expected Results based on Planned Actions & Mitigations', 'Weight', 'Q1', 'Q2', 'Q3', 'Q4', 'Overall Target',
    'Referenced Documented Evidence of Review', 'Result']


def register_row(n, title, weight, criteria, overall, target='', q1=None):
    return [n, title, 'Baseline pending', target or overall, '1 Jan–31 Dec 2027', '4.1: gap', 'Procedure',
            f'1. Approve the {title.lower()} list by 31 March.\n2. Check it each quarter.', 'HSE (lead)', 'To be approved', '',
            criteria, 'Better control', weight, q1, None, None, None, overall, 'Check reports', 'Proposed']


def register_workbook(rows=None, approval='Approval Date: Pending') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Objectives & Targets'
    ws['C18'] = 'OHS OBJECTIVES, TARGETS & PROGRAMS – 2027'
    ws['C19'] = 'Document number: GPS-OHS-620-001'
    ws['C24'], ws['D24'], ws['F24'] = 'Revision: 00', 'Prepared By: HSE Manager', 'Approved By: Managing Director'
    ws['C26'] = approval
    for i, h in enumerate(REGISTER_HEADERS, start=3):
        ws.cell(row=30, column=i, value=h)
    for r, row in enumerate(rows or [
        register_row(1, 'Gloves', '60%', '% of items available', '≥95% quarterly availability'),
        register_row(2, 'Reporting', '40%', 'Actual / target submissions; % feedback within 10 days',
                     '≥90% of quarterly PI targets'),
    ], start=31):
        for i, v in enumerate(row, start=3):
            ws.cell(row=r, column=i, value=v)
    ws['C40'] = 'REVISION & APPROVAL STATUS'
    return _bytes(wb)


def record_workbook(monitoring=None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Cover'
    ws['A12'] = 'OHS OBJECTIVES, TARGETS & PROGRAMS — 2026'
    ws['A14'] = 'Document number: GPS-HSF-620-001'
    ws['A16'] = 'Reporting cut-off: 09 December 2026 | Year-end results provisional'
    for r, (label, value) in enumerate([('Prepared by:', 'A. Writer'), ('Approval date:', datetime(2026, 1, 1)),
                                        ('Approved by:', 'M. Director')], start=23):
        ws[f'A{r}'], ws[f'B{r}'] = label, value
    sheets = {
        'Management summary': (3, ['ID', 'Objective', 'Weight', 'Target assessment', 'Management evaluation',
                                   'Evidence to retrieve', 'Owner'], [
            ['01', 'Wellness', 0.6, 'Partially achieved', 'Some done', 'Records', 'HSE Manager'],
            ['02', 'Compliance', 0.4, 'Not achieved', 'Certificates outstanding', 'Register', 'HSE'],
            ['Original weights total', None, '=SUM(C4:C5)']]),
        'Objectives plan': (3, ['ID', 'Objective', 'Baseline', 'Target', 'Basis', 'Responsibility', 'Planned programme',
                                'Expected outcome', 'Time frame / due date', 'Monitoring frequency',
                                'KPI / evaluation method', 'Resources / feasibility', 'SMART assessment',
                                'Evidence reference (type; specific ID pending)'], [
            ['01', 'Promote wellness', '50%', '100%', 'Health', 'HSE', '1. Campaigns', 'Wellbeing', 'Annual', 'Quarterly',
             'Examined / eligible', 'Budget', 'Partial', 'List'],
            ['02', 'Comply with the law', '90%', '100%', 'Law', 'HSE', 'Audits', 'Compliance', 'Annual', 'Quarterly',
             'Compliant / all', 'Budget', 'Measurable', 'Register']]),
        'Performance monitoring': (3, ['ID', 'Indicator', 'Target', 'Actual', 'Unit', 'Rule', 'Assessment', 'Period',
                                       'Evidence source', 'Notes'], monitoring or [
            ['01', 'Medical coverage', 1, 1, 'Percent', '>=', 'Achieved to date', '2026 YTD', 'Fitness records', ''],
            ['01', 'Fatalities', 0, 0, 'Count', '<=', 'Achieved to date', '2026 YTD', 'Incident register', ''],
            ['02', 'Carbon reduction', 0.7, None, 'Percent', '>=', 'Insufficient evidence', '2026 YTD', 'Fuel', ''],
            ['02', 'Legal compliance', 1, None, 'Percent', '>=', 'Not achieved', '2026 YTD', 'Register',
             'Two certificates outstanding'],
            ['02', 'Certification', None, None, 'Milestone', None, 'Not scored', '2026 YTD', 'Plans', ''],
            ['01', 'Count reduction', None, 2 / 3, 'Percent', None, '66.7% count reduction; not rate', '2026 YTD',
             'Incident register', '']]),
        'Programme implementation': (4, ['ID', 'Activity', 'Original timing', 'Implementation status',
                                         'Reported progress / effectiveness evidence', 'Evidence to retrieve'], [
            ['01', 'Medical examinations', 'Annual', 'Completed', '11/11', 'Fitness evidence'],
            ['02', 'Audits', 'Quarterly', 'Reported completed', '', 'Audit reports']]),
    }
    for title, (header, columns, rows) in sheets.items():
        ws = wb.create_sheet(title)
        for r, row in enumerate([columns, *rows], start=header):
            for c, v in enumerate(row, start=1):
                ws.cell(row=r, column=c, value=v)
    return _bytes(wb)


def _bytes(wb) -> bytes:
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org('objectives')
        cls.hse = make_member(cls.org, 'hse_manager', 'hana-obj')
        cls.viewer = make_member(cls.org, 'staff', 'vic-obj', extra=['registers.view'])
        cls.staff = make_member(cls.org, 'staff', 'sam-obj')

    def year(self, number=2027, **kw) -> ObjectiveYear:
        return create_year(organization_id=self.org.id, year=number, by=self.hse, **kw)

    def objective(self, year, **data) -> Objective:
        return save_objective(year=year, by=self.hse, data={'title': 'Objective', 'weight': Decimal(100), **data})

    def indicator(self, objective, **data) -> Indicator:
        return save_indicator(objective=objective, by=self.hse, data={'name': 'KPI', 'target': Decimal(95), **data})

    def approve(self, year):
        return approve_year(year, approved_by_name='M. Director', approved_on=date(2026, 12, 1), evidence='Signed', by=self.hse)

    def load(self, content: bytes, apply=True):
        batch = importer.upload(organization_id=self.org.id, by=self.hse, file=SimpleUploadedFile('objectives.xlsx', content))
        return importer.apply(batch, by=self.hse) if apply else batch

    def rows(self, batch, status):
        return [r for r in (batch.result or batch.preview)['rows'] if r['status'] == status]


@on(date(2027, 5, 10))
class RuleTests(Base):

    def test_assessment_follows_the_workbook_formula(self, _):
        cases = [(None, '>=', 5, 'not_scored'), (95, '>=', None, 'insufficient'), (95, '>=', 95, 'achieved'),
                 (95, '>=', Decimal('94.9'), 'not_achieved'), (0, '<=', 0, 'achieved'), (0, '<=', 1, 'not_achieved'),
                 (50, '<', 0, 'achieved'), (50, '<', 50, 'not_achieved')]
        for target, rule, value, expected in cases:
            with self.subTest(target=target, rule=rule, value=value):
                self.assertEqual(assess(Indicator(target=target, rule=rule), value), expected)

    def test_missing_is_never_zero_and_zero_is_a_figure(self, _):
        i = self.indicator(self.objective(self.year()), target=Decimal(0), rule='<=', unit='count')
        self.assertIsNone(latest(i))
        with self.assertRaisesMessage(ContextServiceError, 'do not enter 0'):
            record_measurement(indicator=i, period='Q1', value=None, evidence='x', by=self.hse)
        record_measurement(indicator=i, period='Q1', value=0, evidence='Register', by=self.hse)
        self.assertEqual(latest(i).value, 0)

    def test_figures_need_evidence_and_a_started_period(self, _):
        i = self.indicator(self.objective(self.year()))
        with self.assertRaisesMessage(ContextServiceError, 'evidence'):
            record_measurement(indicator=i, period='Q1', value=95, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'not started'):
            record_measurement(indicator=i, period='Q3', value=95, evidence='x', by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'future'):
            record_measurement(indicator=i, period='Q2', value=95, evidence='x', as_of=date(2027, 6, 1), by=self.hse)

    def test_the_actual_is_the_latest_figure_and_corrections_keep_the_earlier_value(self, _):
        o = self.objective(self.year())
        i = self.indicator(o)
        record_measurement(indicator=i, period='Q2', value=90, evidence='Check 2', by=self.hse)
        record_measurement(indicator=i, period='Q1', value=97, evidence='Check 1', by=self.hse)
        self.assertEqual(latest(i).period, 'Q2')
        record_measurement(indicator=i, period='Q2', value=96, evidence='Recount', by=self.hse)
        self.assertEqual(Measurement.objects.filter(indicator=i).count(), 2)
        event = ContextEvent.objects.filter(entry_id=o.pk, kind='measured').first()
        self.assertEqual([Decimal(v) for v in event.changes['KPI (Q2)']], [90, 96])

    def test_override_needs_a_reason(self, _):
        o = self.objective(self.year())
        i = self.indicator(o)
        with self.assertRaisesMessage(ContextServiceError, 'reason'):
            save_indicator(objective=o, indicator=i, data={'override': 'not_achieved'}, by=self.hse)
        save_indicator(objective=o, indicator=i, by=self.hse,
                       data={'override': 'not_achieved', 'override_reason': 'Certificates outstanding'})
        shown = client_for(self.viewer).get(f'{API}/{o.id}/').json()['indicators'][0]
        self.assertEqual((shown['result'], shown['calculated']), ('not_achieved', 'insufficient'))

    def test_weighted_score_leaves_unscored_objectives_out(self, _):
        y = self.year()
        a, b, c = (self.objective(y, weight=Decimal(w)) for w in (50, 30, 20))
        record_score(objective=a, quarter=1, score=3, evidence='x', by=self.hse)
        record_score(objective=b, quarter=1, score=0, evidence='x', by=self.hse)
        record_score(objective=a, quarter=2, score=3, evidence='x', by=self.hse)
        q1 = weighted_score([a, b, c], 1)
        self.assertEqual((q1['percent'], q1['weight_scored'], q1['scored'], q1['objectives']), (62.5, 80.0, 2, 3))
        self.assertIsNone(weighted_score([a, b, c], 3)['percent'])
        self.assertEqual(weighted_score([a, b, c])['percent'], 76.9)  # (50 + 0 + 50) ÷ 130

    def test_scores_need_evidence_and_a_started_quarter(self, _):
        o = self.objective(self.year())
        for kw, message in (({'quarter': 3, 'score': 3, 'evidence': 'x'}, 'not started'),
                            ({'quarter': 1, 'score': 4, 'evidence': 'x'}, '0, 1, 2 or 3'),
                            ({'quarter': 1, 'score': 3, 'evidence': ' '}, 'evidence')):
            with self.subTest(message), self.assertRaisesMessage(ContextServiceError, message):
                record_score(objective=o, by=self.hse, **kw)
        record = self.objective(self.year(2026, layout='record'))
        with self.assertRaisesMessage(ContextServiceError, 'no quarterly scores'):
            record_score(objective=record, quarter=1, score=3, evidence='x', by=self.hse)

    def test_numbers_are_never_reused(self, _):
        y = self.year()
        delete_objective(self.objective(y), by=self.hse)
        again = self.objective(y)
        self.assertEqual((again.number, again.ref), (2, 'OBJ-2027-02'))
        with self.assertRaisesMessage(ContextServiceError, 'permanent'):
            save_objective(year=y, number=1, data={'title': 'x'}, by=self.hse)

    def test_a_completed_step_shows_its_evidence(self, _):
        o = self.objective(self.year())
        step = save_step(objective=o, data={'action': 'Approve the list'}, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'completed'):
            save_step(objective=o, step=step, data={'status': 'completed'}, by=self.hse)


@on(date(2027, 5, 10))
class ApprovalTests(Base):

    def test_approval_needs_weights_of_100_a_name_and_evidence(self, _):
        y = self.year()
        o = self.objective(y, weight=Decimal(90))
        with self.assertRaisesMessage(ContextServiceError, '90%'):
            self.approve(y)
        save_objective(year=y, objective=o, data={'weight': None}, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'weight to objective 1'):
            self.approve(y)
        save_objective(year=y, objective=o, data={'weight': Decimal(100)}, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'evidence'):
            approve_year(y, approved_by_name='MD', approved_on=date(2027, 1, 1), evidence='', by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'future'):
            approve_year(y, approved_by_name='MD', approved_on=date(2027, 6, 1), evidence='x', by=self.hse)
        self.assertEqual(self.approve(y).status, 'approved')

    def test_an_approved_plan_changes_only_with_a_reason(self, _):
        y = self.year()
        o = self.objective(y)
        i, s = self.indicator(o), save_step(objective=o, data={'action': 'Check'}, by=self.hse)
        self.approve(y)
        locked = [
            lambda **kw: save_objective(year=y, objective=o, data={'target': 'Lower'}, by=self.hse, **kw),
            lambda **kw: save_indicator(objective=o, indicator=i, data={'target': Decimal(50)}, by=self.hse, **kw),
            lambda **kw: save_step(objective=o, step=s, data={'action': 'Less'}, by=self.hse, **kw),
            lambda **kw: save_step(objective=o, data={'action': 'New'}, by=self.hse, **kw),
            lambda **kw: save_objective(year=y, data={'title': 'New'}, by=self.hse, **kw),
        ]
        for change in locked:
            with self.assertRaisesMessage(ContextServiceError, 'Give the reason'):
                change()
            change(reason='Agreed with the MD')
        self.assertTrue(ContextEvent.objects.filter(entry_id=o.pk, note='Agreed with the MD').exists())
        # The work itself stays open.
        save_objective(year=y, objective=o, data={'remark': 'On course'}, by=self.hse)
        save_step(objective=o, step=s, data={'status': 'in_progress'}, by=self.hse)
        record_measurement(indicator=i, period='Q1', value=96, evidence='x', by=self.hse)

    def test_closing_needs_conclusions_and_then_locks_everything(self, _):
        y = self.year(2026, layout='record')
        o = self.objective(y)
        i = self.indicator(o)
        with self.assertRaisesMessage(ContextServiceError, 'not been approved'):
            close_year(y, note='', by=self.hse)
        self.approve(y)
        save_objective(year=y, objective=o, data={'assessment': 'achieved_to_date'}, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'final assessment'):
            close_year(y, note='', by=self.hse)
        save_objective(year=y, objective=o, data={'assessment': 'partially_achieved'}, by=self.hse)
        with self.assertRaisesMessage(ContextServiceError, 'what happens next'):
            close_year(y, note='', by=self.hse)
        later = self.objective(self.year())
        save_objective(year=y, objective=o, data={'follow_up': 'Continues in 2027', 'successor': later}, by=self.hse)
        close_year(y, note='Reviewed', by=self.hse)
        for change in (lambda: save_objective(year=y, objective=o, data={'remark': 'x'}, by=self.hse, reason='x'),
                       lambda: record_measurement(indicator=i, period='Q4', value=1, evidence='x', by=self.hse),
                       lambda: save_step(objective=o, data={'action': 'x'}, by=self.hse, reason='x'),
                       lambda: update_year(y, data={'revision': '9'}, by=self.hse)):
            with self.assertRaisesMessage(ContextServiceError, 'closed'):
                change()

    def test_a_year_cannot_close_before_december(self, _):
        y = self.year()
        self.objective(y, assessment='achieved')
        self.approve(y)
        with self.assertRaisesMessage(ContextServiceError, 'from December 2027'):
            close_year(y, note='', by=self.hse)

    def test_successor_is_in_a_later_year(self, _):
        now, before = self.objective(self.year()), self.objective(self.year(2026, layout='record'))
        with self.assertRaisesMessage(ContextServiceError, 'later year'):
            save_objective(year=now.year, objective=now, data={'successor': before}, by=self.hse)

    def test_what_is_waiting(self, _):
        y = self.year()
        o = self.objective(y)
        i = self.indicator(o)
        save_step(objective=o, data={'action': 'Approve', 'due_date': date(2027, 3, 31)}, by=self.hse)
        self.assertTrue(attention(self.org.id)[0]['approval_pending'])
        self.approve(y)
        waiting = attention(self.org.id)[0]
        self.assertEqual((waiting['scores_due'], waiting['figures_due'], waiting['figures_quarter'], waiting['steps_overdue']),
                         (1, 1, 'Q1', 1))
        keys = {row['key'] for row in overview(self.hse)}
        self.assertLessEqual({'objectives_scores_2027', 'objectives_figures_2027', 'objectives_steps_2027'}, keys)
        record_score(objective=o, quarter=1, score=2, evidence='x', by=self.hse)
        record_measurement(indicator=i, period='Q1', value=90, evidence='x', by=self.hse)
        waiting = attention(self.org.id)[0]
        self.assertEqual((waiting['scores_due'], waiting['figures_due']), (0, 0))


@on(date(2027, 2, 10))
class PiFigureTests(Base):

    def pis(self, member, month, accepted=0, rejected=0, submitted=0):
        for status, n in (('accepted', accepted), ('rejected', rejected), ('submitted', submitted)):
            for k in range(n):
                count = PotentialIncident.objects.count()
                PotentialIncident.objects.create(
                    organization=self.org, reference_number=f'PI-{count}', reported_by=member, title='x', description='x',
                    client_submission_id=f'00000000-0000-0000-0000-{count:012d}', observation_type='unsafe_act',
                    occurred_at=datetime(2027, month.month, 2, tzinfo=datetime.now().astimezone().tzinfo),
                    credit_month=month, status=status)

    def setUp(self):
        self.ind = self.indicator(self.objective(self.year()), target=Decimal(90), source='pi_accepted')

    def target(self):
        PITarget.objects.create(organization=self.org, monthly_target=2, effective_from=date(2026, 1, 1), created_by=self.hse)

    def test_no_targets_means_no_figure(self, _):
        self.assertIsNone(pi_figure(self.org.id, 2027, 'Q1'))
        with self.assertRaisesMessage(ContextServiceError, 'no figure'):
            record_measurement(indicator=self.ind, period='Q1', value=100, by=self.hse)

    def test_accepted_only_and_each_member_up_to_their_target(self, _):
        self.target()
        self.pis(self.staff, date(2027, 1, 1), accepted=5, rejected=3)  # counts 2
        self.pis(self.viewer, date(2027, 1, 1), accepted=1, submitted=4)  # counts 1
        figure = pi_figure(self.org.id, 2027, 'Q1')
        # Three members, two each, for January and February so far.
        self.assertEqual((figure['credited'], figure['target'], figure['value'], figure['to_date']),
                         (3, 12, Decimal('25.00'), True))

    def test_confirming_and_differing_from_the_tracker(self, _):
        self.target()
        self.pis(self.staff, date(2027, 1, 1), accepted=2)
        url = f'{API}/indicators/{self.ind.id}'
        client = client_for(self.hse)
        figure = client.get(f'{url}/suggestion/?period=Q1').json()['figure']
        self.assertEqual(client.post(f'{url}/measure/', {'period': 'Q1', 'value': figure['value']}, format='json').status_code, 200)
        self.assertIn('2 accepted of 12', latest(self.ind).evidence)
        event = ContextEvent.objects.filter(entry_id=self.ind.objective_id, kind='measured').latest('created_at')
        self.assertIn([None, '16.67'], event.changes.values())  # not 16.6700
        other = client.post(f'{url}/measure/', {'period': 'Q1', 'value': 80}, format='json')
        self.assertIn('differs from the PI tracker', other.json()['detail'])
        self.pis(self.viewer, date(2027, 1, 1), accepted=2)  # reviewed late
        shown = client.get(f'{API}/{self.ind.objective_id}/').json()['indicators'][0]['measurements'][0]
        self.assertNotEqual(shown['tracker_now'], shown['value'])


class ImportTests(Base):

    def test_parsing(self):
        self.assertEqual(parse_target('≥95% quarterly availability'), (Decimal(95), '>='))
        self.assertEqual(parse_target('100% monthly inspections'), (Decimal(100), '>='))
        self.assertEqual(parse_target('<5% rejected'), (Decimal(5), '<'))
        self.assertIsNone(parse_target('Certified by December'))
        self.assertEqual(split_steps('1. Approve.\n2. Review 2. items\nweekly.'), ['Approve.', 'Review 2. items\nweekly.'])
        self.assertEqual(split_steps('Audits'), [])
        self.assertEqual(due_in('Approve the list by 31 March.', 2027), date(2027, 3, 31))
        self.assertIsNone(due_in('Review quarterly', 2027))

    def test_preview_changes_nothing(self):
        batch = self.load(register_workbook(), apply=False)
        self.assertEqual(batch.register, 'objectives')
        self.assertEqual(batch.preview['counts'], {'new': 2, 'changed': 0, 'unchanged': 0, 'error': 0})
        self.assertFalse(ObjectiveYear.objects.filter(organization=self.org).exists())

    def test_register_layout(self):
        self.load(register_workbook())
        y = ObjectiveYear.objects.get(organization=self.org)
        self.assertEqual((y.year, y.status, y.layout, y.document_number, y.prepared_by),
                         (2027, 'proposed', 'register', 'GPS-OHS-620-001', 'HSE Manager'))
        a, b = Objective.objects.filter(year=y)
        self.assertEqual((a.ref, a.weight, a.responsibility), ('OBJ-2027-01', 60, 'HSE (lead)'))
        self.assertEqual([s.due_date for s in a.steps.all()], [date(2027, 3, 31), None])
        self.assertEqual([(i.target, i.rule, i.source) for i in a.indicators.all()], [(95, '>=', 'manual')])
        self.assertEqual([(i.name, i.target, i.source) for i in b.indicators.all()],
                         [('Actual / target submissions', 90, 'pi_accepted'), ('% feedback within 10 days', None, 'manual')])

    def test_an_import_never_approves_a_register(self):
        batch = self.load(register_workbook(approval='Approval Date: 01/12/2026'))
        self.assertEqual(ObjectiveYear.objects.get(organization=self.org).status, 'proposed')
        self.assertIn('Record the approval in the app', batch.result['rows'][-1]['messages'][0])

    def test_scores_in_the_file_need_a_started_quarter(self):
        rows = [register_row(1, 'Gloves', '100%', '% available', '≥95%', q1=3)]
        with on(date(2026, 12, 20)):
            batch = self.load(register_workbook(rows), apply=False)
        self.assertIn('not started', batch.preview['rows'][0]['messages'][0])
        with on(date(2027, 2, 1)):
            self.load(register_workbook(rows))
        score = Objective.objects.get(year__organization=self.org).scores.get()
        self.assertEqual((score.score, score.evidence), (3, 'Check reports'))

    @on(date(2026, 12, 20))
    def test_record_layout(self, _):
        batch = self.load(record_workbook())
        self.assertEqual(self.rows(batch, 'error'), [])
        y = ObjectiveYear.objects.get(organization=self.org)
        self.assertEqual((y.year, y.status, y.layout, y.approved_by_name, y.approved_on),
                         (2026, 'approved', 'record', 'M. Director', date(2026, 1, 1)))
        a, b = Objective.objects.filter(year=y)
        self.assertEqual((a.title, a.short_title, a.weight, a.assessment), ('Promote wellness', 'Wellness', 60, 'partially_achieved'))
        shown = {i['name']: i for o in client_for(self.viewer).get(f'{API}/?year=2026').json() for i in o['indicators']}
        self.assertEqual({n: i['result_display'] for n, i in shown.items()}, {
            'Medical coverage': 'Achieved to date', 'Fatalities': 'Achieved to date', 'Carbon reduction': 'Insufficient evidence',
            'Legal compliance': 'Not achieved', 'Certification': 'Not scored',
            'Count reduction': '66.7% count reduction; not rate'})
        self.assertEqual(shown['Legal compliance']['override_reason'], 'Two certificates outstanding')
        self.assertEqual([n for n, i in shown.items() if i['override']], ['Legal compliance'])
        self.assertIsNone(shown['Carbon reduction']['actual'])
        self.assertEqual((shown['Medical coverage']['target'], shown['Medical coverage']['actual']['value'],
                          shown['Medical coverage']['actual']['as_of']), (100, 100, '2026-12-09'))
        self.assertEqual(shown['Fatalities']['actual']['value'], 0)

    def assertRoundTrip(self, year, original):
        again = self.load(original)
        self.assertEqual((self.rows(again, 'changed'), self.rows(again, 'new'), self.rows(again, 'error')), ([], [], []))
        content, name = exporter.export(organization=self.org, by=self.hse, year=year)
        self.assertIn(str(year), name)
        back = self.load(content)
        self.assertEqual((self.rows(back, 'changed'), self.rows(back, 'new'), self.rows(back, 'error')), ([], [], []))
        self.assertTrue(self.rows(back, 'unchanged'))
        return content

    @on(date(2026, 12, 20))
    def test_both_layouts_round_trip_unchanged(self, _):
        self.load(record_workbook())
        self.load(register_workbook())
        record = load_workbook(io.BytesIO(self.assertRoundTrip(2026, record_workbook())))
        self.assertTrue(record['Performance monitoring']['G4'].value.startswith('=IF(C4=""'))
        self.assertIsNone(record['Performance monitoring']['D7'].value)
        self.assertIn('Objectives & Targets', load_workbook(io.BytesIO(self.assertRoundTrip(2027, register_workbook()))).sheetnames)

    @on(date(2026, 12, 20))
    def test_a_later_figure_in_the_app_is_kept(self, _):
        self.load(record_workbook())
        i = Indicator.objects.get(objective__year__organization=self.org, name='Fatalities')
        record_measurement(indicator=i, period='YTD', value=1, evidence='Final register', by=self.hse)
        batch = self.load(record_workbook())
        row = next(r for r in batch.result['rows'] if r['title'] == 'Fatalities')
        self.assertIn('later figure', row['messages'][0])
        self.assertEqual(latest(Indicator.objects.get(pk=i.pk)).value, 1)

    @on(date(2026, 12, 20))
    def test_an_import_does_not_change_an_approved_plan(self, _):
        self.load(record_workbook())
        batch = self.load(record_workbook([['01', 'Medical coverage', 0.5, 1, 'Percent', '>=', 'Achieved to date', '', '', '']]))
        self.assertIn('plan is approved', self.rows(batch, 'error')[0]['messages'][0])
        self.assertEqual(Indicator.objects.get(name='Medical coverage', organization=self.org).target, 100)

    def test_formula_like_text_stays_text_on_export(self):
        y = self.year()
        self.objective(y, title='=1+1')
        content, _ = exporter.export(organization=self.org, by=self.hse, year=2027)
        self.assertEqual(load_workbook(io.BytesIO(content))['Objectives & Targets']['D31'].data_type, 's')

    def test_export_endpoint(self):
        self.load(register_workbook())
        client = client_for(self.viewer)
        self.assertEqual(client.get('/api/v1/context/export/objectives/?year=2027').status_code, 200)
        self.assertEqual(client.get('/api/v1/context/export/objectives/?blank=1').status_code, 200)
        self.assertEqual(client.get('/api/v1/context/export/objectives/?year=2031').status_code, 400)


class ApiTests(Base):

    def test_the_whole_flow_over_the_api(self):
        client = client_for(self.hse)
        with on(date(2027, 5, 10)):
            year = client.post(f'{API}/years/', {'year': 2027}, format='json').json()
            o = client.post(f'{API}/', {'year': year['id'], 'title': 'PPE', 'weight': '100'}, format='json').json()
            url = f"{API}/{o['id']}"
            o = client.post(f'{url}/indicators/', {'name': 'Available', 'target': '95'}, format='json').json()
            o = client.post(f'{url}/steps/', {'action': 'Approve list', 'due_date': '2027-03-31'}, format='json').json()
            self.assertTrue(o['steps'][0]['overdue'])
            approved = client.post(f"{API}/years/{year['id']}/approve/", {
                'approved_by_name': 'MD', 'approved_on': '2027-01-04', 'evidence': 'Minutes'}, format='json')
            self.assertEqual(approved.json()['status'], 'approved')
            refused = client.patch(f'{url}/', {'target': 'x'}, format='json')
            self.assertEqual((refused.status_code, 'reason' in refused.json()['detail']), (400, True))
            self.assertEqual(client.patch(f'{url}/', {'target': 'x', 'reason': 'MD agreed'}, format='json').status_code, 200)
            scored = client.post(f'{url}/score/', {'quarter': 1, 'score': 3, 'evidence': 'Checks'}, format='json').json()
            self.assertEqual(scored['scores']['1']['meaning'], 'Action taken and effective')
            self.assertEqual(client.get(f"{API}/years/{year['id']}/").json()['quarters']['Q1']['percent'], 100.0)
            part = o['indicators'][0]['id']
            self.assertEqual(client.delete(f'{API}/indicators/{part}/', {'reason': 'Merged'}, format='json').json()['indicators'], [])

    def test_access(self):
        with on(date(2027, 5, 10)):
            o = self.objective(self.year())
            i, s = self.indicator(o), save_step(objective=o, data={'action': 'x'}, by=self.hse)
        writes = [('patch', f'{API}/indicators/{i.id}/', {'notes': 'x'}), ('patch', f'{API}/steps/{s.id}/', {'timing': 'x'}),
                  ('post', f'{API}/indicators/{i.id}/measure/', {'period': 'Q1', 'value': 1, 'evidence': 'x'}),
                  ('delete', f'{API}/steps/{s.id}/', {})]
        outsider = make_member(make_org('elsewhere'), 'hse_manager', 'otto-obj')
        for method, url, data in writes:
            with self.subTest(url):
                self.assertEqual(getattr(client_for(self.viewer), method)(url, data, format='json').status_code, 403)
                self.assertEqual(getattr(client_for(outsider), method)(url, data, format='json').status_code, 404)
        self.assertEqual(client_for(self.staff).get(f'{API}/years/').status_code, 403)
        self.assertEqual(client_for(self.viewer).get(f'{API}/years/').status_code, 200)
        with self.assertRaisesMessage(ContextServiceError, 'HSE Manager'):
            save_step(objective=o, data={'action': 'x'}, by=self.viewer)

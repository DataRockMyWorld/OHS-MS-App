"""
Export of one year's objectives in its GPS workbook layout: the 2027 register
(cover block, one table with Q1–Q4, Score Table) or the 2026 performance record
(cover, management summary, plan). Both carry the performance monitoring sheet
(with the workbook's assessment formula) and the programme implementation sheet,
so an exported file imports back unchanged. Columns the app adds follow the
workbook's own in a lighter shade. Every recorded figure is listed on a last
sheet for reading. With blank=True it is a template.
"""
import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from apps.context.exporter import APP_FILL, BOX, HEADER_FILL, NAVY, TONE_FILL, WHITE_BOLD, WRAP
from apps.context.services import ContextServiceError
from .constants import DOCUMENT_NUMBER, SCORES, Assessment, Layout, Result, StepStatus, Unit
from .models import Indicator, Objective, ObjectiveYear, ProgrammeStep
from .services import latest, live

REGISTER = [('Sr No', 7), ('Description of Objectives', 42), ('Present Status', 30), ('Set Target', 34), ('Time Frame', 20),
            ('Derived From', 28), ('Legal & Other Objectives', 28), ('Action', 60), ('Responsibility', 24), ('Budget', 18),
            ('Remark', 30), ('Key Performance Criteria', 30), ('Expected Results based on Planned Actions & Mitigations', 30),
            ('Weight', 9), ('Q1', 6), ('Q2', 6), ('Q3', 6), ('Q4', 6), ('Overall Target', 24),
            ('Referenced Documented Evidence of Review', 34), ('Result', 28)]
REGISTER_APP = [(f'Q{q} EVIDENCE', 24) for q in (1, 2, 3, 4)]
PLAN = [('ID', 7), ('Objective', 34), ('Baseline', 26), ('Target', 34), ('Basis', 26), ('Responsibility', 24),
        ('Planned programme', 40), ('Expected outcome', 30), ('Time frame / due date', 20), ('Monitoring frequency', 22),
        ('KPI / evaluation method', 34), ('Resources / feasibility', 28), ('SMART assessment', 30),
        ('Evidence reference (type; specific ID pending)', 30)]
SUMMARY = [('ID', 7), ('Objective', 34), ('Weight', 9), ('Target assessment', 20), ('Management evaluation', 50),
           ('Evidence to retrieve', 34), ('Owner', 26)]
SUMMARY_APP = [('WHAT HAPPENS NEXT', 34), ('APP OWNER', 26)]
MONITORING = [('ID', 7), ('Indicator', 36), ('Target', 10), ('Actual', 10), ('Unit', 10), ('Rule', 7), ('Assessment', 22),
              ('Period', 18), ('Evidence source', 28), ('Notes', 44)]
MONITORING_APP = [('NO', 6), ('FIGURE FROM', 24), ('ACTUAL FOR', 11), ('ACTUAL AS OF', 13), ('ACTUAL EVIDENCE', 30),
                  ('ACTUAL NOTE', 30), ('OVERRIDE REASON', 30)]
STEPS = [('ID', 7), ('Activity', 50), ('Original timing', 18), ('Implementation status', 20),
         ('Reported progress / effectiveness evidence', 40), ('Evidence to retrieve', 32)]
STEPS_APP = [('NO', 6), ('DUE DATE', 13), ('RESPONSIBLE', 24)]
FORMULA = ('=IF(C{r}="","Not scored",IF(D{r}="","Insufficient evidence",IF(OR(AND(F{r}=">=",D{r}>=C{r}),'
           'AND(F{r}="<=",D{r}<=C{r}),AND(F{r}="<",D{r}<C{r})),"Achieved to date","Not achieved")))')
PERCENT = '0.##%'


def _put(ws, row, column, value, formula=False):
    c = ws.cell(row=row, column=column, value=value if value != '' else None)
    if isinstance(value, str) and value and not formula:
        c.data_type = 's'  # text that starts with '=' stays text
    c.alignment, c.border = WRAP, BOX
    if hasattr(value, 'year'):
        c.number_format = 'DD/MM/YYYY'
    return c


def _table(ws, header_row, first_col, columns, app, rows):
    for i, (label, width) in enumerate(columns + app):
        c = ws.cell(row=header_row, column=first_col + i, value=label)
        c.fill, c.font, c.border = HEADER_FILL if i < len(columns) else APP_FILL, WHITE_BOLD, BOX
        c.alignment = Alignment(wrap_text=True, vertical='center')
        ws.column_dimensions[get_column_letter(first_col + i)].width = width
    for r, values in enumerate(rows, start=header_row + 1):
        for i, value in enumerate(values):
            _put(ws, r, first_col + i, value)
    ws.freeze_panes = ws.cell(row=header_row + 1, column=first_col + 2)


def _list(ws, column, first, last, values):
    dv = DataValidation(type='list', formula1='"' + ','.join(str(v) for v in values) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f'{column}{first}:{column}{max(last, first) + 50}')


def _title(ws, cell, text, size=14):
    ws[cell] = text
    ws[cell].font = Font(bold=True, size=size, color=NAVY)


def _fraction(value, percent=True):
    return None if value is None else float(value) / 100 if percent else float(value)


def _actions(o, steps):
    return '\n'.join(f'{s.number}. {s.action}' for s in steps) or o.programme


def _control(year: ObjectiveYear | None, number: int, org):
    approval = f'{year.approved_on:%d/%m/%Y}' if year and year.approved_on else 'Pending'
    get = lambda f: getattr(year, f) if year else ''  # noqa: E731
    return {
        'org': org.name.upper(), 'title': f'OHS OBJECTIVES, TARGETS & PROGRAMS – {number}',
        'document': f"Document number: {get('document_number') or DOCUMENT_NUMBER}", 'revision': f"Revision: {get('revision')}",
        'prepared': f"Prepared by: {get('prepared_by')}", 'checked': f"Checked by: {get('checked_by')}",
        'approved': f"Approved by: {get('approved_by_name') or get('approver')}", 'approval': f'Approval date: {approval}',
        'status': f"Status: {year.get_status_display() if year else 'Template'}", 'note': get('reporting_note'),
    }


def _register_sheet(wb, c, objectives, steps):
    ws = wb.active
    ws.title = 'Objectives & Targets'
    _title(ws, 'C2', c['org'], 16)
    _title(ws, 'C18', c['title'])
    for cell, key in (('C19', 'document'), ('C24', 'revision'), ('D24', 'prepared'), ('E24', 'checked'), ('F24', 'approved'),
                      ('C26', 'approval'), ('D26', 'status')):
        ws[cell] = c[key]
    ws['C27'] = 'Uncontrolled if printed.'
    rows = []
    for o in objectives:
        scores = {s.quarter: s for s in o.scores.all()}
        rows.append([o.number, o.title, o.present_status, o.target, o.time_frame, o.derived_from, o.legal_refs,
                     _actions(o, steps[o.pk]), o.responsibility, o.budget, o.remark, o.criteria, o.expected_results,
                     _fraction(o.weight), *[scores[q].score if q in scores else None for q in (1, 2, 3, 4)],
                     o.overall_target, o.evidence_reference, o.result,
                     *[scores[q].evidence if q in scores else None for q in (1, 2, 3, 4)]])
    _table(ws, 30, 3, REGISTER, REGISTER_APP, rows)
    last = 30 + len(rows)
    for r in range(31, last + 1):
        ws.cell(row=r, column=16).number_format = PERCENT
        for col in range(17, 21):
            score = ws.cell(row=r, column=col).value
            if score is not None:
                ws.cell(row=r, column=col).fill = TONE_FILL['low' if score == 3 else 'medium' if score == 2 else 'high']
    for col in 'QRST':
        _list(ws, col, 31, last, SCORES)
    table = wb.create_sheet('Score Table')
    _title(table, 'C3', 'Quarterly Score')
    table['B5'], table['C5'] = 'Score', 'Meaning'
    for r, (score, meaning) in enumerate(SCORES.items(), start=6):
        table[f'B{r}'], table[f'C{r}'] = score, meaning
    table.column_dimensions['C'].width = 40


def _record_sheets(wb, c, objectives):
    ws = wb.active
    ws.title = 'Cover'
    _title(ws, 'A2', c['org'], 16)
    _title(ws, 'A12', c['title'])
    for row, key in ((14, 'document'), (16, 'note'), (23, 'revision'), (24, 'prepared'), (25, 'checked'), (26, 'approved'),
                     (27, 'approval'), (28, 'status')):
        ws[f'A{row}'] = c[key]
    ws['A29'] = 'Uncontrolled if printed.'
    ws.column_dimensions['A'].width = 90
    ws = wb.create_sheet('Objectives plan')
    _title(ws, 'A1', 'Objectives | planning record')
    _table(ws, 3, 1, PLAN, [], [[f'{o.number:02d}', o.title, o.present_status, o.target, o.derived_from, o.responsibility,
                                 o.programme, o.expected_results, o.time_frame, o.monitoring_frequency, o.criteria, o.budget,
                                 o.smart_assessment, o.evidence_reference] for o in objectives])


def _summary_sheet(wb, objectives):
    ws = wb.create_sheet('Management summary')
    _title(ws, 'A1', 'Objectives review')
    _table(ws, 3, 1, SUMMARY, SUMMARY_APP, [[
        f'{o.number:02d}', o.short_title or o.title, _fraction(o.weight), o.get_assessment_display() if o.assessment else '',
        o.evaluation, o.evidence_to_retrieve, o.review_owner, o.follow_up, o.owner.email if o.owner else ''] for o in objectives])
    last = 3 + len(objectives)
    for r in range(4, last + 1):
        ws.cell(row=r, column=3).number_format = PERCENT
    ws.cell(row=last + 1, column=2, value='Weights total')
    ws.cell(row=last + 1, column=3, value=f'=SUM(C4:C{max(last, 4)})').number_format = PERCENT
    _list(ws, 'D', 4, last, Assessment.labels)


def _monitoring_sheet(wb, objectives, indicators):
    ws = wb.create_sheet('Performance monitoring')
    _title(ws, 'A1', 'Performance monitoring | target versus actual')
    pairs = [(o, i) for o in objectives for i in indicators[o.pk]]
    rows = []
    for o, i in pairs:
        m, pct = latest(i), i.unit == Unit.PERCENT
        rows.append([f'{o.number:02d}', i.name, _fraction(i.target, pct), _fraction(m.value if m else None, pct),
                     i.get_unit_display(), i.rule if i.target is not None else '', '', i.period_note, i.evidence_source, i.notes,
                     i.number, i.get_source_display(), m.period if m else '', m.as_of if m else None, m.evidence if m else '',
                     m.note if m else '', i.override_reason])
    _table(ws, 3, 1, MONITORING, MONITORING_APP, rows)
    for r, (_, i) in enumerate(pairs, start=4):
        if i.unit == Unit.PERCENT:
            ws.cell(row=r, column=3).number_format = ws.cell(row=r, column=4).number_format = PERCENT
        if i.reference_label or i.override:
            _put(ws, r, 7, i.reference_label or Result(i.override).label)
        else:
            _put(ws, r, 7, FORMULA.format(r=r), formula=True)
    _list(ws, 'E', 4, 3 + len(rows), Unit.labels)
    _list(ws, 'F', 4, 3 + len(rows), ['>=', '<=', '<'])


def _steps_sheet(wb, objectives, steps):
    ws = wb.create_sheet('Programme implementation')
    _title(ws, 'A1', 'Programme implementation | activities')
    ws['A2'] = 'Completion is distinct from effectiveness.'
    rows = [[f'{o.number:02d}', s.action, s.timing, s.get_status_display(), s.progress, s.evidence, s.number, s.due_date,
             s.responsible] for o in objectives for s in steps[o.pk]]
    _table(ws, 4, 1, STEPS, STEPS_APP, rows)
    _list(ws, 'D', 5, 4 + len(rows), StepStatus.labels)


def _figures_sheet(wb, objectives, indicators):
    ws = wb.create_sheet('All figures (not read)')
    _title(ws, 'A1', 'Every figure recorded, for reading; an import does not use this sheet')
    _table(ws, 3, 1, [('Objective', 14), ('Indicator', 44), ('For', 9), ('As of', 13), ('Figure', 11), ('Evidence given', 40),
                      ('Comment', 34), ('Recorded by', 24)], [],
           [[o.ref, i.name, m.period, m.as_of, float(m.value), m.evidence, m.note, m.recorded_by.full_name]
            for o in objectives for i in indicators[o.pk] for m in i.measurements.all()])


def export(*, organization, by, year: int | None = None, blank: bool = False) -> tuple[bytes, str]:
    today = timezone.localdate()
    years = ObjectiveYear.objects.filter(organization=organization)
    entry = years.filter(year=year).first() if year else years.first()
    if entry is None and not blank:
        raise ContextServiceError(f'There is no {year} objectives register.' if year else 'There is no objectives register yet.')
    number = year or (entry.year if entry else today.year)
    if blank:
        entry = None
    objectives = [] if blank else list(live(Objective, organization.pk).filter(year=entry)
                                       .select_related('owner').prefetch_related('scores'))
    steps, indicators = {o.pk: [] for o in objectives}, {o.pk: [] for o in objectives}
    for s in live(ProgrammeStep, organization.pk).filter(objective__in=objectives):
        steps[s.objective_id].append(s)
    for i in live(Indicator, organization.pk).filter(objective__in=objectives).prefetch_related('measurements__recorded_by'):
        indicators[i.objective_id].append(i)
    wb, control = Workbook(), _control(entry, number, organization)
    if entry is not None and entry.layout == Layout.RECORD:
        _record_sheets(wb, control, objectives)
    else:
        _register_sheet(wb, control, objectives, steps)
    _summary_sheet(wb, objectives)
    _monitoring_sheet(wb, objectives, indicators)
    _steps_sheet(wb, objectives, steps)
    if not blank:
        _figures_sheet(wb, objectives, indicators)
    out = io.BytesIO()
    wb.save(out)
    kind = 'Template' if blank else f'{today:%Y-%m-%d}'
    return out.getvalue(), f'{DOCUMENT_NUMBER}_Objectives_{number}_{kind}.xlsx'

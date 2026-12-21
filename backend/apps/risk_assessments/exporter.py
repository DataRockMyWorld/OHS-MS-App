"""
Export of the HIRA in the layout of the approved register GPS-HSF-612-001:
cover (document control), START HERE, the 5 × 5 matrix, one activity tab per
assessment area ("A - Field & Station" …) with the workbook's 23 columns,
rating formulas and conditional-format colours, then PROCESS & SOURCE MAP and
VALIDATION ACTIONS. The app's columns (previous ID, severity basis,
acceptance, owner, next review) follow column W, so an exported file imports
back unchanged. With blank=True it is a template.
"""
import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from apps.context.constants import EFFECT_LABELS, PROBABILITY_LABELS
from apps.context.services import bands, matrix
from .constants import BAND_FILL, RATING_FILL, Acceptance
from apps.context.constants import Register
from apps.context.exporter import _cover
from .models import HazardAssessment, ValidationAction
from .services import live_hazards

NAVY = '17324D'
HEAD = PatternFill('solid', fgColor='244C70')
APP_HEAD = PatternFill('solid', fgColor='5B7FA6')
THIN = Side(style='thin', color='9AA5B1')
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical='top')
WHITE = Font(bold=True, color='FFFFFF')

GPS_COLUMNS = [
    ('Master ID', 14), ('Category', 22), ('Source area', 16), ('Source reference', 11), ('Activity / location', 24),
    ('Hazard', 22), ('Event / exposure', 30), ('Causes / triggers', 26), ('Human consequences', 24),
    ('Persons / functions exposed', 24), ('Initial P', 8), ('Initial E', 8), ('Initial rating', 9),
    ('Existing preventive controls (reported)', 30), ('Existing protective controls (reported)', 26),
    ('Current or forecast residual P', 10), ('Residual E', 8), ('Residual rating', 9), ('Risk band', 11),
    ('Additional controls / actions', 36), ('Action owner', 20), ('Status / verification', 26), ('Original source', 26),
]
APP_COLUMNS = [('Previous ID', 10), ('Severity basis', 24), ('Acceptance', 22), ('Acceptance note', 26),
               ('Owner', 24), ('Next review', 12)]
HEADER_ROW = 4
FIRST = HEADER_ROW + 1


def _fill(rgb):
    return PatternFill('solid', fgColor=rgb, bgColor=rgb)


def _bounds(lookup) -> dict[str, tuple[int, int]]:
    """Score range of each tone, for the conditional formats (the workbook formats by score)."""
    ranges: dict[str, list[int]] = {}
    for (p, e), band in lookup.items():
        ranges.setdefault(band.tone, []).append(p * e)
    return {tone: (min(v), max(v)) for tone, v in ranges.items()}


def _start(wb, org, by, lookup):
    ws = wb.create_sheet('START HERE')
    ws['A1'] = f'{org.name.upper()}  |  CONSOLIDATED ACTIVITY-BASED OH&S HIRA'
    ws['A1'].font = Font(bold=True, size=14, color=NAVY)
    legend = '; '.join(f'{b.label} {lo}–{hi}' for b in bands(org.id) for tone, (lo, hi) in _bounds(lookup).items()
                       if tone == b.tone)
    rows = [
        ('Document', 'GPS-HSF-612-001 — exported from GPS OHS'),
        ('Assessment basis', 'Human injury and ill-health; Probability × Effect (5×5)'),
        ('Activity tabs', '; '.join(f'{a.code} - {a.title}' for a in HazardAssessment.objects.filter(organization=org, is_deleted=False))),
        ('Control rule', 'Reported existing controls require verification; proposed controls do not count as implemented.'),
        ('Risk methodology', f'Probability (1–5) × Likely Effect (1–5); {legend}. The band of each cell is set in the app.'),
        ('Residual ratings', 'Indicative until the existing controls are verified (column-level detail in the app).'),
        ('Exported', f'{timezone.localtime():%d %b %Y %H:%M} by {by.full_name}'),
        ('Re-import', 'Rows are matched on Master ID; only the columns present change; rows missing from the file are '
                      'not deleted.'),
    ]
    for i, (k, v) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v).alignment = WRAP
    ws.column_dimensions['A'].width, ws.column_dimensions['B'].width = 22, 110


def _matrix(wb, org, lookup):
    ws = wb.create_sheet('GPS 5x5 RISK MATRIX')
    ws['A1'] = 'GPS OH&S RISK MATRIX  |  Probability × Effect'
    ws['A1'].font = Font(bold=True, size=13, color=NAVY)
    ws['A4'] = 'Effect / Probability'
    for p in range(1, 6):
        c = ws.cell(row=4, column=1 + p, value=p)
        c.fill, c.font = HEAD, WHITE
    for row, e in enumerate(range(5, 0, -1), start=5):
        ws.cell(row=row, column=1, value=e).font = Font(bold=True)
        for p in range(1, 6):
            c = ws.cell(row=row, column=1 + p, value=p * e)
            c.fill, c.border, c.alignment = _fill(RATING_FILL.get(lookup[(p, e)].tone, 'FFFFFF')), BOX, Alignment(horizontal='center')
    ws.cell(row=12, column=1, value='Rating').fill = HEAD
    ws.cell(row=12, column=2, value='Classification').fill = HEAD
    ws.cell(row=12, column=3, value='Action guidance').fill = HEAD
    for c in ('A12', 'B12', 'C12'):
        ws[c].font = WHITE
    bounds = _bounds(lookup)
    for i, band in enumerate(bands(org.id), start=13):
        lo, hi = bounds.get(band.tone, ('', ''))
        for col, value in enumerate((f'{lo}–{hi}', band.label, band.guidance), start=1):
            c = ws.cell(row=i, column=col, value=value)
            c.fill = _fill(RATING_FILL.get(band.tone, 'FFFFFF'))  # legend in the same colour as its cells
    ws.cell(row=18, column=1, value='Probability').fill = HEAD
    ws.cell(row=25, column=1, value='Likely Effect').fill = HEAD
    for n in range(1, 6):
        ws.cell(row=18 + n, column=1, value=n)
        ws.cell(row=18 + n, column=2, value=PROBABILITY_LABELS[n])
        ws.cell(row=25 + n, column=1, value=n)
        ws.cell(row=25 + n, column=2, value=EFFECT_LABELS[n])
    ws.column_dimensions['A'].width, ws.column_dimensions['C'].width = 20, 60


def _sheet(wb, area, hazards, lookup):
    last_gps = get_column_letter(len(GPS_COLUMNS))
    ws = wb.create_sheet(f'{area.code} - {area.title}'[:31])
    ws['A1'] = f'GPS CONSOLIDATED HIRA  |  {area.code} - {area.title.upper()}'
    ws['A1'].font = Font(bold=True, size=13, color=NAVY)
    ws['A2'] = area.note or (f'{len(hazards)} entries  |  5×5 GPS matrix  |  initial & residual scores provisional for '
                             'validation  |  existing controls require evidence')
    ws['A2'].alignment = WRAP
    ws.merge_cells(f'A2:{last_gps}2')
    for i, (name, width) in enumerate(GPS_COLUMNS + APP_COLUMNS, start=1):
        c = ws.cell(row=HEADER_ROW, column=i, value=name)
        c.fill = HEAD if i <= len(GPS_COLUMNS) else APP_HEAD
        c.font, c.alignment, c.border = WHITE, Alignment(wrap_text=True, vertical='center'), BOX
        ws.column_dimensions[get_column_letter(i)].width = width
    r = FIRST
    for h in hazards:
        values = [
            h.ref, h.category, h.source_area, h.source_ref, h.activity, h.hazard, h.hazardous_event, h.causes,
            h.consequences, h.persons_exposed, h.initial_probability, h.initial_effect,
            f'=IF(AND(ISNUMBER(K{r}),ISNUMBER(L{r})),K{r}*L{r},"")', h.preventive_controls, h.protective_controls,
            h.residual_probability, h.residual_effect, f'=IF(AND(ISNUMBER(P{r}),ISNUMBER(Q{r})),P{r}*Q{r},"")', None,
            h.further_controls, h.responsible_function, h.review_status, h.original_source,
            h.previous_ref, h.severity_basis, Acceptance(h.acceptance).label if h.acceptance else '', h.acceptance_note,
            h.owner.email if h.owner else '', h.review_due,
        ]
        for i, v in enumerate(values, start=1):
            c = ws.cell(row=r, column=i, value=v)
            c.alignment, c.border = WRAP, BOX
        # The band column states the band of the residual cell, as set in the app's matrix.
        p, e = h.residual_probability, h.residual_effect
        ws.cell(row=r, column=19, value=lookup[(p, e)].label if p and e else 'Not scored')
        for col, (pp, ee), fills in ((13, (h.initial_probability, h.initial_effect), RATING_FILL),
                                     (18, (p, e), RATING_FILL), (19, (p, e), BAND_FILL)):
            if pp and ee:
                ws.cell(row=r, column=col).fill = _fill(fills.get(lookup[(pp, ee)].tone, 'FFFFFF'))
        ws.cell(row=r, column=len(GPS_COLUMNS) + 6).number_format = 'DD/MM/YYYY'
        r += 1
    last = max(r - 1, FIRST)
    for (lo, hi), tone in ((b, t) for t, b in _bounds(lookup).items()):
        for col in ('M', 'R'):
            ws.conditional_formatting.add(f'{col}{FIRST}:{col}{last}', CellIsRule(
                operator='between', formula=[str(lo), str(hi)], fill=_fill(RATING_FILL.get(tone, 'FFFFFF'))))
        ws.conditional_formatting.add(f'S{FIRST}:S{last}', FormulaRule(
            formula=[f'AND(ISNUMBER($R{FIRST}),$R{FIRST}>={lo},$R{FIRST}<={hi})'], fill=_fill(BAND_FILL.get(tone, 'FFFFFF'))))
    dv = DataValidation(type='list', formula1='"1,2,3,4,5"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f'K{FIRST}:L{last + 100}')
    dv.add(f'P{FIRST}:Q{last + 100}')
    acc = DataValidation(type='list', formula1='"' + ','.join(label for _, label in Acceptance.choices) + '"', allow_blank=True)
    ws.add_data_validation(acc)
    acc.add(f'Z{FIRST}:Z{last + 100}')
    ws.freeze_panes = f'B{FIRST}'


def _source_map(wb, areas, hazards):
    """Derived from the tabs (the workbook's traceability view); skipped on import."""
    ws = wb.create_sheet('PROCESS & SOURCE MAP')
    ws['A1'] = 'SOURCE TRACEABILITY AND CROSS-FUNCTIONAL PROCESS MAP'
    ws['A1'].font = Font(bold=True, size=13, color=NAVY)
    names = {a.id: f'{a.code} - {a.title}' for a in areas}
    for i, (name, width) in enumerate([('HIRA ID', 14), ('Activity category tab', 24), ('Original source area', 20),
                                       ('Source reference', 12), ('Persons / functions exposed', 36),
                                       ('Original source', 44)], start=1):
        c = ws.cell(row=3, column=i, value=name)
        c.fill, c.font, c.border = HEAD, WHITE, BOX
        ws.column_dimensions[get_column_letter(i)].width = width
    for r, h in enumerate(sorted(hazards, key=lambda x: x.ref), start=4):
        for i, v in enumerate((h.ref, names.get(h.assessment_id, ''), h.source_area, h.source_ref, h.persons_exposed,
                               h.original_source), start=1):
            c = ws.cell(row=r, column=i, value=v)
            c.alignment, c.border = WRAP, BOX


def _validation(wb, org, blank: bool):
    ws = wb.create_sheet('VALIDATION ACTIONS')
    ws['A1'] = 'ASSESSMENT VALIDATION AND CONTROL EVIDENCE'
    ws['A1'].font = Font(bold=True, size=13, color=NAVY)
    for i, (name, width) in enumerate([('#', 6), ('Area', 22), ('Required action', 60), ('Owner', 28),
                                       ('Status', 12), ('Verification note', 44)], start=1):
        c = ws.cell(row=3, column=i, value=name)
        c.fill, c.font, c.border = HEAD, WHITE, BOX
        ws.column_dimensions[get_column_letter(i)].width = width
    items = [] if blank else ValidationAction.objects.filter(organization=org)
    for r, v in enumerate(items, start=4):
        for i, value in enumerate((v.number, v.area, v.action, v.owner, v.get_status_display(), v.note), start=1):
            c = ws.cell(row=r, column=i, value=value)
            c.alignment, c.border = WRAP, BOX


def export(*, organization, by, blank: bool = False) -> tuple[bytes, str]:
    lookup = matrix(organization.id)
    wb = Workbook()
    _cover(wb, Register.HIRA, organization, by, None)
    _start(wb, organization, by, lookup)
    _matrix(wb, organization, lookup)
    areas = list(HazardAssessment.objects.filter(organization=organization, is_deleted=False))
    hazards = [] if blank else list(live_hazards(organization.id).select_related('owner'))
    for area in areas:
        _sheet(wb, area, [h for h in hazards if h.assessment_id == area.id], lookup)
    _source_map(wb, areas, hazards)
    _validation(wb, organization, blank)
    buffer = io.BytesIO()
    wb.save(buffer)
    stamp = 'template' if blank else timezone.localdate().strftime('%Y%m%d')
    return buffer.getvalue(), f'GPS-HSF-612-001_HIRA_{stamp}.xlsx'

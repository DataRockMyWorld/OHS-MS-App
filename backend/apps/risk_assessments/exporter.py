"""
Export of the HIRA in the GPS workbook layout (Operations Rev02): START HERE,
the 5 × 5 matrix, then one sheet per assessment area with the same columns,
rating formulas and conditional-format colours (rating cells green / yellow /
red, band cells in the lighter tints). The app's columns (entry ID, persons
exposed, acceptance …) follow column R, so an exported file imports back
unchanged. With blank=True it is a template.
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
from .models import HazardAssessment
from .services import live_hazards

NAVY = '17324D'
HEAD = PatternFill('solid', fgColor='244C70')
APP_HEAD = PatternFill('solid', fgColor='5B7FA6')
THIN = Side(style='thin', color='9AA5B1')
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical='top')
WHITE = Font(bold=True, color='FFFFFF')

GPS_COLUMNS = [
    ('Ref (source)', 10), ('Location / Activity', 22), ('Hazard', 22), ('Hazardous Event / Exposure', 30),
    ('Causes / Triggers', 26), ('Human Injury or Ill Health Consequences', 26), ('Initial Probability (1–5)', 11),
    ('Initial Effect (1–5)', 11), ('Initial Rating', 10), ('Existing Preventive Controls', 30),
    ('Existing Protective Controls', 28), ('Residual Probability (1–5)', 11), ('Residual Effect (1–5)', 11),
    ('Residual Rating', 10), ('Risk Band', 12), ('Further Controls / Action', 36), ('Responsible Function', 20),
    ('Review Status', 24),
]
APP_COLUMNS = [('ENTRY ID', 10), ('PERSONS EXPOSED', 24), ('SEVERITY BASIS', 24), ('ACCEPTANCE', 22),
               ('ACCEPTANCE NOTE', 26), ('OWNER', 24), ('NEXT REVIEW', 12)]


def _fill(rgb):
    return PatternFill('solid', fgColor=rgb, bgColor=rgb)


def _bounds(lookup) -> dict[str, tuple[int, int]]:
    """Score range of each tone, for the conditional formats (the workbook formats by score)."""
    ranges: dict[str, list[int]] = {}
    for (p, e), band in lookup.items():
        ranges.setdefault(band.tone, []).append(p * e)
    return {tone: (min(v), max(v)) for tone, v in ranges.items()}


def _start(wb, org, by, lookup):
    ws = wb.active
    ws.title = 'START HERE - OH&S'
    ws['A1'] = f'{org.name.upper()} | CONSOLIDATED HUMAN OH&S HIRA'
    ws['A1'].font = Font(bold=True, size=14, color=NAVY)
    legend = '; '.join(f'{b.label} {lo}–{hi}' for b in bands(org.id) for tone, (lo, hi) in _bounds(lookup).items()
                       if tone == b.tone)
    rows = [
        ('Document', 'GPS HIRA — exported from GPS OHS'),
        ('Scope', 'Risk of injury and ill health to people only.'),
        ('Active assessments', '; '.join(a.title for a in HazardAssessment.objects.filter(organization=org, is_deleted=False))),
        ('Risk methodology', f'Probability (1–5) × Likely Effect (1–5); {legend}. The band of each cell is set in the app.'),
        ('Residual ratings', 'Indicative until the existing controls are verified (column-level detail in the app).'),
        ('Exported', f'{timezone.localtime():%d %b %Y %H:%M} by {by.full_name}'),
        ('Re-import', 'Rows are matched on ENTRY ID; only the columns present change; rows missing from the file are '
                      'not deleted.'),
    ]
    for i, (k, v) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v).alignment = WRAP
    ws.column_dimensions['A'].width, ws.column_dimensions['B'].width = 22, 110


def _matrix(wb, org, lookup):
    ws = wb.create_sheet('GPS OH&S 5x5 Matrix')
    ws['A1'] = 'GPS OH&S RISK ASSESSMENT MATRIX (HUMAN CONSEQUENCES ONLY)'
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
    ws = wb.create_sheet(f'OH&S {area.title}'[:31])
    ws['A1'] = f'OH&S {area.title.upper()} | HUMAN OH&S HAZARD IDENTIFICATION AND RISK ASSESSMENT'
    ws['A1'].font = Font(bold=True, size=13, color=NAVY)
    ws.merge_cells('A1:R2')
    ws['A3'] = area.note or ('Initial and residual ratings are indicative for validation; proposed actions are not '
                             'credited as existing controls.')
    ws['A3'].alignment = WRAP
    ws.merge_cells('A3:R3')
    for i, (name, width) in enumerate(GPS_COLUMNS + APP_COLUMNS, start=1):
        c = ws.cell(row=5, column=i, value=name)
        c.fill = HEAD if i <= len(GPS_COLUMNS) else APP_HEAD
        c.font, c.alignment, c.border = WHITE, Alignment(wrap_text=True, vertical='center'), BOX
        ws.column_dimensions[get_column_letter(i)].width = width
    r = 6
    for h in hazards:
        values = [
            h.source_ref, h.activity, h.hazard, h.hazardous_event, h.causes, h.consequences, h.initial_probability,
            h.initial_effect, f'=IF(AND(ISNUMBER(G{r}),ISNUMBER(H{r})),G{r}*H{r},"")', h.preventive_controls,
            h.protective_controls, h.residual_probability, h.residual_effect,
            f'=IF(AND(ISNUMBER(L{r}),ISNUMBER(M{r})),L{r}*M{r},"")', None, h.further_controls,
            h.responsible_function, h.review_status, h.ref, h.persons_exposed, h.severity_basis,
            Acceptance(h.acceptance).label if h.acceptance else '', h.acceptance_note,
            h.owner.email if h.owner else '', h.review_due,
        ]
        for i, v in enumerate(values, start=1):
            c = ws.cell(row=r, column=i, value=v)
            c.alignment, c.border = WRAP, BOX
        # The band column states the band of the residual cell, as set in the app's matrix.
        p, e = h.residual_probability, h.residual_effect
        ws.cell(row=r, column=15, value=lookup[(p, e)].label if p and e else 'Not scored')
        for col, (pp, ee), fills in ((9, (h.initial_probability, h.initial_effect), RATING_FILL),
                                     (14, (p, e), RATING_FILL), (15, (p, e), BAND_FILL)):
            if pp and ee:
                ws.cell(row=r, column=col).fill = _fill(fills.get(lookup[(pp, ee)].tone, 'FFFFFF'))
        ws.cell(row=r, column=25).number_format = 'DD/MM/YYYY'
        r += 1
    last = max(r - 1, 6)
    for (lo, hi), tone in ((b, t) for t, b in _bounds(lookup).items()):
        for col in ('I', 'N'):
            ws.conditional_formatting.add(f'{col}6:{col}{last}', CellIsRule(
                operator='between', formula=[str(lo), str(hi)], fill=_fill(RATING_FILL.get(tone, 'FFFFFF'))))
        ws.conditional_formatting.add(f'O6:O{last}', FormulaRule(
            formula=[f'AND(ISNUMBER($N6),$N6>={lo},$N6<={hi})'], fill=_fill(BAND_FILL.get(tone, 'FFFFFF'))))
    dv = DataValidation(type='list', formula1='"1,2,3,4,5"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f'G6:H{last + 100}')
    dv.add(f'L6:M{last + 100}')
    acc = DataValidation(type='list', formula1='"' + ','.join(label for _, label in Acceptance.choices) + '"', allow_blank=True)
    ws.add_data_validation(acc)
    acc.add(f'V6:V{last + 100}')
    ws.freeze_panes = 'D6'


def export(*, organization, by, blank: bool = False) -> tuple[bytes, str]:
    lookup = matrix(organization.id)
    wb = Workbook()
    _start(wb, organization, by, lookup)
    _matrix(wb, organization, lookup)
    areas = list(HazardAssessment.objects.filter(organization=organization, is_deleted=False))
    hazards = [] if blank else list(live_hazards(organization.id).select_related('owner'))
    for area in areas:
        _sheet(wb, area, [h for h in hazards if h.assessment_id == area.id], lookup)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue(), f'GPS_HIRA_{"template" if blank else timezone.localdate().strftime("%Y%m%d")}.xlsx'

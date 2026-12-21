"""
Export of the registers in the GPS workbook layout (GPS-HSF-410-001, -420-001,
-610-001): cover page, the same data sheets and column headings, section rows,
status and score drop-downs, and the rating formulas. Columns the app adds
(HSP-400 details, owner, review date …) follow the GPS columns under their own
heading, so an exported file imports back unchanged. With no rows it is a blank
template.
"""
import io

from datetime import date

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .constants import (
    EFFECT_LABELS, PROBABILITY_LABELS, REGISTER_DOCUMENT_NUMBERS, EngagementPriority, Effectiveness, EntryStatus,
    ImportStatus, OpportunityDecision, OpportunityPriority, Register, Scope, Swot,
)
from .models import ContextIssue, ImportBatch, InterestedParty, RiskOrOpportunity
from .services import bands, live, matrix

NAVY = '17324D'
HEADER_FILL = PatternFill('solid', fgColor='244C70')
APP_FILL = PatternFill('solid', fgColor='5B7FA6')
SECTION_FILL = PatternFill('solid', fgColor='D9E2EC')
TONE_FILL = {'low': PatternFill('solid', fgColor='00B050'), 'medium': PatternFill('solid', fgColor='FFFF00'),
             'high': PatternFill('solid', fgColor='FF0000')}
THIN = Side(style='thin', color='9AA5B1')
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical='top')
WHITE_BOLD = Font(bold=True, color='FFFFFF')

TITLES = {
    Register.ISSUES: 'INTERNAL & EXTERNAL ISSUES MONITORING TRACKER',
    Register.PARTIES: 'NEEDS & EXPECTATIONS OF WORKERS AND OTHER INTERESTED PARTIES',
    Register.RISKS: 'RISK AND OPPORTUNITY REGISTER ON ISSUES AND INTERESTED PARTIES',
    Register.HIRA: 'HAZARD IDENTIFICATION & RISK ASSESSMENT REGISTER',
}
CLAUSE = {Register.ISSUES: 'ISO 45001:2018 Clause 4.1', Register.PARTIES: 'ISO 45001:2018 Clause 4.2',
          Register.RISKS: 'ISO 45001:2018 Clause 6.1'}


def _date(value):
    return value if value else None


def _responsibility(entry) -> str:
    parts = []
    if entry.lead_department:
        parts.append(f'{entry.lead_department.name} (Lead)')
    parts += [d.name for d in entry.supporting_departments.all() if d != entry.lead_department]
    if entry.responsibility_note:
        parts.append(entry.responsibility_note)
    return '; '.join(parts)


def _owner(entry) -> str:
    return entry.owner.email if entry.owner else ''


def _label(choices, value) -> str:
    return dict(choices).get(value, '') if value else ''


def _cover(wb, register: str, org, by, batch: ImportBatch | None):
    """The GPS cover layout, from the register's document control, so it imports back unchanged."""
    from .control import CONTROLLED, controls
    c = controls(org.id)[register] if register in CONTROLLED else {}
    number = c.get('document_number') or (batch.document_number if batch and batch.document_number
                                          else REGISTER_DOCUMENT_NUMBERS[register])
    revision = c.get('revision') or (batch.revision if batch and batch.revision else '')
    dmy = lambda d: date.fromisoformat(d).strftime('%d.%m.%Y') if d else 'not recorded'  # noqa: E731
    ws = wb.active
    ws.title = 'Cover Page'
    ws['C4'] = org.name.upper()
    ws['C4'].font = Font(bold=True, size=16, color=NAVY)
    history = (c.get('revisions') or [])[-5:]
    for i, h in enumerate(history, start=18 - len(history)):
        for col, key in zip('CDEFGH', ('rev', 'reason', 'date', 'prepared', 'checked', 'approved')):
            value = h.get(key, '')
            if key == 'date' and value and value[:4].isdigit():
                value = dmy(value)
            ws[f'{col}{i}'] = value
    for col, text in zip('CDEFGH', ('Rev', 'Reason of Issue', 'Date', 'Prepared', 'Checked', 'Approved')):
        ws[f'{col}18'] = text
        ws[f'{col}18'].font = Font(bold=True)
    ws['C19'] = 'DOCUMENT TITLE:'
    ws['C23'] = TITLES[register]
    ws['C23'].font = Font(bold=True, size=14, color=NAVY)
    ws['C25'] = f'DOCUMENT NUMBER: {number}'
    ws['C26'] = 'DOCUMENT TYPE: OH&S REGISTER'
    if revision:
        state = 'Final — approved' if c.get('status') == 'approved' else 'Draft — not approved'
        ws['C31'] = f'Revision: {revision} | {state}'
    for col, (name, function) in zip('EGH', (('Prepared By', 'prepared'), ('Checked By', 'checked'),
                                            ('Approved by', 'approved'))):
        person = c.get({'prepared': 'prepared_by', 'checked': 'checked_by', 'approved': 'approved_by_name'}[function])
        role = c.get({'prepared': 'prepared_function', 'checked': 'checked_function', 'approved': 'approver_function'}[function])
        if person:
            ws[f'{col}31'] = f'{name}: {person}'
        if role:
            ws[f'{col}33'] = f'Function: {role}'
    if c.get('recorded'):
        ws['C32'] = f"Revision Date: {dmy(c.get('revision_date'))}"
        ws['C33'] = f"Approval date: {dmy(c.get('approved_on'))}" if c.get('approved_on') or not c.get('approval_note') \
            else c['approval_note']
    ws['C35'] = f'Exported {timezone.localtime():%d.%m.%Y %H:%M} by {by.full_name}'
    ws['C36'] = ('The app is the master copy of this register. Edit in the app, or edit this file and import it: '
                 'rows are matched on REF NO.; only the columns present change; rows missing from the file are not deleted.')
    ws['C36'].alignment = WRAP
    ws.column_dimensions['C'].width = 60
    for col in 'DEFGH':
        ws.column_dimensions[col].width = 26


def _sheet(wb, title: str, heading: str, register: str, gps: list[tuple[str, int]], app: list[tuple[str, int]]):
    ws = wb.create_sheet(title)
    ws['B2'] = heading
    ws['B2'].font = Font(bold=True, size=14, color=NAVY)
    ws['B4'] = (wb['Cover Page']['C25'].value or '').replace('DOCUMENT NUMBER: ', '') or REGISTER_DOCUMENT_NUMBERS[register]
    ws['C4'] = f'{timezone.localdate():%d %b %Y}'
    ws['D4'] = CLAUSE[register]
    for i, (name, width) in enumerate(gps + app, start=2):
        cell = ws.cell(row=6, column=i, value=name)
        cell.font, cell.alignment, cell.border = WHITE_BOLD, Alignment(wrap_text=True, vertical='center'), BOX
        cell.fill = HEADER_FILL if i - 2 < len(gps) else APP_FILL
        ws.column_dimensions[get_column_letter(i)].width = width
    if app:
        ws.cell(row=5, column=2 + len(gps), value='App fields (GPS-HSP-400 / HSP-610)').font = Font(italic=True,
                                                                                                    color='5B7FA6')
    ws.freeze_panes = 'C7'
    return ws


def _put(ws, row: int, values: list, fmt_dates=()):
    for i, value in enumerate(values, start=2):
        cell = ws.cell(row=row, column=i, value=value)
        cell.alignment, cell.border = WRAP, BOX
        if i in fmt_dates and value:
            cell.number_format = 'DD/MM/YYYY'


def _section(ws, row: int, text: str, width: int):
    ws.cell(row=row, column=2, value=text).font = Font(bold=True, color=NAVY)
    for col in range(2, 2 + width):
        ws.cell(row=row, column=col).fill = SECTION_FILL
    ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=1 + width)


def _validation(ws, formula: str, columns: list[int], last_row: int):
    dv = DataValidation(type='list', formula1=f'"{formula}"', allow_blank=True)
    ws.add_data_validation(dv)
    for col in columns:
        letter = get_column_letter(col)
        dv.add(f'{letter}7:{letter}{max(last_row, 7) + 100}')


# ── Issues (410) ────────────────────────────────────────────────────────────────

ISSUE_APP = [('SOURCE / EVIDENCE', 30), ('AFFECTED PROCESS', 22), ('OWNER', 26), ('MONITORING METHOD', 30),
             ('REVIEW DUE', 13)]


def _issues(wb, org_id, blank: bool):
    rows = [] if blank else list(live(ContextIssue, org_id).select_related('lead_department', 'owner')
                .prefetch_related('supporting_departments'))
    sections = {Scope.INTERNAL: [(Swot.STRENGTH, 'STRENGTHS'), (Swot.WEAKNESS, 'WEAKNESSES')],
                Scope.EXTERNAL: [(Swot.OPPORTUNITY, 'OPPORTUNITIES'), (Swot.THREAT, 'THREATS')]}
    for scope, sheet, heading in ((Scope.INTERNAL, 'Internal Issues - OH&S', 'INTERNAL ISSUES MONITORING TRACKER — OH&S'),
                                  (Scope.EXTERNAL, 'External Issues - OH&S', 'EXTERNAL ISSUES MONITORING TRACKER — OH&S')):
        word = 'INTERNAL' if scope == Scope.INTERNAL else 'EXTERNAL'
        gps = [('REF NO.', 10), ('DATE (DD/MM/YYYY)', 13), (f'{word} ISSUES', 45), ('EFFECT ON OHSMS', 40),
               ('ACTION', 45), ('EXPECTED RESULT / EFFECTIVENESS EVIDENCE', 38), ('FINAL STATUS (OPEN/CLOSED/NA)', 14),
               ('RESPONSIBLE DEPARTMENT(S)', 30)]
        ws = _sheet(wb, sheet, heading, Register.ISSUES, gps, ISSUE_APP)
        r = 7
        mine = [i for i in rows if i.scope == scope]
        groups = sections[scope] + [('', 'NOT CLASSIFIED')]
        other_swots = {s for s, _ in sections[scope]}
        for swot, label in groups:
            group = [i for i in mine if i.swot == swot] if swot else [i for i in mine if i.swot not in other_swots]
            if not group and not swot:
                continue
            _section(ws, r, label, len(gps))
            r += 1
            for i in group:
                _put(ws, r, [i.ref, _date(i.recorded_on), i.description, i.effect_on_ohsms, i.action, i.expected_result,
                             EntryStatus(i.status).label, _responsibility(i), i.source_evidence, i.affected_process,
                             _owner(i), i.monitoring_method, _date(i.review_due)], fmt_dates=(3, 14))
                r += 1
        _validation(ws, 'Open,Closed,NA', [8], r)


# ── Interested parties (420) ────────────────────────────────────────────────────

PARTY_GPS = [('REF NO.', 10), ('INTERESTED PARTIES', 34), ('NEEDS & EXPECTATIONS (OH&S)', 45),
             ('ISSUES RELATED TO NEEDS & EXPECTATIONS', 38), ('POSSIBLE OH&S RISK OR OPPORTUNITY', 38),
             ('LEGAL REQUIREMENTS (TO VERIFY)', 34), ('OTHER REQUIREMENTS / COMMITMENTS', 34), ('PRIORITY', 15)]
PARTY_APP = [('LEGAL VERIFIED (YES/NO)', 12), ('SOURCE', 26), ('APPLICABILITY', 26), ('DISPOSITION', 26),
             ('OWNER', 26), ('MONITORING METHOD', 28), ('REVIEW DUE', 13)]


def _parties(wb, org_id, blank: bool):
    rows = [] if blank else list(live(InterestedParty, org_id).select_related('owner'))
    for scope, sheet, heading in ((Scope.INTERNAL, 'Internal Interested Parties', 'INTERNAL INTERESTED PARTIES — OH&S NEEDS & EXPECTATIONS'),
                                  (Scope.EXTERNAL, 'External Interested Parties', 'EXTERNAL INTERESTED PARTIES — OH&S NEEDS & EXPECTATIONS')):
        ws = _sheet(wb, sheet, heading, Register.PARTIES, PARTY_GPS, PARTY_APP)
        r = 7
        for p in (p for p in rows if p.scope == scope):
            _put(ws, r, [p.ref, p.name, p.needs_expectations, p.related_issues, p.risk_or_opportunity,
                         p.legal_requirements, p.other_requirements, _label(EngagementPriority.choices, p.priority),
                         'Yes' if p.legal_verified else 'No', p.source, p.applicability, p.disposition, _owner(p),
                         p.monitoring_method, _date(p.review_due)], fmt_dates=(16,))
            r += 1
        _validation(ws, ','.join(label for _, label in EngagementPriority.choices), [9], r)
        _validation(ws, 'Yes,No', [10], r)


# ── Risks and opportunities (610) ───────────────────────────────────────────────

RISK_TAIL = [('ACTIONS TO ADDRESS RISKS', 42), ('Probability', 11), ('Likely Effect', 11), ('Risk Rating', 10),
             ('OPPORTUNITIES', 36), ('ACTIONS TO ACHIEVE OPPORTUNITIES', 40), ('Responsibility', 26),
             ('DATE LAST REVIEWED', 13), ('COMMENTS', 30), ('Key Performance Criteria', 30),
             ('Expected Results based on Planned Actions & Mitigations', 32), ('Q1', 12), ('Q2', 12), ('Q3', 12),
             ('Q4', 12), ('Referenced documented evidence of review', 30),
             ('Required Action for Ineffectiveness (where applicable)', 30)]
RISK_APP = [('OPPORTUNITY PRIORITY', 13), ('OPPORTUNITY DECISION', 13), ('DECISION REASON', 26), ('STATUS', 10),
            ('OWNER', 26), ('MONITORING METHOD', 28), ('REVIEW DUE', 13)]


def _risk_matrix(wb, org_id):
    ws = wb.create_sheet('Risk Matrix')
    ws['B2'] = 'GPS OH&S RISK ASSESSMENT MATRIX (5 × 5) — band of each cell as set in the app'
    ws['B2'].font = Font(bold=True, size=13, color=NAVY)
    ws['B4'], ws['D4'] = 'Likely Effect', 'PROBABILITY OF OCCURRENCE'
    lookup = matrix(org_id)
    for p in range(1, 6):
        ws.cell(row=5, column=3 + p, value=f'{PROBABILITY_LABELS[p]} ({p})').font = Font(bold=True)
    for row, e in enumerate(range(5, 0, -1), start=6):
        ws.cell(row=row, column=2, value=e).font = Font(bold=True)
        ws.cell(row=row, column=3, value=EFFECT_LABELS[e])
        for p in range(1, 6):
            band = lookup[(p, e)]
            cell = ws.cell(row=row, column=3 + p, value=f'{p * e} {band.label}')
            cell.fill, cell.border = TONE_FILL.get(band.tone, SECTION_FILL), BOX
    for i, band in enumerate(bands(org_id), start=13):
        ws.cell(row=i, column=2, value=band.label).fill = TONE_FILL.get(band.tone, SECTION_FILL)
        ws.cell(row=i, column=4, value=band.guidance)
    ws.column_dimensions['C'].width = 16
    for col in 'DEFGH':
        ws.column_dimensions[col].width = 16


def _rating_formula(row: int, p_col: int, e_col: int) -> str:
    p, e = get_column_letter(p_col), get_column_letter(e_col)
    return f'=IF(OR({p}{row}="",{e}{row}=""),"",{p}{row}*{e}{row})'


def _risks(wb, org_id, year: int, blank: bool):
    lookup = matrix(org_id)
    rows = [] if blank else list(live(RiskOrOpportunity, org_id).select_related('source_issue', 'source_party', 'lead_department', 'owner')
                .prefetch_related('supporting_departments', 'quarterly_reviews'))
    _risk_matrix(wb, org_id)
    sheets = [
        ('Internal Issues-HSE', 'INTERNAL ISSUES (SWOT – GPS OH&S)', lambda r: r.source_issue and r.source_issue.scope == Scope.INTERNAL,
         [('Ref. No.', 10), ('ISSUES', 36)]),
        ('External Issues-HSE', 'EXTERNAL ISSUES (SWOT – GPS OH&S)', lambda r: r.source_issue and r.source_issue.scope == Scope.EXTERNAL,
         [('Ref. No.', 10), ('ISSUES', 36)]),
        ('Interested Parties-HSE', 'RISKS AND OPPORTUNITIES ON INTERESTED PARTIES NEEDS AND EXPECTATIONS',
         lambda r: r.source_party is not None,
         [('Ref. No.', 10), ('INTERESTED PARTY', 30), ('NEEDS & EXPECTATION', 36), ('ISSUES', 32)]),
        ('Other Risks & Opps', 'OTHER RISKS AND OPPORTUNITIES (NO 4.1 / 4.2 SOURCE)',
         lambda r: r.source_issue is None and r.source_party is None, [('Ref. No.', 10)]),
    ]
    for title, heading, belongs, lead in sheets:
        gps = lead + [('RISKS', 36), ('Probability', 11), ('Likely Effect', 11), ('Risk Rating', 10)] + RISK_TAIL
        ws = _sheet(wb, title, heading, Register.RISKS, gps, RISK_APP)
        number = (wb['Cover Page']['C25'].value or '').replace('DOCUMENT NUMBER: ', '') or REGISTER_DOCUMENT_NUMBERS[Register.RISKS]
        ws['B3'] = f'Doc. Number: {number} | Q1–Q4 for {year}'
        base = 2 + len(lead)  # column of RISKS
        p1, e1, r1 = base + 1, base + 2, base + 3
        p2, e2, r2 = base + 5, base + 6, base + 7
        q_first = base + 15
        r = 7
        for entry in (x for x in rows if belongs(x)):
            if entry.source_party:
                head = [entry.ref, entry.source_party.name, entry.source_party.needs_expectations,
                        entry.source_party.related_issues]
            elif entry.source_issue:
                head = [entry.ref, entry.source_issue.description]
            else:
                head = [entry.ref]
            reviews = {q.quarter: q for q in entry.quarterly_reviews.all() if q.year == year}
            values = head + [
                entry.risk, entry.probability, entry.effect, _rating_formula(r, p1, e1), entry.risk_actions,
                entry.predicted_probability, entry.predicted_effect, _rating_formula(r, p2, e2), entry.opportunity,
                entry.opportunity_actions, _responsibility(entry), _date(entry.last_reviewed), entry.comments,
                entry.performance_criteria, entry.expected_results,
                *[reviews[q].get_rating_display() if q in reviews else None for q in (1, 2, 3, 4)],
                entry.evidence_reference, entry.ineffectiveness_action,
                _label(OpportunityPriority.choices, entry.opportunity_priority),
                _label(OpportunityDecision.choices, entry.opportunity_decision), entry.decision_reason,
                EntryStatus(entry.status).label, _owner(entry), entry.monitoring_method, _date(entry.review_due),
            ]
            _put(ws, r, values, fmt_dates=(base + 11, q_first + 12))
            for (p, e), col in (((entry.probability, entry.effect), r1),
                                ((entry.predicted_probability, entry.predicted_effect), r2)):
                if p and e:
                    ws.cell(row=r, column=col).fill = TONE_FILL.get(lookup[(p, e)].tone, SECTION_FILL)
            r += 1
        _validation(ws, '1,2,3,4,5', [p1, e1, p2, e2], r)
        _validation(ws, ','.join(label for _, label in Effectiveness.choices), list(range(q_first, q_first + 4)), r)
        _validation(ws, ','.join(label for _, label in OpportunityPriority.choices), [q_first + 6], r)
        _validation(ws, ','.join(label for _, label in OpportunityDecision.choices), [q_first + 7], r)
        _validation(ws, 'Open,Closed,NA', [q_first + 9], r)


def export(*, register: str, organization, by, year: int | None = None, blank: bool = False) -> tuple[bytes, str]:
    """The register as an .xlsx file (content, file name)."""
    batch = ImportBatch.objects.filter(organization=organization, register=register,
                                       status=ImportStatus.APPLIED).order_by('-applied_at').first()
    wb = Workbook()
    _cover(wb, register, organization, by, batch)
    if register == Register.ISSUES:
        _issues(wb, organization.id, blank)
    elif register == Register.PARTIES:
        _parties(wb, organization.id, blank)
    else:
        _risks(wb, organization.id, year or timezone.localdate().year, blank)
    buffer = io.BytesIO()
    wb.save(buffer)
    number = REGISTER_DOCUMENT_NUMBERS[register]
    name = f'{number}_{"template" if blank else timezone.localdate().strftime("%Y%m%d")}.xlsx'
    return buffer.getvalue(), name


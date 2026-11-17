"""
Export of the legal register in the GPS workbook layout (Rebuilt Rev00): the
dashboard formulas, how-to, compliance register, sources, other requirements,
renewals (days-to-expiry and alert formulas), actions from the action tracker
and the applicability log, with the workbook's colours, drop-downs and
conditional formats. App columns (owner, last checked …) follow the workbook's
own, so an exported file imports back unchanged. An evaluation history sheet is
added for reading. With blank=True it is a template.
"""
import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .constants import DOCUMENT_NUMBER, HEADER_FILL, INK, NOTE_FILL, TITLE_FILL, Applicability, ComplianceStatus, Kind, Priority
from .models import Decision, Evaluation, LegalSource, Renewal, Requirement
from .services import live

FONT = 'Carlito'
WRAP = Alignment(wrap_text=True, vertical='top')
APP_FILL = '4F7F99'
GREEN, RED, YELLOW = 'DDF1E3', 'F6D7D7', 'FFF2CC'

HOW_TO = [
    ('Confirm scope and ownership', 'HSE coordinates the register. Each department validates the obligations it '
     'controls. Finance includes Stores and Administration; HR remains separate; HSE owns fleet monitoring.'),
    ('Validate applicability', 'For each candidate obligation, choose Direct / Conditional / Client-contractual / Not '
     'applicable. If conditional, document the trigger (e.g. electrical wiring installation) and rationale.'),
    ('Verify exact legislation', "Use official links in Source Register. Confirm precise clause, current amendments, "
     "commencement and whether the obligation applies to GPS itself or a client operator. Blank 'exact clause' means "
     "not yet legally verified."),
    ('Evaluate evidence', 'Record evidence and review date. Start at Not assessed. Only choose Compliant after checking '
     'genuine current evidence. Use Partially compliant or Noncompliant when justified.'),
    ('Address gaps', 'Create a unique action in Actions & Gaps. Assign one owner and due date; close only after '
     'implementation and effectiveness are verified.'),
    ('Monitor expiry', 'Add relevant vehicle, office, certification and service/permit renewals to Renewals & Permits. '
     "Verify whether a licence is GPS's obligation before tracking it as such."),
    ('Review periodically', 'Schedule quarterly reviews, but use legal/client-specific due dates and immediate review '
     'after legislative change, incident, licence issue, new work method or new client requirement.'),
    ('Separate legal and other', 'Legal obligations are in the Compliance Register; client rules and ISO 45001 '
     'commitments are on the Other Requirements sheet, cross-linked to the same monitoring actions.'),
    ('Re-import to the app', 'Rows match on their IDs; only the columns present change; nothing is deleted. A compliance '
     'status becomes an evaluation only with its Last assessed date and evidence. Actions are kept in the app.'),
]


def _fill(rgb):
    return PatternFill('solid', fgColor=rgb, bgColor=rgb)


def _title(ws, title, note, width):
    last = get_column_letter(width)
    for cell, text, fill, font in (('A1', title, TITLE_FILL, Font(name=FONT, bold=True, size=14, color='FFFFFF')),
                                   ('A2', note, NOTE_FILL, Font(name=FONT, size=11, color=INK))):
        ws[cell] = text
        ws[cell].fill, ws[cell].font = _fill(fill), font
        ws[cell].alignment = Alignment(wrap_text=True, vertical='center')
        ws.merge_cells(f'{cell}:{last}{cell[1:]}')
    ws.row_dimensions[2].height = 30


def _table(ws, columns, rows, app_from=None):
    """Header on row 4 (as in the workbook), data from row 5; returns the last data row."""
    for i, (label, width) in enumerate(columns, start=1):
        c = ws.cell(row=4, column=i, value=label)
        c.fill = _fill(APP_FILL if app_from and i >= app_from else HEADER_FILL)
        c.font = Font(name=FONT, bold=True, size=10, color='FFFFFF')
        c.alignment = Alignment(wrap_text=True, vertical='center')
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[4].height = 32
    for r, values in enumerate(rows, start=5):
        for i, value in enumerate(values, start=1):
            c = ws.cell(row=r, column=i, value=value if value not in (None, '') else None)
            c.alignment, c.font = WRAP, Font(name=FONT, size=10)
            if hasattr(value, 'year'):
                c.number_format = 'DD/MM/YYYY'
    ws.freeze_panes = 'B5'
    ws.auto_filter.ref = f'A4:{get_column_letter(len(columns))}{max(5, 4 + len(rows))}'
    return 4 + len(rows)


def _list(ws, col, last, values):
    dv = DataValidation(type='list', formula1='"' + ','.join(values) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f'{col}5:{col}{max(last, 5) + 100}')


def _status_colours(ws, col, last):
    rng = f'{col}5:{col}{max(last, 5) + 100}'
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${col}5="Compliant"'], fill=_fill(GREEN)))
    ws.conditional_formatting.add(rng, FormulaRule(
        formula=[f'OR(${col}5="Noncompliant",${col}5="Partially compliant")'], fill=_fill(RED)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${col}5="Not assessed"'], fill=_fill(YELLOW)))


def _label(choices, value):
    return dict(choices).get(value, '') if value else ''


def _person(user):
    return user.email if user else ''


LEGAL_COLUMNS = [
    ('Obligation ID', 17), ('Instrument ID', 14), ('Theme', 27), ('Exact section / clause', 31),
    ('GPS-facing obligation / assessment question', 60), ('Trigger / scope condition', 36), ('Site / operation', 26),
    ('Accountable owner', 24), ('Supporting function(s)', 26), ('Initial applicability proposal', 20),
    ('Validated applicability', 18), ('Applicability justification / legal interpretation', 44),
    ('Required evidence', 44), ('Evaluation cadence', 20), ('Regulator / authority', 26), ('Evidence reference', 28),
    ('Compliance status', 20), ('Last assessed', 14), ('Next review / due', 14), ('Gap / corrective action ID', 20),
    ('Risk / priority', 15), ('Evidence verified by', 22), ('Source URL', 50), ('Legal validation / caution', 50),
    ('OWNER', 26),
]
OTHER_COLUMNS = [
    ('Other Req ID', 13), ('Source / party', 24), ('Source type', 20), ('Requirement / expected practice', 56),
    ('Applies when', 30), ('Applicable functions', 26), ('Accountable owner', 22), ('Required evidence', 36),
    ('Document / clause version', 30), ('Applicability status', 18), ('Compliance status', 18), ('Last assessed', 14),
    ('Next review', 14), ('Action ID', 16), ('Source link / record location', 36),
    ('APPLICABILITY JUSTIFICATION', 36), ('EVIDENCE REFERENCE', 28), ('EVIDENCE VERIFIED BY', 22), ('OWNER', 26),
]
SOURCE_COLUMNS = [('Source ID', 12), ('Legislation / instrument', 48), ('Citation', 16), ('Topic', 32),
                  ('Source status', 30), ('Research / applicability note', 70), ('Legacy location', 30),
                  ('Public source URL', 60), ('Verification', 16), ('LAST CHECKED', 14), ('SUPERSEDED BY', 14)]
RENEWAL_COLUMNS = [('Renewal ID', 13), ('Obligation / other ID', 18), ('Document / approval type', 36),
                   ('GPS legal holder / responsible party', 30), ('Asset / premises / vehicle', 30), ('Required?', 22),
                   ('Certificate / licence no.', 20), ('Issue date', 13), ('Expiry date', 13),
                   ('Internal review by', 15), ('Accountable owner', 26), ('Latest evidence location', 40),
                   ('Days to expiry', 12), ('Status / alert', 18), ('Action ID', 16), ('Notes / applicability', 44)]
ACTION_COLUMNS = [('Action ID', 16), ('Related legal/other ID', 22), ('Source finding / gap', 40),
                  ('Required action', 50), ('Owner', 24), ('Priority', 12), ('Date raised', 13), ('Due date', 13),
                  ('Status', 20), ('Implementation evidence', 36), ('Effectiveness verified?', 14), ('Verifier', 20),
                  ('Closed date', 13), ('Escalation / comments', 40)]
DECISION_COLUMNS = [('Decision ID', 12), ('Obligation IDs', 24), ('Question / trigger', 50),
                    ('Evidence or legal opinion required', 40), ('Proposed classification', 26),
                    ('Validated outcome', 30), ('Responsible reviewer', 24), ('Decision date', 13),
                    ('Reference / evidence', 30), ('Change impact / follow-up', 32)]
ACTION_STATUS = {'open': 'Open', 'reopened': 'Open', 'in_progress': 'In Progress',
                 'implemented': 'Awaiting Verification', 'verified': 'Awaiting Verification', 'closed': 'Verified Closed'}


def export(*, organization, by, blank: bool = False) -> tuple[bytes, str]:
    from apps.corrective_actions.models import CorrectiveAction
    org_id = organization.id
    reqs = [] if blank else list(live(Requirement, org_id).select_related('source', 'owner').order_by('position', 'ref'))
    legal = [r for r in reqs if r.kind == Kind.LEGAL]
    other = [r for r in reqs if r.kind == Kind.OTHER]
    sources = [] if blank else list(live(LegalSource, org_id).select_related('superseded_by'))
    renewals = [] if blank else list(live(Renewal, org_id).select_related('requirement'))
    decisions = [] if blank else list(live(Decision, org_id))
    actions = [] if blank else list(
        CorrectiveAction.objects.filter(organization_id=org_id, is_deleted=False)
        .filter(source_legal_review__isnull=False).select_related('source_legal_review', 'assigned_to', 'verified_by')
        .order_by('created_at')) + list(
        CorrectiveAction.objects.filter(organization_id=org_id, is_deleted=False, source_legal_review__isnull=True,
                                        source_reference__startswith='ACT-LEG').select_related('assigned_to'))
    today = timezone.localdate()
    wb = Workbook()

    # 01 Dashboard — the workbook's formulas over this file's sheets.
    ws = wb.active
    ws.title = '01 DASHBOARD'
    _title(ws, 'LEGAL AND OTHER REQUIREMENTS  |  GPS COMPLIANCE DASHBOARD',
           f'A blank or unverified compliance field is never treated as compliant. {DOCUMENT_NUMBER} (proposed) · '
           f'exported from GPS OHS {timezone.localtime():%d %b %Y %H:%M} by {by.full_name}.', 12)
    reg, act, ren = "'03 COMPLIANCE REGISTER'", "'07 ACTIONS & GAPS'", "'06 RENEWALS & PERMITS'"
    tiles = [('A', 'Legal obligation candidates', f'=COUNTA({reg}!A5:A500)'),
             ('D', 'Not assessed', f'=COUNTIF({reg}!Q5:Q500,"Not assessed")'),
             ('G', 'Verified compliant', f'=COUNTIF({reg}!Q5:Q500,"Compliant")'),
             ('J', 'Open action items', f'=COUNTIF({act}!I5:I500,"Open")+COUNTIF({act}!I5:I500,"In Progress")'
                                        f'+COUNTIF({act}!I5:I500,"Awaiting Evidence")+COUNTIF({act}!I5:I500,"Overdue")')]
    for col, label, formula in tiles:
        ws[f'{col}4'], ws[f'{col}5'] = label, formula
        ws[f'{col}4'].fill, ws[f'{col}4'].font = _fill(HEADER_FILL), Font(name=FONT, bold=True, color='FFFFFF')
        ws[f'{col}5'].fill, ws[f'{col}5'].font = _fill(NOTE_FILL), Font(name=FONT, bold=True, size=22, color=INK)
    blocks = [
        ('A', 'Instrument types', [('Current/candidate sources',
                                    "=COUNTIF('04 LEGAL SOURCES'!E5:E500,\"<>Historical / superseded framework\")"),
                                   ('Other requirements', "=COUNTA('05 OTHER REQUIREMENTS'!A5:A500)")]),
        ('C', 'Assessment statuses', [(s, f'=COUNTIF({reg}!Q5:Q500,"{s}")') for s in
                                      ('Compliant', 'Partially compliant', 'Noncompliant', 'Not assessed')]),
        ('E', 'Applicability proposals', [(s, f'=COUNTIF({reg}!J5:J500,"{s}")') for s in
                                          ('Direct', 'Conditional', 'Not applicable')]),
        ('G', 'Renewal watch', [(s, f'=COUNTIF({ren}!N5:N500,"{s}")') for s in
                                ('EXPIRED', 'DUE ≤30 DAYS', 'DUE ≤60 DAYS', 'DATE MISSING')]),
        ('I', 'Action statuses', [(s, f'=COUNTIF({act}!I5:I500,"{s}")') for s in
                                  ('Verified Closed', 'Overdue', 'Awaiting Evidence', 'Open')]),
    ]
    for col, head, items in blocks:
        nxt = get_column_letter(ws[f'{col}1'].column + 1)
        ws[f'{col}9'], ws[f'{nxt}9'] = head, 'Count'
        for c in (ws[f'{col}9'], ws[f'{nxt}9']):
            c.fill, c.font = _fill(HEADER_FILL), Font(name=FONT, bold=True, color='FFFFFF')
        for i, (label, formula) in enumerate(items, start=10):
            ws[f'{col}{i}'], ws[f'{nxt}{i}'] = label, formula
    for col, width in zip('ABCDEFGHIJ', (26, 10, 22, 10, 24, 10, 20, 10, 22, 10)):
        ws.column_dimensions[col].width = width

    # 02 How to use
    ws = wb.create_sheet('02 HOW TO USE')
    _title(ws, 'HOW TO USE  |  GPS COMPLIANCE WORKBOOK', 'ISO 45001 clause 6.1.3 — identification, access and '
           'applicability; clause 9.1.2 — evaluation of compliance; clause 7.5 — documented information', 3)
    _table(ws, [('STEP', 8), ('TASK', 28), ('INSTRUCTIONS', 110)], [(i, t, x) for i, (t, x) in enumerate(HOW_TO, 1)])

    # 03 Compliance register
    ws = wb.create_sheet('03 COMPLIANCE REGISTER')
    _title(ws, 'GPS LEGAL COMPLIANCE REGISTER  |  OBLIGATION-LEVEL EVALUATION',
           f'Proposed {DOCUMENT_NUMBER} • Do not treat applicability proposals or historical marks as confirmed '
           'compliance', len(LEGAL_COLUMNS))
    last = _table(ws, LEGAL_COLUMNS, [(
        r.ref, r.source.code if r.source else '', r.theme, r.clause, r.requirement, r.trigger, r.sites, r.accountable,
        r.supporting, _label(Applicability.choices, r.proposed_applicability), r.get_applicability_display(),
        r.applicability_reason, r.required_evidence, r.cadence, r.regulator, r.evidence_reference,
        r.get_status_display(), r.last_assessed, r.review_due, r.action_refs, r.get_priority_display(),
        r.evidence_verified_by, r.source_url, r.caution, _person(r.owner)) for r in legal], app_from=25)
    _status_colours(ws, 'Q', last)
    _list(ws, 'K', last, [label for _, label in Applicability.choices])
    _list(ws, 'Q', last, [label for _, label in ComplianceStatus.choices])
    _list(ws, 'U', last, [label for _, label in Priority.choices])

    # 04 Legal sources
    ws = wb.create_sheet('04 LEGAL SOURCES')
    _table(ws, SOURCE_COLUMNS, [(s.code, s.title, s.citation, s.topic, s.status, s.note, s.legacy_location, s.url,
                                 s.verification, s.checked_on, s.superseded_by.code if s.superseded_by else '')
                                for s in sources], app_from=10)

    # 05 Other requirements
    ws = wb.create_sheet('05 OTHER REQUIREMENTS')
    _title(ws, 'GPS OTHER REQUIREMENTS REGISTER  |  CLIENT AND SYSTEM COMMITMENTS',
           'Confirm client-issued editions, actual contract applicability and evidence before compliance conclusions.',
           len(OTHER_COLUMNS))
    last = _table(ws, OTHER_COLUMNS, [(
        r.ref, r.party, r.source_type, r.requirement, r.trigger, r.supporting, r.accountable, r.required_evidence,
        r.document_version, r.get_applicability_display(), r.get_status_display(), r.last_assessed, r.review_due,
        r.action_refs, r.source_url, r.applicability_reason, r.evidence_reference, r.evidence_verified_by,
        _person(r.owner)) for r in other], app_from=16)
    _status_colours(ws, 'K', last)
    _list(ws, 'J', last, [label for _, label in Applicability.choices])
    _list(ws, 'K', last, [label for _, label in ComplianceStatus.choices])

    # 06 Renewals — the workbook's own formulas.
    ws = wb.create_sheet('06 RENEWALS & PERMITS')
    _title(ws, 'RENEWALS, LICENCES & TIME-BOUND COMPLIANCE', 'Leave renewal dates blank until the actual GPS '
           'certificates and approvals are verified. Client-held permits must be labelled as such.', 16)
    last = _table(ws, RENEWAL_COLUMNS, [(
        r.ref, r.requirement.ref if r.requirement else '', r.document_type, r.holder, r.asset, r.required, r.number,
        r.issue_date, r.expiry_date, r.internal_review_by, r.accountable, r.evidence_location, None, None,
        r.action_refs, r.notes) for r in renewals])
    for row in range(5, max(last, 5) + 51):
        ws[f'M{row}'] = f'=IF(I{row}="","",I{row}-TODAY())'
        ws[f'N{row}'] = (f'=IF(F{row}="","NOT ASSESSED",IF(I{row}="","DATE MISSING",IF(M{row}<0,"EXPIRED",'
                         f'IF(M{row}<=30,"DUE ≤30 DAYS",IF(M{row}<=60,"DUE ≤60 DAYS","CURRENT")))))')
    rng = f'N5:N{max(last, 5) + 50}'
    ws.conditional_formatting.add(rng, FormulaRule(formula=['OR($N5="EXPIRED",$N5="DUE ≤30 DAYS")'], fill=_fill(RED)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=['$N5="CURRENT"'], fill=_fill(GREEN)))

    # 07 Actions — from the action tracker (the record); re-import leaves them alone.
    ws = wb.create_sheet('07 ACTIONS & GAPS')
    _title(ws, 'CORRECTIVE ACTIONS, LEGAL GAPS & EFFECTIVENESS VERIFICATION', 'From the GPS OHS action tracker. '
           'Compliance obligations are not closed merely because a procedure exists.', 14)
    rows = []
    for a in actions:
        overdue = a.status != 'closed' and a.target_date and a.target_date < today
        rows.append((a.source_reference or a.reference_number,
                     a.source_legal_review.ref if a.source_legal_review_id else '', a.description.split('\n')[0],
                     a.title, a.assigned_to.full_name if a.assigned_to else '', a.get_priority_display(),
                     timezone.localtime(a.created_at).date(), a.target_date,
                     'Overdue' if overdue else ACTION_STATUS.get(a.status, 'Open'), a.implementation_evidence,
                     'Yes' if a.status == 'closed' else 'No', a.verified_by.full_name if a.verified_by else '',
                     timezone.localtime(a.closed_at).date() if a.closed_at else None,
                     f'Tracked as {a.reference_number}'))
    last = _table(ws, ACTION_COLUMNS, rows)
    rng = f'I5:I{max(last, 5) + 50}'
    ws.conditional_formatting.add(rng, FormulaRule(formula=['$I5="Verified Closed"'], fill=_fill(GREEN)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=['OR($I5="Overdue",$I5="Open")'], fill=_fill(YELLOW)))

    # 08 Applicability review
    ws = wb.create_sheet('08 APPLICABILITY REVIEW')
    _title(ws, 'APPLICABILITY VALIDATION & DECISION LOG', 'Formal decisions on conditional obligations, exemptions, '
           'client-operator duties and legal interpretation.', 10)
    _table(ws, DECISION_COLUMNS, [(d.ref, d.requirement_refs, d.question, d.evidence_required, d.proposed, d.outcome,
                                   d.reviewer, d.decided_on, d.reference, d.follow_up) for d in decisions])

    # 09 Evaluation history (app; for reading — not imported)
    ws = wb.create_sheet('09 EVALUATION HISTORY')
    _title(ws, 'COMPLIANCE EVALUATION HISTORY', 'Every recorded conclusion, newest first. Earlier results are kept '
           'when a later evaluation is recorded (HSP-613). Not read on import.', 10)
    evals = [] if blank else Evaluation.objects.filter(organization_id=org_id).select_related('requirement', 'evaluator')
    last = _table(ws, [('Evaluation', 14), ('Entry ID', 14), ('Result', 18), ('Evaluated on', 13), ('Evaluator', 22),
                       ('Evidence examined', 40), ('Coverage / sample', 30), ('Finding', 40), ('Improvement', 30),
                       ('Next review', 13)],
                  [(e.number, e.requirement.ref, e.get_status_display(), e.evaluated_on,
                    e.evaluator_name or e.evaluator.full_name, e.evidence_examined or e.evidence_reference,
                    e.coverage, e.finding, e.improvement, e.next_review) for e in evals], app_from=1)
    _status_colours(ws, 'C', last)

    buffer = io.BytesIO()
    wb.save(buffer)
    name = f"GPS_Legal_and_Other_Requirements_{'Template' if blank else today.isoformat()}.xlsx"
    return buffer.getvalue(), name

"""
Monthly report PDF (ReportLab). Rendered from snapshot data for approved
revisions, or from live data with a DRAFT mark for previews.
"""
from datetime import date, datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ACCENT = colors.HexColor('#2f5f9e')
RULE = colors.HexColor('#d9dee5')
MUTED = colors.HexColor('#5b6573')

GROUPS = [
    ('pis', 'Potential incidents'),
    ('incidents', 'Incidents'),
    ('rates', 'Rates'),
    ('actions', 'Actions'),
    ('investigations', 'Investigations'),
    ('documents', 'Documented information'),
    ('training', 'Competence and training'),
]


def _styles():
    base = getSampleStyleSheet()
    return {
        'title': ParagraphStyle('title', parent=base['Title'], fontName='Helvetica-Bold', fontSize=18,
                                alignment=TA_LEFT, spaceAfter=2, textColor=colors.black),
        'meta': ParagraphStyle('meta', parent=base['Normal'], fontSize=9, textColor=MUTED, leading=12),
        'h2': ParagraphStyle('h2', parent=base['Heading2'], fontName='Helvetica-Bold', fontSize=12,
                             textColor=ACCENT, spaceBefore=10, spaceAfter=4),
        'body': ParagraphStyle('body', parent=base['Normal'], fontSize=10, leading=14),
        'cell': ParagraphStyle('cell', parent=base['Normal'], fontSize=8.5, leading=11),
        'note': ParagraphStyle('note', parent=base['Normal'], fontSize=8, leading=10, textColor=MUTED),
    }


def _fmt(value, unit='count') -> str:
    if value is None:
        return '—'
    if unit == 'percent':
        return f'{value}%'
    if isinstance(value, float):
        return f'{value:,.2f}'
    return f'{value:,}'


def _paragraphs(text: str, style) -> list:
    text = (text or '').strip()
    if not text:
        return [Paragraph('<i>Nothing recorded.</i>', style)]
    return [Paragraph(escape(p).replace('\n', '<br/>'), style) for p in text.split('\n\n')]


def _table(rows, widths, header=True):
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    table.setStyle(TableStyle([
        ('FONT', (0, 0), (-1, -1), 'Helvetica', 8.5),
        ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold', 8.5) if header else ('FONT', (0, 0), (0, 0), 'Helvetica', 8.5),
        ('LINEBELOW', (0, 0), (-1, 0), 0.8, colors.black) if header else ('LINEBELOW', (0, 0), (0, 0), 0, colors.white),
        ('LINEBELOW', (0, 1), (-1, -1), 0.3, RULE),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    return table


def render(data: dict, *, draft: bool) -> bytes:
    """``data`` is a snapshot's data (approved) or the same shape built live (draft preview)."""
    s = _styles()
    month = date.fromisoformat(f"{data['month']}-01")
    buffer = BytesIO()
    label = 'DRAFT — not approved' if draft else f"Approved · Rev {data['revision']}"

    def decorate(canvas, doc):
        canvas.saveState()
        canvas.setFont('Helvetica', 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, f"{data.get('organization', '')} · OHS report {month:%B %Y} · {label}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f'Page {doc.page}')
        if draft:
            canvas.setFont('Helvetica-Bold', 60)
            canvas.setFillColor(colors.Color(0.85, 0.2, 0.2, alpha=0.12))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, 'DRAFT')
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=f'OHS report {month:%B %Y}', author=data.get('organization', ''))
    story = [
        Paragraph(f'Monthly OHS report — {month:%B %Y}', s['title']),
        Paragraph(escape(data.get('organization', '')), s['meta']),
    ]
    if draft:
        story.append(Paragraph('Draft preview. Figures are live and may change until the report is approved.', s['meta']))
    else:
        approved_at = datetime.fromisoformat(data['approved_at'])
        story.append(Paragraph(
            f"Rev {data['revision']} · approved by {escape(data['approved_by'])} on {approved_at:%d %b %Y}", s['meta'],
        ))
        if data.get('correction_reason'):
            story.append(Paragraph(f"Correction: {escape(data['correction_reason'])}", s['meta']))
    story.append(Spacer(1, 4 * mm))

    narrative = data.get('narrative', {})
    story += [Paragraph('1 · Executive summary', s['h2']), *_paragraphs(narrative.get('executive_summary'), s['body'])]

    # 2 · Statistics
    baselines = data.get('baselines', {})
    rows = [['Measure', f'{month:%b %Y}', 'Previous month', '12-month average']]
    for group, title in GROUPS:
        figures = [f for f in data['figures'] if f['group'] == group]
        if not figures:
            continue
        rows.append([Paragraph(f'<b>{title}</b>', s['cell']), '', '', ''])
        for f in figures:
            base = baselines.get(f['key'], {})
            name = escape(f['label']) + (f"<br/><font size=7 color='#5b6573'>{escape(f['note'])}</font>" if f['note'] else '')
            rows.append([Paragraph(name, s['cell']), _fmt(f['value'], f['unit']),
                         _fmt(base.get('previous'), f['unit']),
                         _fmt(base.get('average'), f['unit']) + (f" ({base['months']})" if base.get('months') else '')])
    rows.append([Paragraph('<b>Monthly inputs</b>', s['cell']), '', '', ''])
    for i in data['inputs']:
        value = {'entered': _fmt(i['value']), 'missing': 'Not entered',
                 'not_applicable': 'Not applicable'}[i['state']]
        name = escape(i['label']) + (f"<br/><font size=7 color='#5b6573'>{escape(i['na_reason'])}</font>"
                                     if i['state'] == 'not_applicable' else '')
        rows.append([Paragraph(name, s['cell']), value, '', ''])
    story += [Paragraph('2 · Statistics', s['h2']),
              Paragraph('Computed from the records; corrections are made at the source. Baselines use approved '
                        'reports only (months counted in brackets).', s['note']),
              Spacer(1, 2 * mm),
              _table(rows, [82 * mm, 28 * mm, 30 * mm, 34 * mm])]

    story += [Paragraph('3 · Activities', s['h2']), *_paragraphs(narrative.get('activities'), s['body'])]
    story += [Paragraph('4 · Resource needs', s['h2']), *_paragraphs(narrative.get('resource_needs'), s['body'])]

    # 5 · PI league
    league = data['league']
    summary = league['summary']
    league_rows = [['Rank', 'Member', 'Job role', 'Target', 'Accepted', 'Achievement']]
    for r in league['rows']:
        league_rows.append([str(r['rank'] or '—'), Paragraph(escape(r['name']), s['cell']), r['job_role'] or '—',
                            _fmt(r['target']), str(r['accepted']),
                            f"{r['achievement_pct']}%" if r['achievement_pct'] is not None else 'No target'])
    story.append(KeepTogether([
        Paragraph('5 · PI league', s['h2']),
        Paragraph(f"Participation {_fmt(summary['participation_pct'], 'percent')} · "
                  f"{summary['members_meeting_target']} of {summary['members_with_target']} members on target · "
                  f"{summary['accepted']} accepted, {summary['unique_issues']} unique issues", s['note']),
        Spacer(1, 2 * mm),
    ]))
    story.append(_table(league_rows, [14 * mm, 58 * mm, 36 * mm, 18 * mm, 20 * mm, 28 * mm]))

    story += [Paragraph('6 · Next month', s['h2']), *_paragraphs(narrative.get('next_month'), s['body'])]
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()

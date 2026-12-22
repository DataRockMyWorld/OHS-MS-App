"""
Controlled PDF of a document written in the app, in the GPS layout:

- cover: logo, title, document type and number, revision history;
- body: numbered sections with paragraphs, sub-headings, bullets and tables,
  then unnumbered appendices;
- every page: the Prepared / Reviewed / Approved band and
  "Revision · Effective date · Controlled document · Page x of y".

``layout='sop'`` (SOPs and work instructions, as the approved GPS-OPS-SOP PDFs)
adds a Contents page, numbers sub-sections (8.1, 8.2 …), sets tables in 8 pt,
starts the first appendix on a new page and puts the document number at the
start of the footer band.

``render`` takes plain data (see ``services.pdf_data``), so it never reads the
database. Body text is Carlito (metric-compatible with Calibri, SIL OFL);
cover and footer use Helvetica in place of Arial.
"""
import re
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

NAVY = colors.HexColor('#203B58')
HEADER_GREY = colors.HexColor('#E7EBEF')
BAND = colors.HexColor('#E9EEF4')
LINE = colors.HexColor('#AAB4BE')
BODY_LINE = colors.HexColor('#C9CFD6')
LABEL = colors.HexColor('#6B7785')
INK = colors.HexColor('#222222')

PAGE_W, PAGE_H = LETTER
MARGIN_X = 54          # 0.75 in, as the Word files
TEXT_W = PAGE_W - 2 * MARGIN_X
INDENT = 18            # body text sits under the heading text (0.25 in)
FOOTER_Y = 8           # footer sits 0.1 in above the page edge

FONT_DIR = Path(__file__).resolve().parent / 'fonts'
_fonts_ready = False


def _register_fonts() -> None:
    global _fonts_ready
    if _fonts_ready:
        return
    pdfmetrics.registerFont(TTFont('Carlito', str(FONT_DIR / 'Carlito-Regular.ttf')))
    pdfmetrics.registerFont(TTFont('Carlito-Bold', str(FONT_DIR / 'Carlito-Bold.ttf')))
    pdfmetrics.registerFontFamily('Carlito', normal='Carlito', bold='Carlito-Bold',
                                  italic='Carlito', boldItalic='Carlito-Bold')
    _fonts_ready = True


def _styles() -> dict:
    return {
        'title': ParagraphStyle('title', fontName='Helvetica-Bold', fontSize=22, leading=28, alignment=TA_CENTER,
                                textColor=NAVY),
        'label': ParagraphStyle('label', fontName='Helvetica-Bold', fontSize=8, leading=10, alignment=TA_CENTER,
                                textColor=LABEL),
        'value': ParagraphStyle('value', fontName='Helvetica-Bold', fontSize=13, leading=16, alignment=TA_CENTER,
                                textColor=INK),
        'history_title': ParagraphStyle('history_title', fontName='Helvetica-Bold', fontSize=9.5, leading=12,
                                        alignment=TA_CENTER, textColor=NAVY),
        'history_head': ParagraphStyle('history_head', fontName='Helvetica-Bold', fontSize=6.5, leading=8,
                                       alignment=TA_CENTER, textColor=colors.white),
        'history_cell': ParagraphStyle('history_cell', fontName='Helvetica', fontSize=7, leading=8.5,
                                       alignment=TA_CENTER, textColor=INK),
        'history_text': ParagraphStyle('history_text', fontName='Helvetica', fontSize=7, leading=8.5, textColor=INK),
        'heading': ParagraphStyle('heading', fontName='Carlito-Bold', fontSize=13, leading=16, spaceBefore=8,
                                  spaceAfter=5, textColor=colors.black, keepWithNext=1),
        'subheading': ParagraphStyle('subheading', fontName='Carlito-Bold', fontSize=12, leading=15, spaceBefore=4,
                                     spaceAfter=4, leftIndent=INDENT, textColor=colors.black, keepWithNext=1),
        'body': ParagraphStyle('body', fontName='Carlito', fontSize=10, leading=12.4, spaceAfter=5,
                               textColor=colors.black),
        'bullet': ParagraphStyle('bullet', fontName='Carlito', fontSize=10, leading=12.4, textColor=colors.black),
        'cell': ParagraphStyle('cell', fontName='Carlito', fontSize=10, leading=12.2, textColor=colors.black),
        'cell_head': ParagraphStyle('cell_head', fontName='Carlito-Bold', fontSize=10, leading=12.2,
                                    textColor=colors.black),
        'sop_subheading': ParagraphStyle('sop_subheading', fontName='Carlito-Bold', fontSize=11, leading=14,
                                         spaceBefore=4, spaceAfter=4, textColor=colors.black, keepWithNext=1),
        'sop_cell': ParagraphStyle('sop_cell', fontName='Carlito', fontSize=8, leading=9.6, textColor=colors.black),
        'sop_cell_head': ParagraphStyle('sop_cell_head', fontName='Carlito-Bold', fontSize=8, leading=9.6,
                                        textColor=colors.black),
        'contents_title': ParagraphStyle('contents_title', fontName='Carlito-Bold', fontSize=13, leading=16,
                                         spaceAfter=8, textColor=colors.black),
        'contents': ParagraphStyle('contents', fontName='Carlito', fontSize=10, leading=16, textColor=colors.black),
        'footer_head': ParagraphStyle('footer_head', fontName='Helvetica-Bold', fontSize=6.5, leading=8,
                                      alignment=TA_CENTER, textColor=colors.white),
        'footer_cell': ParagraphStyle('footer_cell', fontName='Helvetica-Bold', fontSize=6.5, leading=8,
                                      alignment=TA_CENTER, textColor=INK),
        'footer_band': ParagraphStyle('footer_band', fontName='Helvetica', fontSize=6.5, leading=9,
                                      alignment=TA_CENTER, textColor=INK),
    }


BOLD = re.compile(r'\*\*(.+?)\*\*', re.S)


def rich(text: str) -> str:
    """Plain text with **bold** and line breaks, as ReportLab paragraph markup."""
    return BOLD.sub(r'<b>\1</b>', escape(text or '')).replace('\n', '<br/>')


def fmt_date(value) -> str:
    return value.strftime('%d-%m-%Y') if value else ''


def _person(person: dict, s: dict, approval: bool = False, draft: bool = False) -> Paragraph:
    lines = [escape(person.get('name') or ''), escape(person.get('role') or '')]
    if not any(lines):
        lines = ['—']
    if approval and draft:
        lines.append('Approval: To be confirmed')
    else:
        lines.append(f"Date: {fmt_date(person.get('date')) or 'Not separately recorded'}")
    return Paragraph('<br/>'.join(line for line in lines if line), s['footer_cell'])


def _footer(data: dict, s: dict, page: int, total: int) -> Table:
    draft = data['draft']
    effective = fmt_date(data.get('effective_date')) or 'To be confirmed'
    status = 'Approval confirmation required' if draft else 'Controlled document - uncontrolled when printed'
    number = f"{escape(data['doc_number'])}&nbsp;&nbsp;&nbsp; " if data.get('layout') == 'sop' else ''
    band = Paragraph(
        f"{number}Revision {escape(data['revision_label'])}&nbsp;&nbsp;&nbsp; Effective date: {effective}&nbsp;&nbsp;&nbsp; "
        f"{status}&nbsp;&nbsp;&nbsp; Page <font size=9>{page}</font> of <font size=9>{total}</font>",
        s['footer_band'],
    )
    rows = [
        [Paragraph('PREPARED BY', s['footer_head']), Paragraph('REVIEWED BY', s['footer_head']),
         Paragraph('APPROVED BY', s['footer_head'])],
        [_person(data['prepared'], s), _person(data['reviewed'], s),
         _person(data['approved'], s, approval=True, draft=draft)],
        [band, '', ''],
    ]
    table = Table(rows, colWidths=[TEXT_W / 3] * 3)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('BACKGROUND', (0, 2), (-1, 2), BAND),
        ('SPAN', (0, 2), (-1, 2)),
        ('GRID', (0, 0), (-1, -1), 0.5, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('TOPPADDING', (0, 2), (-1, 2), 5),
        ('BOTTOMPADDING', (0, 2), (-1, 2), 7),
    ]))
    return table


def _history(data: dict, s: dict) -> Table:
    head = ['REV.', 'DATE', 'DESCRIPTION / REASON', 'PREPARED BY', 'REVIEWED BY', 'APPROVED BY']
    entries = list(data.get('history') or [])
    blanks = max(0, 4 - len(entries))
    rows = [[Paragraph(h, s['history_head']) for h in head]]
    rows += [[''] * 6 for _ in range(blanks)]
    for e in entries:
        rows.append([
            Paragraph(escape(e.get('revision') or ''), s['history_cell']),
            Paragraph(fmt_date(e.get('date')), s['history_cell']),
            Paragraph(rich(e.get('description') or ''), s['history_text']),
            Paragraph(escape(e.get('prepared') or ''), s['history_cell']),
            Paragraph(escape(e.get('reviewed') or ''), s['history_cell']),
            Paragraph(escape(e.get('approved') or ''), s['history_cell']),
        ])
    widths = [53, 93, 293, 114, 115, 114]
    scale = (TEXT_W + 12) / sum(widths)
    # Blank rows keep the template's height.
    heights = [18] + [22] * blanks + [None] * len(entries)
    table = Table(rows, colWidths=[w * scale for w in widths], rowHeights=heights, repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('GRID', (0, 0), (-1, -1), 0.5, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 1), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
    ]))
    return table


def _body_table(block: dict, s: dict, sop: bool = False) -> Table:
    rows = block['rows']
    columns = len(rows[0])
    widths = block.get('widths') or [1] * columns
    total = sum(widths)
    available = TEXT_W
    col_widths = [available * w / total for w in widths]
    head, cell = (s['sop_cell_head'], s['sop_cell']) if sop else (s['cell_head'], s['cell'])
    data = [[Paragraph(rich(c), head) for c in rows[0]]]
    data += [[Paragraph(rich(c), cell) for c in row] for row in rows[1:]]
    table = Table(data, colWidths=col_widths, repeatRows=1, hAlign='LEFT')
    pad = (1.5, 2.5) if sop else (5, 6)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), HEADER_GREY),
        ('GRID', (0, 0), (-1, -1), 0.5, BODY_LINE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), pad[0]),
        ('BOTTOMPADDING', (0, 0), (-1, -1), pad[1]),
    ]))
    return table


def numbering(sections: list) -> list[str]:
    """'1', '2', … for sections, '' for appendices (printed under their own heading)."""
    out, number = [], 0
    for section in sections:
        if section.get('appendix'):
            out.append('')
        else:
            number += 1
            out.append(str(number))
    return out


def _story(data: dict, s: dict) -> list:
    story = [Spacer(1, 22)]
    if data.get('logo'):
        reader = ImageReader(BytesIO(data['logo']))
        width, height = reader.getSize()
        target_w = 124
        story.append(Image(BytesIO(data['logo']), width=target_w, height=target_w * height / width))
    else:
        story.append(Paragraph(escape(data.get('organization') or ''), s['history_title']))
    story += [
        Spacer(1, 14),
        Paragraph(escape(data['title'].upper()), s['title']),
        Spacer(1, 22),
        Paragraph('DOCUMENT TYPE', s['label']), Spacer(1, 3),
        Paragraph(escape(data['type_label']), s['value']),
        Spacer(1, 18),
        Paragraph('DOCUMENT NUMBER', s['label']), Spacer(1, 3),
        Paragraph(escape(data['doc_number']), s['value']),
        Spacer(1, 64),
        Paragraph('REVISION HISTORY', s['history_title']), Spacer(1, 6),
        _history(data, s),
        PageBreak(),
    ]
    sop = data.get('layout') == 'sop'
    sections = data['content']['sections']
    numbers = numbering(sections)
    if sop:
        story.append(Paragraph('Contents', s['contents_title']))
        for number, section in zip(numbers, sections):
            label = f'{number}. {rich(section["heading"])}' if number else rich(section['heading'])
            story.append(Paragraph(label, s['contents']))
        story.append(PageBreak())
    first_appendix = True
    for number, section in zip(numbers, sections):
        if number:
            heading = Paragraph(f'{number}.&nbsp;&nbsp;{rich(section["heading"])}', s['heading'])
        else:
            heading = Paragraph(rich(section['heading']), s['heading'])
            if sop and first_appendix:
                story.append(PageBreak())
            first_appendix = False
        flowables = []
        sub = 0
        for block in section['blocks']:
            kind = block['type']
            if kind == 'paragraph':
                flowables.append(Paragraph(rich(block['text']), s['body']))
            elif kind == 'subheading' and sop:
                sub += 1
                label = f'{number}.{sub}&nbsp;' if number else ''
                flowables.append(Paragraph(label + rich(block['text']), s['sop_subheading']))
            elif kind == 'subheading':
                flowables.append(Paragraph(rich(block['text']), s['subheading']))
            elif kind == 'bullets':
                # SOPs: bullet at the margin, text at 0.25 in (as the approved SOP PDFs).
                indent = 18 if sop else INDENT + 14
                flowables.append(ListFlowable(
                    [ListItem(Paragraph(rich(item), s['bullet']), leftIndent=indent) for item in block['items']],
                    bulletType='bullet', start='•', leftIndent=indent, bulletDedent=18 if sop else 'auto',
                    bulletFontName='Carlito', bulletFontSize=10, spaceAfter=5,
                ))
            else:
                flowables += [_body_table(block, s, sop), Spacer(1, 8)]
        # Headings and sub-headings keep with what follows (keepWithNext).
        story += [heading, *flowables]
    return story


def _build(data: dict, total: int | None) -> tuple[bytes, int]:
    s = _styles()
    buffer = BytesIO()
    pages = {'count': 0}

    def decorate(canvas, doc):
        pages['count'] = doc.page
        canvas.saveState()
        footer = _footer(data, s, doc.page, total or 0)
        footer.wrapOn(canvas, TEXT_W, 200)
        footer.drawOn(canvas, MARGIN_X, FOOTER_Y)
        if data['draft']:
            canvas.setFont('Helvetica-Bold', 54)
            canvas.setFillColor(colors.Color(0.8, 0.15, 0.15, alpha=0.13))
            canvas.translate(PAGE_W / 2, PAGE_H / 2)
            canvas.rotate(40)
            canvas.drawCentredString(0, 0, 'DRAFT – not approved')
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer, pagesize=LETTER, leftMargin=MARGIN_X, rightMargin=MARGIN_X, topMargin=47, bottomMargin=92,
        title=f"{data['doc_number']} {data['title']}", author=data.get('organization') or '',
        subject=f"Revision {data['revision_label']}", creator='GPS OHS Management',
    )
    doc.build(_story(data, s), onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue(), pages['count']


def render(data: dict) -> bytes:
    """Two passes: the first counts the pages for "Page x of y"."""
    _register_fonts()
    _, total = _build(data, None)
    content, _ = _build(data, total)
    return content

"""
Read a GPS controlled document from Word (.docx) into the app's structure.

The GPS template has a cover (logo, title, DOCUMENT TYPE, DOCUMENT NUMBER and a
REVISION HISTORY table), then the body: numbered ``Heading 1`` sections,
paragraphs and tables. The footer table holds Prepared / Reviewed / Approved
(name, role, date) and "Revision NN · Effective date: …".

``parse`` never writes anything. What it can't read goes into ``warnings``;
missing dates stay missing (they are never guessed).
"""
import re
import zipfile
from datetime import date

from docx import Document as open_docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from .content import ContentError, clean

DATE_RE = re.compile(r'(\d{1,2})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{4})')
SECTION_NUMBER_RE = re.compile(r'^\s*(\d{1,2})[.)]\s+')
SUBHEADING_MAX = 90


class DocxImportError(ValueError):
    pass


def parse_date(text: str) -> date | None:
    """dd-mm-yyyy as written in the GPS files; anything else is 'not recorded'."""
    match = DATE_RE.search(text or '')
    if not match:
        return None
    day, month, year = (int(g) for g in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _is_bold(run, paragraph) -> bool:
    if run.bold is not None:
        return bool(run.bold)
    style = paragraph.style
    while style is not None:
        if style.font is not None and style.font.bold is not None:
            return bool(style.font.bold)
        style = style.base_style
    return False


def _text(paragraph: Paragraph, keep_bold: bool = True) -> str:
    """Paragraph text with **bold** marks; tabs become spaces."""
    parts: list[tuple[str, bool]] = []
    for run in paragraph.runs:
        text = run.text.replace('\t', ' ')
        if not text:
            continue
        bold = keep_bold and _is_bold(run, paragraph)
        if parts and parts[-1][1] == bold:
            parts[-1] = (parts[-1][0] + text, bold)
        else:
            parts.append((text, bold))
    out = ''
    for text, bold in parts:
        if bold and text.strip():
            lead = text[:len(text) - len(text.lstrip())]
            trail = text[len(text.rstrip()):]
            out += f'{lead}**{text.strip()}**{trail}'
        else:
            out += text
    return re.sub(r'[ \u00a0]{2,}', ' ', out).strip()


def _all_bold(paragraph: Paragraph) -> bool:
    runs = [r for r in paragraph.runs if r.text.strip()]
    return bool(runs) and all(_is_bold(r, paragraph) for r in runs)


def _numbered(paragraph: Paragraph) -> bool:
    ppr = paragraph._p.pPr
    if ppr is not None and ppr.numPr is not None:
        return True
    style = paragraph.style
    while style is not None:
        spr = style.element.pPr
        if spr is not None and spr.numPr is not None:
            return True
        style = style.base_style
    return False


def _style_name(paragraph: Paragraph) -> str:
    return (paragraph.style.name or '').lower() if paragraph.style is not None else ''


def _cell_text(cell, strip_bold: bool) -> str:
    lines = [_text(p, keep_bold=not strip_bold) for p in cell.paragraphs]
    text = '\n'.join(line for line in lines if line)
    return text.replace('****', '')


def _table_rows(table: Table) -> list[list[str]]:
    rows = []
    for index, row in enumerate(table.rows):
        rows.append([_cell_text(c, strip_bold=index == 0) for c in row.cells])
    return rows


def _table_widths(table: Table) -> list[float] | None:
    grid = table._tbl.tblGrid
    if grid is None:
        return None
    widths = [int(col.get(qn('w:w')) or 0) for col in grid.findall(qn('w:gridCol'))]
    return widths if widths and all(widths) else None


def _blocks(document):
    """Body paragraphs and tables in reading order."""
    for child in document.element.body.iterchildren():
        if child.tag == qn('w:p'):
            yield Paragraph(child, document)
        elif child.tag == qn('w:tbl'):
            yield Table(child, document)


def _person(cell) -> dict:
    lines = [line.strip() for p in cell.paragraphs for line in p.text.split('\n') if line.strip()]
    name = lines[0] if lines else ''
    role = lines[1] if len(lines) > 1 and ':' not in lines[1] else ''
    rest = ' '.join(lines[1:])
    return {'name': name, 'role': role, 'date': parse_date(rest), 'date_text': rest.split(':', 1)[-1].strip()}


def _footer(document, warnings: list) -> dict:
    """The Prepared / Reviewed / Approved table and the revision line, from the first footer that has them."""
    for section in document.sections:
        for footer in (section.first_page_footer, section.footer):
            for table in footer.tables:
                rows = table.rows
                if len(rows) < 2:
                    continue
                head = [c.text.strip().upper() for c in rows[0].cells]
                if not head or 'PREPARED BY' not in head[0]:
                    continue
                cells = rows[1].cells
                result = {
                    'prepared': _person(cells[0]),
                    'reviewed': _person(cells[1]) if len(cells) > 1 else {},
                    'approved': _person(cells[-1]) if len(cells) > 2 else {},
                    'revision_label': '', 'effective_date': None,
                }
                line = ' '.join(c.text for c in rows[-1].cells) if len(rows) > 2 else ''
                revision = re.search(r'Revision\s+(\d{1,3})', line)
                if revision:
                    result['revision_label'] = revision.group(1).zfill(2)
                effective = re.search(r'Effective date:\s*([^\n]+?)(?:\s{2,}|Controlled|Approval|Page|$)', line)
                if effective:
                    result['effective_date'] = parse_date(effective.group(1))
                return result
    warnings.append('No Prepared / Reviewed / Approved table was found in the footer.')
    return {'prepared': {}, 'reviewed': {}, 'approved': {}, 'revision_label': '', 'effective_date': None}


def _logo(file) -> tuple[bytes, str] | None:
    """The cover logo: the first image in the document body."""
    file.seek(0)
    with zipfile.ZipFile(file) as archive:
        names = sorted(n for n in archive.namelist() if n.startswith('word/media/')
                       and n.lower().endswith(('.png', '.jpg', '.jpeg')))
        if not names:
            return None
        return archive.read(names[0]), names[0].rsplit('.', 1)[-1].lower()


def parse(file) -> dict:
    """Read a .docx (file-like). Raises DocxImportError when it isn't a readable GPS document."""
    try:
        document = open_docx(file)
    except Exception as exc:  # noqa: BLE001 - python-docx raises several types for bad files
        raise DocxImportError('This file could not be read as a Word document (.docx).') from exc

    warnings: list[str] = []
    cover_lines: list[str] = []
    history_rows: list[list[str]] = []
    sections: list[dict] = []
    in_body = False
    bullets: list[str] | None = None

    def flush_bullets():
        nonlocal bullets
        if bullets:
            sections[-1]['blocks'].append({'type': 'bullets', 'items': bullets})
        bullets = None

    for block in _blocks(document):
        if isinstance(block, Table):
            rows = _table_rows(block)
            if not in_body:
                if rows and rows[0] and rows[0][0].upper().startswith('REV'):
                    history_rows = rows[1:]
                continue
            flush_bullets()
            rows = [row for row in rows if any(cell.strip() for cell in row)]
            if len(rows) < 2:
                if rows:
                    warnings.append(f'A one-row table in section {len(sections)} was kept as a paragraph.')
                    sections[-1]['blocks'].append({'type': 'paragraph', 'text': ' · '.join(c for c in rows[0] if c)})
                continue
            table = {'type': 'table', 'rows': rows}
            widths = _table_widths(block)
            if widths and len(widths) == len(rows[0]):
                table['widths'] = widths
            sections[-1]['blocks'].append(table)
            continue

        text = _text(block)
        plain = text.replace('**', '').strip()
        style = _style_name(block)
        heading = style.startswith('heading')
        if heading and (_numbered(block) or SECTION_NUMBER_RE.match(plain)):
            flush_bullets()
            in_body = True
            sections.append({'heading': SECTION_NUMBER_RE.sub('', plain).strip(), 'blocks': []})
            continue
        if not plain:
            continue
        if not in_body:
            if heading:
                in_body = True
                warnings.append(f'"{plain[:60]}" is a heading without a number; it starts the first section.')
                sections.append({'heading': plain, 'blocks': []})
            else:
                cover_lines.append(plain)
            continue
        if heading or (_all_bold(block) and len(plain) <= SUBHEADING_MAX and not plain.endswith(('.', ':', ';'))):
            flush_bullets()
            sections[-1]['blocks'].append({'type': 'subheading', 'text': plain})
        elif _numbered(block) or 'list' in style:
            bullets = (bullets or []) + [text]
        else:
            flush_bullets()
            sections[-1]['blocks'].append({'type': 'paragraph', 'text': text})
    flush_bullets()

    if not sections:
        raise DocxImportError('No numbered sections (Heading 1) were found; is this a GPS controlled document?')
    for section in sections:
        if not section['blocks']:
            warnings.append(f'Section "{section["heading"]}" has no text.')
            section['blocks'].append({'type': 'paragraph', 'text': '—'})

    # Cover: title, then DOCUMENT TYPE / DOCUMENT NUMBER labels with their values.
    title_lines, doc_type, doc_number, label = [], '', '', None
    for line in cover_lines:
        upper = line.upper()
        if upper == 'DOCUMENT TYPE':
            label = 'type'
        elif upper == 'DOCUMENT NUMBER':
            label = 'number'
        elif upper == 'REVISION HISTORY':
            label = 'done'
        elif label == 'type' and not doc_type:
            doc_type = line
        elif label == 'number' and not doc_number:
            doc_number = re.sub(r'\s+', '', line).upper()
        elif label is None:
            title_lines.append(line)
    title = ' '.join(title_lines).strip()
    if not title:
        warnings.append('No title was found on the cover.')
    if not doc_number:
        warnings.append('No document number was found on the cover.')

    history = []
    for row in history_rows:
        if len(row) < 6 or not any(cell.strip() for cell in row):
            continue
        history.append({
            'revision': row[0].strip().zfill(2) if row[0].strip().isdigit() else row[0].strip(),
            'date': parse_date(row[1]), 'description': row[2].replace('**', '').strip(),
            'prepared': row[3].replace('**', ''), 'reviewed': row[4].replace('**', ''),
            'approved': row[5].replace('**', ''),
        })

    footer = _footer(document, warnings)
    if not footer['revision_label']:
        match = re.search(r'Rev\s*(\d{1,3})', getattr(file, 'name', '') or '', re.I)
        if match:
            footer['revision_label'] = match.group(1).zfill(2)
            warnings.append('The revision number was taken from the file name.')
        else:
            warnings.append('No revision number was found.')
    for key, label_text in (('prepared', 'Prepared'), ('reviewed', 'Reviewed'), ('approved', 'Approved')):
        person = footer[key]
        if not person.get('name'):
            warnings.append(f'{label_text} by: no name in the footer.')
        elif not person.get('date'):
            warnings.append(f'{label_text} by: no date in the footer ("{person.get("date_text") or "blank"}").')
    if not footer['effective_date']:
        warnings.append('No effective date in the footer.')
    if footer['revision_label'] and not any(h['revision'] == footer['revision_label'] for h in history):
        warnings.append(f'The revision history has no row for Rev {footer["revision_label"]}; '
                        'record its description.')

    try:
        content = clean({'sections': sections})
    except ContentError as exc:
        raise DocxImportError(f'The text could not be read: {exc}') from exc

    return {
        'title': title, 'doc_number': doc_number, 'type_text': doc_type,
        'history': history, 'footer': footer, 'content': content,
        'logo': _logo(file), 'warnings': warnings,
    }


def to_json(parsed: dict) -> dict:
    """The preview as JSON (dates as ISO strings, no logo bytes)."""
    def person(p):
        return {'name': p.get('name', ''), 'role': p.get('role', ''),
                'date': p['date'].isoformat() if p.get('date') else None}
    footer = parsed['footer']
    return {
        'title': parsed['title'], 'doc_number': parsed['doc_number'], 'type_text': parsed['type_text'],
        'revision_label': footer['revision_label'],
        'effective_date': footer['effective_date'].isoformat() if footer['effective_date'] else None,
        'prepared': person(footer['prepared']), 'reviewed': person(footer['reviewed']),
        'approved': person(footer['approved']),
        'history': [{**h, 'date': h['date'].isoformat() if h['date'] else None} for h in parsed['history']],
        'content': parsed['content'], 'has_logo': bool(parsed['logo']), 'warnings': parsed['warnings'],
    }


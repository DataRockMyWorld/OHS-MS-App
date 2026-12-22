"""
Read an approved GPS document from its PDF, for documents whose Word source is
gone. Gives the same result as ``docx_import.parse`` so the import service and
preview are shared.

The PDF must be a text PDF in the GPS layout (as exported from Word or Writer):

- page 1: title, DOCUMENT TYPE, DOCUMENT NUMBER and the REVISION HISTORY table;
- a Contents page (optional, skipped);
- body: numbered section headings (bold, 13 pt) and "Appendix …" headings,
  sub-headings (bold, 11 pt, "8.1 …"), paragraphs, "•" bullets and ruled tables;
- every page: the Prepared / Reviewed / Approved table and the band with the
  revision and effective date.

Sizes are compared with the body text size, so a document set in another size
still reads. Scanned PDFs (no text) are refused.
"""
import re
from collections import Counter

import pdfplumber

from .content import ContentError, clean
from .docx_import import DocxImportError, SECTION_NUMBER_RE, parse_date

SUB_NUMBER_RE = re.compile(r'^\d+(?:\.\d+)+\.?\s+')
HYPHENS = ('-', '\u2010', '\u2011', '\ufffe', '\u00ad')
LINE_GAP = 4.5          # more space than this between lines starts a new paragraph
FOOTER_SLACK = 4


class PdfImportError(DocxImportError):
    pass


def _bold(word: dict) -> bool:
    return 'bold' in word['fontname'].lower()


def _join(lines: list[str]) -> str:
    """Wrapped lines back into one text: a line-end hyphen joins the words without a space."""
    out = ''
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if not out:
            out = line
        elif out.endswith(HYPHENS):
            out = out[:-1] + '-' + line if out[-1] in ('\ufffe', '\u00ad') else out + line
        else:
            out += ' ' + line
    return out.replace('\ufffe', '-').replace('\u00ad', '-')


def _marked(words: list[dict]) -> str:
    """Words of one line as text, with **bold** runs when the line mixes bold and regular."""
    if not words:
        return ''
    if all(_bold(w) for w in words) or not any(_bold(w) for w in words):
        return ' '.join(w['text'] for w in words)
    parts: list[tuple[bool, list[str]]] = []
    for w in words:
        if parts and parts[-1][0] == _bold(w):
            parts[-1][1].append(w['text'])
        else:
            parts.append((_bold(w), [w['text']]))
    return ' '.join(f"**{' '.join(t)}**" if bold else ' '.join(t) for bold, t in parts)


def _lines(words: list[dict]) -> list[dict]:
    """Group words into lines by their top, left to right."""
    lines: list[dict] = []
    for w in sorted(words, key=lambda w: (round(w['top']), w['x0'])):
        if lines and abs(lines[-1]['top'] - w['top']) < 2.5:
            lines[-1]['words'].append(w)
            lines[-1]['bottom'] = max(lines[-1]['bottom'], w['bottom'])
        else:
            lines.append({'top': w['top'], 'bottom': w['bottom'], 'words': [w]})
    for line in lines:
        line['words'].sort(key=lambda w: w['x0'])
        first = line['words'][0]
        line['x0'] = first['x0']
        line['size'] = max(w['size'] for w in line['words'])
        line['bold'] = all(_bold(w) for w in line['words'])
        line['text'] = ' '.join(w['text'] for w in line['words'])
    return lines


def _inside(word: dict, boxes: list[tuple]) -> bool:
    cx, cy = (word['x0'] + word['x1']) / 2, (word['top'] + word['bottom']) / 2
    return any(x0 <= cx <= x1 and top <= cy <= bottom for x0, top, x1, bottom in boxes)


def _footer_top(page) -> float:
    """Top of the Prepared / Reviewed / Approved table: the lowest 'PREPARED BY' on the page."""
    hits = [w['top'] for w in page.extract_words() if w['text'] == 'PREPARED' and w['top'] > page.height / 2]
    return (max(hits) - FOOTER_SLACK - 6) if hits else page.height - 80


def _cell(text: str | None) -> str:
    return _join((text or '').split('\n'))


def _table(table) -> dict | None:
    rows = [[_cell(c) for c in row] for row in table.extract()]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return None
    width = max(len(r) for r in rows)
    rows = [r + [''] * (width - len(r)) for r in rows]
    widths = None
    first = table.rows[0].cells
    if len(first) == width and all(c is not None for c in first):
        widths = [round(c[2] - c[0], 1) for c in first]
    return {'rows': rows, 'widths': widths}


def _person(text: str) -> dict:
    lines = [line.strip() for line in (text or '').split('\n') if line.strip()]
    name = lines[0] if lines else ''
    role = lines[1] if len(lines) > 1 else ''
    rest = ' '.join(lines[2:])
    return {'name': name, 'role': role, 'date': parse_date(rest), 'date_text': rest.split(':', 1)[-1].strip()}


def _footer(page, warnings: list) -> dict:
    top = _footer_top(page)
    area = page.crop((0, top, page.width, page.height))
    footer = {'prepared': {}, 'reviewed': {}, 'approved': {}, 'revision_label': '', 'effective_date': None,
              'doc_number': ''}
    for table in area.find_tables():
        rows = table.extract()
        for index, row in enumerate(rows[:-1]):
            if row and (row[0] or '').strip().upper().startswith('PREPARED'):
                cells = rows[index + 1]
                if len(cells) >= 3:
                    footer['prepared'], footer['reviewed'], footer['approved'] = (_person(c) for c in cells[:3])
                break
    if not footer['approved']:
        warnings.append('No Prepared / Reviewed / Approved table was found in the footer.')
    band = ' '.join((area.extract_text() or '').split())
    if match := re.search(r'Revision\s+(\d{1,3})\b', band):
        footer['revision_label'] = match.group(1).zfill(2)
    if match := re.search(r'Effective date:\s*([0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{4})', band):
        footer['effective_date'] = parse_date(match.group(1))
    if match := re.search(r'\b([A-Z]{2,}(?:-[A-Z0-9]+)+)\s+Revision\b', band):
        footer['doc_number'] = match.group(1)
    return footer


def _cover(page, footer_top: float) -> tuple[str, str, str, list[list[str]]]:
    area = page.crop((0, 0, page.width, footer_top))
    tables = area.find_tables()
    history: list[list[str]] = []
    for table in tables:
        rows = [[_cell(c) for c in row] for row in table.extract()]
        if rows and rows[0] and rows[0][0].upper().startswith('REV'):
            history = rows[1:]
    boxes = [t.bbox for t in tables]
    words = [w for w in area.extract_words(extra_attrs=['fontname', 'size']) if not _inside(w, boxes)]
    title, doc_type, doc_number, label = [], '', '', None
    for line in _lines(words):
        text = line['text'].strip()
        upper = text.upper()
        if upper == 'DOCUMENT TYPE':
            label = 'type'
        elif upper == 'DOCUMENT NUMBER':
            label = 'number'
        elif upper == 'REVISION HISTORY':
            label = 'done'
        elif label == 'type' and not doc_type:
            doc_type = text
        elif label == 'number' and not doc_number:
            doc_number = re.sub(r'\s+', '', text).upper()
        elif label is None and line['size'] >= 16:
            title.append(text)
    return _join(title), doc_type, doc_number, history


class _Body:
    """Turns the body pages, top to bottom, into sections of blocks."""

    def __init__(self, body_size: float, warnings: list):
        self.body_size, self.warnings = body_size, warnings
        self.sections: list[dict] = []
        self.open: dict | None = None        # paragraph or bullet item being collected
        self.last_bottom: float | None = None
        self.last_kind = ''                  # what the previous line was
        self.new_page = False

    @property
    def blocks(self) -> list:
        return self.sections[-1]['blocks']

    def _close(self):
        if self.open is None:
            return
        text = _join(self.open['lines'])
        if self.open['kind'] == 'bullet':
            if self.open['continues'] and self.blocks and self.blocks[-1]['type'] == 'bullets':
                self.blocks[-1]['items'].append(text)
            else:
                self.blocks.append({'type': 'bullets', 'items': [text]})
        elif text:
            self.blocks.append({'type': 'paragraph', 'text': text})
        self.open = None

    def line(self, line: dict):
        text = line['text'].strip()
        size = line['size']
        gap = None if self.last_bottom is None else line['top'] - self.last_bottom
        new_page, self.new_page = self.new_page, False
        self.last_bottom = line['bottom']
        if line['bold'] and size >= self.body_size + 2.5 and text.lower() != 'contents':
            self._close()
            if text.lower().startswith('appendix'):
                self.sections.append({'heading': text, 'appendix': True, 'blocks': []})
            else:
                if not SECTION_NUMBER_RE.match(text):
                    self.warnings.append(f'"{text[:60]}" is a heading without a number.')
                self.sections.append({'heading': SECTION_NUMBER_RE.sub('', text).strip(), 'blocks': []})
            self.last_kind = 'heading'
            return
        if not self.sections:
            return                                   # Contents page and anything before section 1
        if line['bold'] and size >= self.body_size + 0.5:
            if self.last_kind == 'subheading' and gap is not None and gap < LINE_GAP:
                self.blocks[-1]['text'] = _join([self.blocks[-1]['text'], text])
            else:
                self._close()
                self.blocks.append({'type': 'subheading', 'text': SUB_NUMBER_RE.sub('', text)})
            self.last_kind = 'subheading'
            return
        words = line['words']
        bullet = words[0]['text'].startswith('•')
        # A line at the top of a page carries on what the last page left open, unless that ended a sentence.
        carries = (new_page and self.open is not None
                   and not _join(self.open['lines']).endswith(('.', ':', ';', '?', '!')))
        if bullet:
            continues = self.open is not None and self.open['kind'] == 'bullet'
            self._close()
            rest = words[1:] if words[0]['text'] == '•' else (
                [{**words[0], 'text': words[0]['text'].lstrip('•').strip()}] + words[1:])
            self.open = {'kind': 'bullet', 'lines': [_marked(rest)], 'continues': continues,
                         'x0': rest[0]['x0'] if rest else line['x0']}
            self.last_kind = 'bullet'
            return
        if self.open and (carries or (gap is not None and gap < LINE_GAP)) and (
                self.open['kind'] == 'paragraph' or line['x0'] >= self.open['x0'] - 2):
            self.open['lines'].append(_marked(words))
            return
        self._close()
        self.open = {'kind': 'paragraph', 'lines': [_marked(words)], 'x0': line['x0']}
        self.last_kind = 'paragraph'

    def table(self, table: dict, first_on_page: bool):
        if not self.sections:
            return
        self._close()
        self.new_page = False
        rows = table['rows']
        previous = self.blocks[-1] if self.blocks else None
        self.last_kind = 'table'
        if (first_on_page and previous and previous['type'] == 'table'
                and len(previous['rows'][0]) == len(rows[0])):
            # A table that runs over the page: drop the repeated header row.
            if rows[0] == previous['rows'][0]:
                rows = rows[1:]
            previous['rows'].extend(rows)
            return
        if len(rows) < 2:
            self.warnings.append(f'A one-row table in section {len(self.sections)} was kept as a paragraph.')
            self.blocks.append({'type': 'paragraph', 'text': ' · '.join(c for c in rows[0] if c)})
            return
        item = {'type': 'table', 'rows': rows}
        if table['widths']:
            item['widths'] = table['widths']
        self.blocks.append(item)

    def page_break(self):
        self.new_page = True
        self.last_bottom = None

    def finish(self) -> list[dict]:
        self._close()
        return self.sections


def parse(file) -> dict:
    """Read a GPS document PDF (file-like). Raises PdfImportError when it can't be read."""
    try:
        pdf = pdfplumber.open(file)
        pages = list(pdf.pages)
    except Exception as exc:  # noqa: BLE001 - pdfminer raises several types for bad files
        raise PdfImportError('This file could not be read as a PDF.') from exc
    if not pages:
        raise PdfImportError('The PDF has no pages.')
    if not any(p.chars for p in pages[:3]):
        raise PdfImportError('This PDF has no text (is it a scan?). Import the Word file instead.')

    warnings: list[str] = []
    footer = _footer(pages[0], warnings)
    title, doc_type, doc_number, history_rows = _cover(pages[0], _footer_top(pages[0]))

    # The body text size is the commonest size after the cover, above the footer.
    sizes = Counter(round(c['size'], 1) for p in pages[1:] for c in p.crop((0, 0, p.width, _footer_top(p))).chars
                    if c['text'].strip())
    body_size = sizes.most_common(1)[0][0] if sizes else 10.0
    body = _Body(body_size, warnings)

    for page in pages[1:]:
        area = page.crop((0, 0, page.width, _footer_top(page)))
        tables = area.find_tables()
        boxes = [t.bbox for t in tables]
        words = [w for w in area.extract_words(extra_attrs=['fontname', 'size']) if not _inside(w, boxes)]
        items = [('line', line['top'], line) for line in _lines(words)]
        items += [('table', t.bbox[1], t) for t in tables]
        items.sort(key=lambda item: item[1])
        body.page_break()
        for index, (kind, _top, value) in enumerate(items):
            if kind == 'line':
                body.line(value)
            elif (table := _table(value)) is not None:
                body.table(table, first_on_page=index == 0)
    sections = body.finish()
    if not sections:
        raise PdfImportError('No numbered sections were found; is this a GPS controlled document?')
    for section in sections:
        if not section['blocks']:
            warnings.append(f'Section "{section["heading"]}" has no text.')
            section['blocks'].append({'type': 'paragraph', 'text': '—'})

    if not title:
        warnings.append('No title was found on the cover.')
    if not doc_number:
        doc_number = footer.get('doc_number', '')
        if not doc_number:
            warnings.append('No document number was found on the cover.')
    elif footer.get('doc_number') and footer['doc_number'] != doc_number:
        warnings.append(f'The footer says {footer["doc_number"]} but the cover says {doc_number}.')

    history = []
    for row in history_rows:
        if len(row) < 6 or not any(cell.strip() for cell in row):
            continue
        history.append({
            'revision': row[0].strip().zfill(2) if row[0].strip().isdigit() else row[0].strip(),
            'date': parse_date(row[1]), 'description': row[2].strip(),
            'prepared': row[3], 'reviewed': row[4], 'approved': row[5],
        })
    if not footer['revision_label']:
        warnings.append('No revision number was found in the footer.')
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
        raise PdfImportError(f'The text could not be read: {exc}') from exc
    return {
        'title': title, 'doc_number': doc_number, 'type_text': doc_type,
        'history': history, 'footer': footer, 'content': content, 'logo': None, 'warnings': warnings,
    }

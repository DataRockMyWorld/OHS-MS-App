"""
The text of a document written in the app.

    {"sections": [
        {"heading": "Purpose and scope", "blocks": [
            {"type": "paragraph", "text": "Plain text with **bold** parts."},
            {"type": "subheading", "text": "Assignment communication and escalation"},
            {"type": "bullets", "items": ["First", "Second"]},
            {"type": "table", "rows": [["Term", "Definition"], ["Incident", "…"]], "widths": [2, 5]}
        ]}
    ]}

Sections are numbered when printed (1., 2., …), so headings carry no number.
A section with ``"appendix": true`` is printed unnumbered under its own
heading (for example "Appendix A — Decision guide"), after the numbered ones.
A table's first row is its header. ``widths`` are relative column widths and
optional. Text is plain: ``**…**`` marks bold, a line break starts a new line.
"""
import copy
import re

BLOCK_TYPES = ('paragraph', 'subheading', 'bullets', 'table')
MAX_SECTIONS = 60
MAX_BLOCKS = 200
MAX_TEXT = 6000
MAX_HEADING = 200
MAX_ROWS = 120
MAX_COLUMNS = 8
MAX_ITEMS = 60


class ContentError(ValueError):
    pass


def _text(value, label: str, limit: int = MAX_TEXT, required: bool = True) -> str:
    if not isinstance(value, str):
        raise ContentError(f'{label} must be text.')
    value = value.replace('\r\n', '\n').strip()
    if required and not value:
        raise ContentError(f'{label} is empty.')
    if len(value) > limit:
        raise ContentError(f'{label} is longer than {limit} characters.')
    return value


def clean(content) -> dict:
    """Check the structure and return a tidy copy. Raises ContentError with a readable message."""
    if not isinstance(content, dict) or not isinstance(content.get('sections'), list):
        raise ContentError('The text must be a list of sections.')
    sections = content['sections']
    if not sections:
        raise ContentError('Add at least one section.')
    if len(sections) > MAX_SECTIONS:
        raise ContentError(f'A document can have at most {MAX_SECTIONS} sections.')
    out = []
    for s_index, section in enumerate(sections, start=1):
        where = f'Section {s_index}'
        if not isinstance(section, dict):
            raise ContentError(f'{where} is not readable.')
        heading = _text(section.get('heading', ''), f'{where} heading', MAX_HEADING)
        blocks = section.get('blocks', [])
        if not isinstance(blocks, list):
            raise ContentError(f'{where} has unreadable content.')
        if len(blocks) > MAX_BLOCKS:
            raise ContentError(f'{where} has more than {MAX_BLOCKS} blocks.')
        cleaned = []
        for b_index, block in enumerate(blocks, start=1):
            at = f'{where}, block {b_index}'
            kind = block.get('type') if isinstance(block, dict) else None
            if kind not in BLOCK_TYPES:
                raise ContentError(f'{at} has an unknown type.')
            if kind in ('paragraph', 'subheading'):
                limit = MAX_HEADING if kind == 'subheading' else MAX_TEXT
                cleaned.append({'type': kind, 'text': _text(block.get('text', ''), at, limit)})
            elif kind == 'bullets':
                items = block.get('items')
                if not isinstance(items, list) or not items:
                    raise ContentError(f'{at}: add at least one bullet.')
                if len(items) > MAX_ITEMS:
                    raise ContentError(f'{at} has more than {MAX_ITEMS} bullets.')
                cleaned.append({'type': 'bullets', 'items': [_text(i, f'{at}, bullet') for i in items]})
            else:
                rows = block.get('rows')
                if not isinstance(rows, list) or len(rows) < 2:
                    raise ContentError(f'{at}: a table needs a header row and at least one row.')
                if len(rows) > MAX_ROWS:
                    raise ContentError(f'{at} has more than {MAX_ROWS} rows.')
                width = len(rows[0]) if isinstance(rows[0], list) else 0
                if not 1 <= width <= MAX_COLUMNS:
                    raise ContentError(f'{at}: a table has 1 to {MAX_COLUMNS} columns.')
                table = []
                for row in rows:
                    if not isinstance(row, list) or len(row) != width:
                        raise ContentError(f'{at}: every row needs {width} cells.')
                    table.append([_text(c, f'{at}, cell', required=False) for c in row])
                if not any(table[0]):
                    raise ContentError(f'{at}: the header row is empty.')
                item = {'type': 'table', 'rows': table}
                widths = block.get('widths')
                if widths is not None:
                    if (not isinstance(widths, list) or len(widths) != width
                            or not all(isinstance(w, (int, float)) and w > 0 for w in widths)):
                        raise ContentError(f'{at}: column widths do not match the columns.')
                    item['widths'] = [round(float(w), 3) for w in widths]
                cleaned.append(item)
        entry = {'heading': heading, 'blocks': cleaned}
        if section.get('appendix') is True:
            entry['appendix'] = True
        out.append(entry)
    return {'sections': out}


def duplicate(content) -> dict | None:
    return copy.deepcopy(content) if content else None


def summary(content) -> dict:
    """Counts shown in the import preview and the editor."""
    sections = (content or {}).get('sections', [])
    blocks = [b for s in sections for b in s['blocks']]
    return {
        'sections': len(sections),
        'tables': sum(1 for b in blocks if b['type'] == 'table'),
        'paragraphs': sum(1 for b in blocks if b['type'] == 'paragraph'),
        'subheadings': sum(1 for b in blocks if b['type'] == 'subheading'),
        'bullets': sum(1 for b in blocks if b['type'] == 'bullets'),
    }


BOLD = re.compile(r'\*\*(.+?)\*\*', re.S)


def plain(text: str) -> str:
    return BOLD.sub(r'\1', text)

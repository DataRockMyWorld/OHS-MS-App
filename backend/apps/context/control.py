"""
Document control of the context registers (GPS-HSF-410-001, -420-001, -610-001).

The workbook cover says which revision is current, who prepared, checked and approved
it, and when. ``read_cover`` takes that from any of the three covers (they share one
layout); ``save_control`` records it with history. An older revision never replaces a
newer one, and a cover that says nothing about approval leaves the status as it is.
"""
import re
from datetime import date, datetime

from django.db import transaction
from django.utils import timezone

from .constants import ControlStatus, EventKind, REGISTER_DOCUMENT_NUMBERS, Register
from .models import ContextEvent, RegisterControl
from .services import ContextServiceError, require_manager

CONTROLLED = (Register.ISSUES, Register.PARTIES, Register.RISKS, Register.HIRA, Register.TRAINING)
FIELDS = ['document_number', 'revision', 'revision_date', 'revision_reason', 'status', 'prepared_by',
          'prepared_function', 'checked_by', 'checked_function', 'approved_by_name', 'approver_function',
          'approved_on', 'approval_note']
LABELS = {
    'document_number': 'Document number', 'revision': 'Revision', 'revision_date': 'Revision date',
    'revision_reason': 'Reason of issue', 'status': 'Status', 'prepared_by': 'Prepared by',
    'prepared_function': 'Prepared by (function)', 'checked_by': 'Checked by', 'checked_function': 'Checked by (function)',
    'approved_by_name': 'Approved by', 'approver_function': 'Approver (function)', 'approved_on': 'Approval date',
    'approval_note': 'Approval note',
}
UNRECORDED = re.compile(r'not recorded|unrecorded|not supplied|pending|—|^-$', re.I)


def _text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip() if value is not None else ''


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    m = re.search(r'\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b', _text(value))
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _rev(text) -> int | None:
    m = re.match(r'\s*(\d{1,3})\b', _text(text))
    return int(m.group(1)) if m else None


def read_cover(wb) -> dict:
    """What the cover states; keys are left out when the cover does not say."""
    ws = next((w for w in wb.worksheets if 'COVER' in w.title.upper()), wb.worksheets[0])
    cells = [(c.row, c.column, c.value) for row in ws.iter_rows(max_row=min(ws.max_row, 60)) for c in row
             if c.value not in (None, '')]
    found, people = {}, {}
    for r, col, value in cells:
        text = _text(value)
        if m := re.match(r'Revision:?\s*(\d{1,3})\b\s*\|?\s*(.*)$', text, re.I):
            found['revision'], rest = m.group(1).zfill(2), m.group(2)
            if re.search(r'not approved|draft|pending|for (internal )?review', rest, re.I):
                found['status'] = ControlStatus.DRAFT
            elif re.search(r'approved', rest, re.I):
                found['status'] = ControlStatus.APPROVED
        elif m := re.match(r'Revision date:?\s*(.*)$', text, re.I):
            found['revision_date'] = parse_date(m.group(1))
        elif m := re.match(r'(Approval date|Recorded approval):?\s*(.*)$', text, re.I):
            rest = m.group(2).strip()
            # "22.10.2026 (earlier issue; current approval date unrecorded)" is not this revision's approval.
            found['approved_on'] = None if UNRECORDED.search(rest) else parse_date(rest)
            found['approval_note'] = f'{m.group(1)}: {rest}' if UNRECORDED.search(rest) or not found['approved_on'] else ''
        elif m := re.match(r'(Prepared|Checked|Approved) by:?\s*(.+)$', text, re.I):
            role = {'prepared': 'prepared_by', 'checked': 'checked_by', 'approved': 'approved_by_name'}[m.group(1).lower()]
            found[role] = m.group(2).strip()
            people[col] = (r, role)
        elif m := re.match(r'DOCUMENT NUMBER:?\s*(\S+)', text, re.I):
            found['document_number'] = m.group(1)
    # "Function: MD" sits below the name it belongs to.
    function_of = {'prepared_by': 'prepared_function', 'checked_by': 'checked_function',
                   'approved_by_name': 'approver_function'}
    for r, col, value in cells:
        if (m := re.match(r'Function:?\s*(.+)$', _text(value), re.I)) and col in people and 0 < r - people[col][0] <= 3:
            found[function_of[people[col][1]]] = m.group(1).strip()
    # Revision table: rows above the "Rev | Reason of Issue | Date | Prepared | Checked | Approved" header.
    header = next(((r, col) for r, col, v in cells if _text(v).upper() == 'REV'), None)
    if header:
        hr, hc = header
        table = []
        for r in range(1, hr):
            row = {col: v for rr, col, v in cells if rr == r}
            if _rev(row.get(hc)) is None:
                continue
            table.append({'rev': str(_rev(row.get(hc))).zfill(2), 'reason': _text(row.get(hc + 1)),
                          'date': (parse_date(row.get(hc + 2)) or _text(row.get(hc + 2))).__str__(),
                          'prepared': _text(row.get(hc + 3)), 'checked': _text(row.get(hc + 4)),
                          'approved': _text(row.get(hc + 5))})
        found['revisions'] = table
        current = next((t for t in table if t['rev'] == found.get('revision')), None)
        if current:
            found['revision_reason'] = current['reason']
    return found


def _plain(value):
    return value.isoformat() if isinstance(value, date) else value


@transaction.atomic
def save_control(*, organization_id, register: str, data: dict, by, batch=None, note: str = ''):
    """Create or update a register's document control; returns (control, {field: [before, after]})."""
    require_manager(by)
    if register not in CONTROLLED:
        raise ContextServiceError('Document control is kept for the issues, interested parties, risks, HIRA and training registers.')
    control = RegisterControl.objects.select_for_update().filter(organization_id=organization_id,
                                                                  register=register).first()
    creating = control is None
    control = control or RegisterControl(organization_id=organization_id, register=register,
                                         document_number=REGISTER_DOCUMENT_NUMBERS[register])
    before = {f: _plain(getattr(control, f)) for f in FIELDS}
    for f in FIELDS + ['revisions']:
        if f in data:
            value = data[f]
            setattr(control, f, value if value is not None or f in ('revision_date', 'approved_on') else '')
    if control.approved_on and control.approved_on > timezone.localdate():
        raise ContextServiceError('The approval date is in the future.')
    if control.status == ControlStatus.APPROVED and not control.approved_by_name.strip():
        raise ContextServiceError('Name who approved the register (normally the Managing Director).')
    if control.approved_on and control.status != ControlStatus.APPROVED:
        raise ContextServiceError('An approval date needs the status Approved.')
    control.updated_by = by
    control.save()
    after = {f: _plain(getattr(control, f)) for f in FIELDS}
    changes = {LABELS[f]: [before[f] or None, after[f] or None] for f in FIELDS if (before[f] or None) != (after[f] or None)}
    if changes or creating:
        approved = before['status'] != ControlStatus.APPROVED and control.status == ControlStatus.APPROVED
        ContextEvent.objects.create(
            organization_id=organization_id, register=register, entry_id=control.pk,
            ref=f'{control.document_number} Rev {control.revision}'[:20],
            kind=EventKind.APPROVED if approved else EventKind.CONTROL, changes=changes, import_batch=batch,
            actor=by, note=note)
    return control, changes


def from_import(*, organization_id, register: str, cover: dict, document_number: str, by, batch) -> dict:
    """The import preview row for the cover page."""
    current = RegisterControl.objects.filter(organization_id=organization_id, register=register).first()
    data = {k: v for k, v in cover.items() if k in FIELDS + ['revisions']}
    for k in ('revision_date', 'approved_on'):
        if isinstance(data.get(k), str):
            data[k] = date.fromisoformat(data[k]) if data[k] else None
    if document_number:
        data['document_number'] = document_number
    row = {'sheet': 'Cover Page', 'row': 0, 'ref': data.get('document_number', ''), 'file_ref': '',
           'title': f"Document control: revision {data.get('revision', '?')}"
                    + (', approved' if data.get('status') == ControlStatus.APPROVED else ''),
           'status': 'unchanged', 'changes': [], 'messages': []}
    new_rev, old_rev = _rev(data.get('revision')), _rev(current.revision if current else None)
    if current and new_rev is not None and old_rev is not None and new_rev < old_rev:
        row['messages'].append(f'This file is revision {data["revision"]}; the register is at revision '
                               f'{current.revision}. Document control is kept as it is.')
        return row
    if new_rev is not None and old_rev is not None and new_rev > old_rev:
        # A new revision: what the new cover leaves out is not carried over from the old one.
        for k in ('revision_date', 'approved_on'):
            data.setdefault(k, None)
        data.setdefault('approval_note', '')
        data.setdefault('revision_reason', '')
        data.setdefault('status', ControlStatus.DRAFT)
    control, changes = save_control(organization_id=organization_id, register=register, data=data, by=by,
                                    batch=batch, note=f'{batch.file_name}, cover page')
    row['status'] = 'new' if current is None else ('changed' if changes else 'unchanged')
    row['changes'] = [{'field': k, 'label': k, 'before': v[0], 'after': v[1]} for k, v in changes.items()]
    if control.status == ControlStatus.APPROVED and not control.approved_on:
        row['messages'].append('Approved, but the cover gives no approval date. Record it in the app when known.')
    return row


def control_data(control: RegisterControl | None, register: str) -> dict:
    if control is None:
        return {'register': register, 'document_number': REGISTER_DOCUMENT_NUMBERS[register], 'revision': '',
                'status': ControlStatus.DRAFT, 'status_display': 'Not recorded', 'recorded': False}
    data = {f: _plain(getattr(control, f)) for f in FIELDS}
    return {**data, 'register': register, 'recorded': True, 'status_display': control.get_status_display(),
            'revisions': control.revisions, 'updated_at': control.updated_at,
            'updated_by': control.updated_by.full_name if control.updated_by else None}


def controls(organization_id) -> dict:
    found = {c.register: c for c in RegisterControl.objects.filter(organization_id=organization_id)
             .select_related('updated_by')}
    return {r: control_data(found.get(r), r) for r in CONTROLLED}

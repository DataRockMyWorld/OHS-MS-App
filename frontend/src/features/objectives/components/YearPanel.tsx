import { useState, type ReactNode } from 'react';
import { formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '@/features/context/format';
import { useApproveYear, useCloseYear } from '../hooks';
import type { ObjectiveYear } from '../types';
import { YearBadge } from './parts';

function Approve({ year, onDone }: { year: ObjectiveYear; onDone: () => void }) {
  const approve = useApproveYear(year.id);
  const [form, setForm] = useState({ approved_by_name: year.approver, approved_on: today(), evidence: '' });
  return (
    <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => {
      e.preventDefault();
      approve.mutate(form, { onSuccess: onDone });
    }}>
      <p className="text-sm text-neutral-700 sm:col-span-2">
        Record top management’s decision on the whole {year.year} plan. Afterwards, changing an objective, target, weight or step needs a reason.
      </p>
      <div><label className={label} htmlFor="ap-by">Approved by</label>
        <input id="ap-by" className={input} value={form.approved_by_name} onChange={(e) => setForm({ ...form, approved_by_name: e.target.value })} /></div>
      <div><label className={label} htmlFor="ap-on">Approved on</label>
        <input id="ap-on" type="date" max={today()} className={input} value={form.approved_on} onChange={(e) => setForm({ ...form, approved_on: e.target.value })} /></div>
      <div className="sm:col-span-2"><label className={label} htmlFor="ap-ev">Evidence of approval</label>
        <input id="ap-ev" className={input} placeholder="Signed register, minutes or email, and where it is kept" value={form.evidence}
               onChange={(e) => setForm({ ...form, evidence: e.target.value })} /></div>
      {approve.error && <p role="alert" className="text-sm text-red-700 sm:col-span-2">{apiError(approve.error)}</p>}
      <div className="flex gap-2 sm:col-span-2"><button className={primary} disabled={approve.isPending}>Record approval</button>
        <button type="button" className={secondary} onClick={onDone}>Cancel</button></div>
    </form>
  );
}

function Close({ year, onDone }: { year: ObjectiveYear; onDone: () => void }) {
  const close = useCloseYear(year.id);
  const [note, setNote] = useState('');
  if (year.closing_gaps.length) {
    return (
      <div className="space-y-2 text-sm">
        <p>Before {year.year} can be closed:</p>
        <ul className="list-disc space-y-0.5 pl-5 text-neutral-700">{year.closing_gaps.map((g) => <li key={g}>{g}</li>)}</ul>
        <button type="button" className={secondary} onClick={onDone}>OK</button>
      </div>
    );
  }
  return (
    <form className="space-y-3" onSubmit={(e) => {
      e.preventDefault();
      close.mutate(note, { onSuccess: onDone });
    }}>
      <p className="text-sm text-neutral-700">Closing makes the {year.year} register read-only. This cannot be undone in the app.</p>
      <div><label className={label} htmlFor="cl-note">Closing note</label>
        <textarea id="cl-note" rows={2} className={input} value={note} onChange={(e) => setNote(e.target.value)} /></div>
      {close.error && <p role="alert" className="text-sm text-red-700">{apiError(close.error)}</p>}
      <div className="flex gap-2"><button className={primary} disabled={close.isPending}>Close {year.year}</button>
        <button type="button" className={secondary} onClick={onDone}>Cancel</button></div>
    </form>
  );
}

/** One line: document number, revision, approval, score to date. The rest, and HSE's yearly steps, open below it. */
export default function YearPanel({ year, manager, extra }: { year: ObjectiveYear; manager: boolean; extra?: ReactNode }) {
  const [open, setOpen] = useState<'details' | 'approve' | 'close' | null>(null);
  const done = () => setOpen(null);
  const people = [year.prepared_by && `Prepared by ${year.prepared_by}`, year.checked_by && `checked by ${year.checked_by}`].filter(Boolean).join(' · ');
  return (
    <div className="space-y-2 text-sm">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-neutral-700">
        <span>{year.document_number}{year.revision && ` · Revision ${year.revision}`}</span>
        <YearBadge status={year.status} text={year.status_display} />
        {year.status === 'proposed' ? <span>not yet approved{year.approver && ` by the ${year.approver}`}</span>
          : <span>by {year.approved_by_name}{year.approved_on && `, ${formatDate(year.approved_on)}`}</span>}
        {year.closed_on && <span>· closed {formatDate(year.closed_on)}</span>}
        {year.to_date && year.to_date.percent !== null && <span>· score to date <b className="text-ink">{year.to_date.percent}%</b></span>}
        {year.weight_total !== 100 && <span className="font-semibold text-red-700">· weights total {year.weight_total}%</span>}
        <button type="button" className="link text-xs" aria-expanded={open === 'details'} onClick={() => setOpen(open === 'details' ? null : 'details')}>
          {open === 'details' ? 'Hide details' : 'Details'}</button>
        {manager && open !== 'approve' && year.status === 'proposed' && year.objectives > 0 && (
          <button type="button" className="link text-xs" onClick={() => setOpen('approve')}>Record approval</button>
        )}
        {manager && open !== 'close' && year.status === 'approved' && (
          <button type="button" className="link text-xs" onClick={() => setOpen('close')}>Close the year</button>
        )}
      </p>
      {open === 'details' && (
        <div className="space-y-2 rounded border border-divider bg-paper p-3 text-xs text-neutral-700">
          {people && <p>{people}</p>}
          {year.reporting_note && <p>{year.reporting_note}</p>}
          {year.approval_evidence && <p>Approval evidence: {year.approval_evidence}</p>}
          {year.closed_on && <p>Closed {formatDate(year.closed_on)} by {year.closed_by}. {year.closure_note}</p>}
          <p>{year.objectives} objectives · weights total {year.weight_total}%</p>
          {year.quarters && (
            <p>Weighted effectiveness score: {Object.entries(year.quarters).map(([name, s]) => (
              `${name} ${s.percent === null ? 'not scored' : `${s.percent}% (${s.scored} of ${s.objectives} scored)`}`)).join(' · ')}.
              <span className="block text-neutral-600">Calculated by the app: score ÷ 3 × weight, over the objectives scored. Unscored objectives are left out, never counted as 0.</span></p>
          )}
          {extra && <div className="flex flex-wrap gap-4 pt-1">{extra}</div>}
        </div>
      )}
      {open === 'approve' && <div className="card max-w-3xl p-4 sm:p-5"><Approve year={year} onDone={done} /></div>}
      {open === 'close' && <div className="card max-w-3xl p-4 sm:p-5"><Close year={year} onDone={done} /></div>}
    </div>
  );
}

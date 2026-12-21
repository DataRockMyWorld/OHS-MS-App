import { useState } from 'react';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '@/features/context/format';
import { useApproveYear, useCloseYear } from '../hooks';
import type { ObjectiveYear } from '../types';
import { YearBadge } from './parts';

function Approve({ year, onDone }: { year: ObjectiveYear; onDone: () => void }) {
  const approve = useApproveYear(year.id);
  const [form, setForm] = useState({ approved_by_name: year.approver, approved_on: today(), evidence: '' });
  return (
    <form className="grid gap-3 border-t border-divider pt-3 sm:grid-cols-2" onSubmit={(e) => {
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
      <div className="space-y-2 border-t border-divider pt-3 text-sm">
        <p>Before {year.year} can be closed:</p>
        <ul className="list-disc space-y-0.5 pl-5 text-neutral-700">{year.closing_gaps.map((g) => <li key={g}>{g}</li>)}</ul>
        <button type="button" className={secondary} onClick={onDone}>OK</button>
      </div>
    );
  }
  return (
    <form className="space-y-3 border-t border-divider pt-3" onSubmit={(e) => {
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

/** Document control, approval and closure, and the weighted effectiveness score. */
export default function YearPanel({ year, manager }: { year: ObjectiveYear; manager: boolean }) {
  const [open, setOpen] = useState<'approve' | 'close' | null>(null);
  const done = () => setOpen(null);
  const control = [year.document_number, year.revision && `Revision ${year.revision}`, year.prepared_by && `prepared by ${year.prepared_by}`,
    year.checked_by && `checked by ${year.checked_by}`].filter(Boolean).join(' · ');
  const quarters = year.quarters ? Object.entries(year.quarters) : [];
  return (
    <div className={cn('grid gap-3', year.quarters && 'lg:grid-cols-2')}>
      <section className="card space-y-3 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="flex items-center gap-2"><span className="kicker">{year.year} register</span><YearBadge status={year.status} text={year.status_display} /></p>
          {manager && !open && year.status === 'proposed' && year.objectives > 0 && (
            <button type="button" className="link text-sm" onClick={() => setOpen('approve')}>Record approval</button>
          )}
          {manager && !open && year.status === 'approved' && (
            <button type="button" className="link text-sm" onClick={() => setOpen('close')}>Close the year</button>
          )}
        </div>
        <div className="space-y-1 text-sm text-neutral-700">
          <p>{control}</p>
          {year.reporting_note && <p>{year.reporting_note}</p>}
          {year.status === 'proposed'
            ? <p>Proposed targets; not yet approved{year.approver && ` by the ${year.approver}`}.</p>
            : <p title={year.approval_evidence}>Approved by {year.approved_by_name}{year.approved_on && `, ${formatDate(year.approved_on)}`}. {year.approval_evidence}</p>}
          {year.closed_on && <p>Closed {formatDate(year.closed_on)} by {year.closed_by}. {year.closure_note}</p>}
          <p>{year.objectives} objectives · weights total{' '}
            <span className={cn(year.weight_total !== 100 && 'font-semibold text-red-700')}>{year.weight_total}%</span></p>
        </div>
        {open === 'approve' && <Approve year={year} onDone={done} />}
        {open === 'close' && <Close year={year} onDone={done} />}
      </section>
      {year.to_date && (
        <section className="card space-y-3 p-4 sm:p-5">
          <p className="kicker">Weighted effectiveness score</p>
          <dl className="grid grid-cols-5 gap-2">
            {[...quarters, ['To date', year.to_date] as const].map(([name, s]) => (
              <div key={name}>
                <dt className="text-xs text-neutral-600">{name}</dt>
                <dd className="font-heading text-xl font-medium lining-nums tabular-nums text-ink sm:text-2xl">{s.percent === null ? '—' : `${s.percent}%`}</dd>
                <dd className="text-xs text-neutral-600">{name === 'To date' ? `${s.scored} scores` : s.scored ? `${s.scored} of ${s.objectives}, ${s.weight_scored}% of weight` : 'not scored'}</dd>
              </div>
            ))}
          </dl>
          <p className="text-xs text-neutral-600">Calculated by the app, not in the workbook: score ÷ 3 × weight, over the objectives scored. Unscored objectives are left out, never counted as 0.</p>
        </section>
      )}
    </div>
  );
}

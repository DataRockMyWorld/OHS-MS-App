import { useState, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '../format';
import { useSaveControl, useSummary } from '../hooks/useContext';
import type { ContextRegister, RegisterControl } from '../types';

const TABS: [string, string, string, ContextRegister | null][] = [
  ['issues', '/context', 'Issues', 'issues'],
  ['parties', '/context?tab=parties', 'Interested parties', 'parties'],
  ['risks', '/context/risks', 'Risks & opportunities', 'risks'],
  ['reviews', '/context?tab=reviews', 'Reviews & scope', null],
];

function current(pathname: string, search: string): string {
  if (pathname.startsWith('/context/risks')) return 'risks';
  if (pathname.startsWith('/context/parties')) return 'parties';
  if (pathname.startsWith('/context/issues')) return 'issues';
  return new URLSearchParams(search).get('tab') ?? 'issues';
}

/** Who approved the register and when, from its cover page; HSE completes what the cover leaves out. */
function ControlForm({ c, onDone }: { c: RegisterControl; onDone: () => void }) {
  const save = useSaveControl(c.register);
  const [f, setF] = useState({
    status: c.status, revision: c.revision, revision_date: c.revision_date ?? '', approved_by_name: c.approved_by_name ?? '',
    approver_function: c.approver_function ?? '', approved_on: c.approved_on ?? '', approval_note: c.approval_note ?? '',
  });
  const text = (k: keyof typeof f, t: string, type = 'text') => (
    <div><label className={label} htmlFor={`dc-${k}`}>{t}</label>
      <input id={`dc-${k}`} type={type} className={input} value={f[k]} max={type === 'date' ? today() : undefined}
             onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>
  );
  return (
    <form className="grid gap-3 border-t border-divider pt-3 sm:grid-cols-3" onSubmit={(e) => {
      e.preventDefault();
      save.mutate({ ...f, revision_date: f.revision_date || null, approved_on: f.approved_on || null }, { onSuccess: onDone });
    }}>
      <div><label className={label} htmlFor="dc-status">Status</label>
        <select id="dc-status" className={input} value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as RegisterControl['status'] })}>
          <option value="approved">Approved</option><option value="draft">Draft — not approved</option>
        </select></div>
      {text('revision', 'Revision')}
      {text('revision_date', 'Revision date', 'date')}
      {text('approved_by_name', 'Approved by')}
      {text('approver_function', 'Function')}
      {text('approved_on', 'Approval date', 'date')}
      <div className="sm:col-span-3">{text('approval_note', 'Approval note')}</div>
      {save.error && <p role="alert" className="text-sm text-red-700 sm:col-span-3">{apiError(save.error)}</p>}
      <div className="flex gap-2 sm:col-span-3"><button className={primary} disabled={save.isPending}>Save</button>
        <button type="button" className={secondary} onClick={onDone}>Cancel</button></div>
    </form>
  );
}

/** One line: document number, revision, approval. Details and HSE corrections open below it. */
export function DocumentControl({ c, manager }: { c: RegisterControl; manager: boolean }) {
  const [open, setOpen] = useState<'details' | 'edit' | null>(null);
  const approved = c.status === 'approved';
  return (
    <div className="text-sm">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-neutral-700">
        <span>{c.document_number}{c.revision && ` · Revision ${c.revision}`}</span>
        <span className={cn('rounded-sm border px-1.5 py-0.5 text-xs',
          approved ? 'border-emerald-600 bg-emerald-50 text-emerald-900' : 'border-amber-500 bg-amber-50 text-amber-900')}>
          {c.recorded ? c.status_display : 'Approval not recorded'}
        </span>
        {approved && <span>by {c.approved_by_name}{c.approver_function && ` (${c.approver_function})`}
          {c.approved_on ? `, ${formatDate(c.approved_on)}` : ', approval date not recorded'}</span>}
        {c.recorded && (
          <button type="button" className="link text-xs" onClick={() => setOpen(open === 'details' ? null : 'details')}
                  aria-expanded={open === 'details'}>{open === 'details' ? 'Hide details' : 'Details'}</button>
        )}
        {manager && open !== 'edit' && (
          <button type="button" className="link text-xs" onClick={() => setOpen('edit')}>{c.recorded ? 'Edit' : 'Record approval'}</button>
        )}
      </p>
      {open === 'details' && (
        <div className="mt-2 space-y-2 rounded border border-divider bg-paper p-3 text-xs text-neutral-700">
          <p>{[['Prepared', c.prepared_by, c.prepared_function], ['Checked', c.checked_by, c.checked_function],
            ['Approved', c.approved_by_name, c.approver_function]].filter(([, n]) => n)
            .map(([role, n, fn]) => `${role} by ${n}${fn ? ` (${fn})` : ''}`).join(' · ')}</p>
          {c.revision_date && <p>Revision date {formatDate(c.revision_date)}{c.revision_reason && `: ${c.revision_reason}`}</p>}
          {c.approval_note && <p>{c.approval_note}</p>}
          {!!c.revisions?.length && (
            <ul className="space-y-0.5">{c.revisions.map((r) => (
              <li key={r.rev}>Rev {r.rev} · {/^\d{4}-/.test(r.date) ? formatDate(r.date) : r.date} · {r.reason}{r.approved && ` · ${r.approved}`}</li>
            ))}</ul>
          )}
        </div>
      )}
      {open === 'edit' && <ControlForm c={c} onDone={() => setOpen(null)} />}
    </div>
  );
}

/** The context section: title, one action, tabs with counts, and the open register's document control. */
export function ContextHeader({ action }: { action?: ReactNode }) {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { pathname, search } = useLocation();
  const { data: summary } = useSummary();
  const tab = current(pathname, search);
  const counts: Record<string, number | undefined> = { issues: summary?.issues, parties: summary?.parties, risks: summary?.risks };
  const reg = TABS.find(([k]) => k === tab)?.[3];
  const control = reg ? summary?.controls?.[reg] : undefined;
  const reviewDue = summary?.attention.context_review_due;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-heading text-[26px] font-medium text-ink">Context of the organization</h1>
        <div className="flex flex-wrap gap-2">
          {manager && <Link to="/context/import" className={secondary}>Import / export</Link>}
          {manager && action}
        </div>
      </div>
      <nav aria-label="Context registers" className="flex gap-x-6 overflow-x-auto border-b border-divider text-sm">
        {TABS.map(([key, to, text]) => (
          <Link key={key} to={to} aria-current={tab === key ? 'page' : undefined}
                className={cn('-mb-px whitespace-nowrap border-b-2 py-2',
                  tab === key ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>
            {text}
            {counts[key] !== undefined && <span className="ml-1.5 text-xs font-normal text-neutral-500">{counts[key]}</span>}
            {key === 'reviews' && reviewDue && <span className="ml-1.5 inline-block h-1.5 w-1.5 rounded-full bg-amber-500 align-middle" aria-label="review due" />}
          </Link>
        ))}
      </nav>
      {control && <DocumentControl c={control} manager={manager} />}
    </div>
  );
}

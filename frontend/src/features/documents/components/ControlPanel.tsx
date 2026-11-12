import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import { apiError, ghost, input, label, primary, secondary, today } from '../format';
import { useDocumentMutation } from '../hooks/useDocuments';
import { REVIEW_TRIGGER_LABELS, type DocumentDetail, type Revision } from '../types';

function Section({ title, count, children, open }: { title: string; count?: number; children: React.ReactNode; open?: boolean }) {
  return (
    <details className="border-t border-divider pt-3" open={open}>
      <summary className="cursor-pointer text-sm text-accent-700">{title}{count !== undefined && ` (${count})`}</summary>
      <div className="mt-3 space-y-3 text-sm">{children}</div>
    </details>
  );
}

function Reviews({ document }: { document: DocumentDetail }) {
  const { user } = useAuth();
  const [values, setValues] = useState({ reviewed_on: today(), reviewer_name: '', trigger: 'periodic', outcome: 'no_change', note: '' });
  const record = useDocumentMutation(() => documentsApi.recordReview(document.id, values));
  const set = (key: keyof typeof values, value: string) => setValues((v) => ({ ...v, [key]: value }));
  return (
    <Section title="Reviews" count={document.reviews.length}>
      {document.reviews.map((r) => (
        <p key={r.id}>
          {formatDate(r.reviewed_on)} · {r.reviewer_name} · {r.trigger_display} · <b>{r.outcome_display}</b>
          {r.next_review_due && ` · next ${formatDate(r.next_review_due)}`}{r.note && ` — ${r.note}`}
        </p>
      ))}
      {document.reviews.length === 0 && <p className="text-neutral-600">No reviews recorded yet.</p>}
      {can.maintainDocuments(user) && document.current?.state === 'current' && (
        <div className="space-y-2 rounded border border-divider p-3">
          <p className="kicker">Record a review</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <input className={input} type="date" max={today()} aria-label="Review date" value={values.reviewed_on} onChange={(e) => set('reviewed_on', e.target.value)} />
            <input className={input} placeholder="Reviewed by" aria-label="Reviewed by" value={values.reviewer_name} onChange={(e) => set('reviewer_name', e.target.value)} />
            <select className={input} aria-label="Trigger" value={values.trigger} onChange={(e) => set('trigger', e.target.value)}>
              {Object.entries(REVIEW_TRIGGER_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className={input} aria-label="Outcome" value={values.outcome} onChange={(e) => set('outcome', e.target.value)}>
              <option value="no_change">Reviewed, no change</option>
              <option value="revision_required">Revision required</option>
            </select>
          </div>
          <input className={input} placeholder={values.outcome === 'revision_required' ? 'What needs to change' : 'Note (optional)'}
                 aria-label="Review note" value={values.note} onChange={(e) => set('note', e.target.value)} />
          <p className="text-xs text-neutral-600">
            A no-change review moves the next review date by {document.review_period_months} months. A change needs a new
            revision and approval.
          </p>
          <button type="button" className={secondary} disabled={record.isPending} onClick={() => record.mutate(undefined)}>Record review</button>
          {record.error && <p role="alert" className="text-red-700">{apiError(record.error)}</p>}
        </div>
      )}
    </Section>
  );
}

function Copies({ document, inEffect }: { document: DocumentDetail; inEffect: Revision[] }) {
  const { user } = useAuth();
  const copies = document.copies ?? [];
  const out = copies.filter((c) => !c.withdrawn_on);
  const [values, setValues] = useState({
    revision: inEffect[0]?.id ?? '', medium: 'printed', holder_name: '', location: '', issued_on: today(),
    replacement_arrangement: '',
  });
  const issue = useDocumentMutation(() => documentsApi.issueCopy(document.id, values));
  const withdraw = useDocumentMutation((id: string) => documentsApi.withdrawCopy(id, ''));
  const set = (key: keyof typeof values, value: string) => setValues((v) => ({ ...v, [key]: value }));
  return (
    <Section title="Authorised offline and printed copies" count={out.length}>
      <p className="text-xs text-neutral-600">
        Where connectivity is unreliable the HSE Manager may authorize a dated controlled copy. Record its holder and how it
        is replaced; copies of a revision that is no longer current must be replaced or withdrawn.
      </p>
      {copies.map((c) => (
        <div key={c.id} className={cn('flex flex-wrap items-baseline gap-2', c.withdrawn_on && 'text-neutral-500')}>
          <span className="min-w-0 flex-1">
            Copy {c.copy_number} · Rev {c.revision_number} · {c.medium_display} · {c.holder_name}{c.location && `, ${c.location}`} ·
            issued {formatDate(c.issued_on)}
            {c.withdrawn_on ? ` · withdrawn ${formatDate(c.withdrawn_on)}` : ` · ${c.replacement_arrangement}`}
            {c.needs_replacing && <b className="text-red-700"> · replace or withdraw</b>}
          </span>
          {!c.withdrawn_on && (
            <button type="button" className={ghost} disabled={withdraw.isPending} onClick={() => withdraw.mutate(c.id)}>Withdrawn</button>
          )}
        </div>
      ))}
      {hasCapability(user, 'ohs.manage') && inEffect.length > 0 && (
        <div className="space-y-2 rounded border border-divider p-3">
          <p className="kicker">Authorize a copy</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <select className={input} aria-label="Revision" value={values.revision} onChange={(e) => set('revision', e.target.value)}>
              {inEffect.map((r) => <option key={r.id} value={r.id}>Rev {r.revision_number} ({r.state_display})</option>)}
            </select>
            <select className={input} aria-label="Medium" value={values.medium} onChange={(e) => set('medium', e.target.value)}>
              <option value="printed">Printed copy</option>
              <option value="offline">Offline copy on a device</option>
            </select>
            <input className={input} placeholder="Holder (person or team)" aria-label="Holder" value={values.holder_name} onChange={(e) => set('holder_name', e.target.value)} />
            <input className={input} placeholder="Location, e.g. Van 2" aria-label="Location" value={values.location} onChange={(e) => set('location', e.target.value)} />
            <input className={input} type="date" aria-label="Issued on" value={values.issued_on} onChange={(e) => set('issued_on', e.target.value)} />
            <input className={input} placeholder="Replacement arrangement" aria-label="Replacement arrangement" value={values.replacement_arrangement} onChange={(e) => set('replacement_arrangement', e.target.value)} />
          </div>
          <button type="button" className={secondary} disabled={issue.isPending} onClick={() => issue.mutate(undefined)}>Record copy</button>
        </div>
      )}
      {(issue.error || withdraw.error) && <p role="alert" className="text-red-700">{apiError(issue.error ?? withdraw.error)}</p>}
    </Section>
  );
}

function DistributionLog({ revision }: { revision: Revision }) {
  const { data = [] } = useQuery({
    queryKey: ['documents', 'distribution', revision.id],
    queryFn: () => documentsApi.distribution(revision.id),
  });
  const [values, setValues] = useState({ recipient_name: '', method: 'email', note: '' });
  const add = useDocumentMutation(() => documentsApi.recordDistribution(revision.id, values));
  return (
    <Section title={`Distribution of Rev ${revision.revision_number}`} count={data.length}>
      <ul className="max-h-48 space-y-1 overflow-y-auto">
        {data.map((d) => (
          <li key={d.id}>{d.recipient_name} · {d.method_display} · {formatDateTime(d.created_at)}{d.note && ` — ${d.note}`}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <input className={cn(input, 'w-auto flex-1')} placeholder="Recipient" aria-label="Recipient" value={values.recipient_name}
               onChange={(e) => setValues((v) => ({ ...v, recipient_name: e.target.value }))} />
        <select className={cn(input, 'w-auto')} aria-label="Method" value={values.method}
                onChange={(e) => setValues((v) => ({ ...v, method: e.target.value }))}>
          <option value="email">Email or link</option>
          <option value="briefing">Briefing / toolbox talk</option>
          <option value="other">Other</option>
        </select>
        <button type="button" className={secondary} disabled={add.isPending || !values.recipient_name.trim()}
                onClick={() => add.mutate(undefined, { onSuccess: () => setValues((v) => ({ ...v, recipient_name: '' })) })}>
          Add
        </button>
      </div>
      {add.error && <p role="alert" className="text-red-700">{apiError(add.error)}</p>}
    </Section>
  );
}

function Withdraw({ document }: { document: DocumentDetail }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const withdraw = useDocumentMutation(() => documentsApi.withdraw(document.id, reason));
  return (
    <Section title="Withdraw document">
      <p className="text-xs text-neutral-600">
        A withdrawn document is obsolete: no revision stays current, drafts are cancelled and the audience is told.
        Its revisions stay in the archive.
      </p>
      {open ? (
        <div className="space-y-2">
          <label className="block"><span className={label}>Reason (e.g. replaced by …)</span>
            <input className={input} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
          <button type="button" className={primary} disabled={!reason.trim() || withdraw.isPending} onClick={() => withdraw.mutate(undefined)}>
            Withdraw {document.doc_number}
          </button>
        </div>
      ) : <button type="button" className={ghost} onClick={() => setOpen(true)}>Withdraw…</button>}
      {withdraw.error && <p role="alert" className="text-red-700">{apiError(withdraw.error)}</p>}
    </Section>
  );
}

/** Register controls for document controllers (HSP-750 §6–§8). */
export default function ControlPanel({ document }: { document: DocumentDetail }) {
  const { user } = useAuth();
  const current = document.revisions.find((r) => r.state === 'current');
  const inEffect = document.revisions.filter((r) => r.state === 'current' || r.state === 'scheduled');
  const openRequests = (document.change_requests ?? []).filter((c) => c.status === 'submitted');
  return (
    <section className="card p-4 sm:p-5 space-y-1">
      <p className="kicker mb-2">Control</p>
      <div className="space-y-1 pb-2 text-sm">
        <p>Distribution: {document.audience_all ? 'all staff' : document.audience.join(', ') || '—'} · library</p>
        <p>Retention: {document.record_class ? `${document.record_class.name}, ${document.record_class.retention_rule}` : 'not set'}</p>
        <p>Review every {document.review_period_months} months{current?.review_due && ` · next due ${formatDate(current.review_due)}`}</p>
        {document.master_location && <p>Master: {document.master_location}</p>}
        <p>
          Change requests: {openRequests.length} open
          {openRequests.length > 0 && <> · <Link className="link" to="/documents/change-requests">decide</Link></>}
        </p>
      </div>
      {!document.is_withdrawn && <Reviews document={document} />}
      <Copies document={document} inEffect={inEffect} />
      {current && <DistributionLog revision={current} />}
      {hasCapability(user, 'ohs.manage') && !document.is_withdrawn && <Withdraw document={document} />}
      <Section title="History" count={document.history?.length ?? 0}>
        <ol className="space-y-1.5">
          {(document.history ?? []).map((h) => (
            <li key={h.id} className="text-xs text-neutral-700">
              <b className="font-semibold text-ink">{h.event_display}</b> · {h.actor.full_name} · {formatDateTime(h.created_at)}
              {h.comment && ` — ${h.comment}`}
            </li>
          ))}
        </ol>
      </Section>
    </section>
  );
}

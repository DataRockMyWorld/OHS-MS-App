import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { documentsApi, type DocumentFilters } from '../api/documentsApi';
import DocumentTabs from '../components/DocumentTabs';
import StateTag from '../components/StateTag';
import { apiError, input, primary, revisionLabel } from '../format';
import { useDocumentAttention, useDocumentMutation, useDocuments, useDocumentSettings } from '../hooks/useDocuments';
import { CATEGORY_LABELS, type DocumentCategory } from '../types';

const STATES: { value: DocumentFilters['state'] | ''; label: string }[] = [
  { value: '', label: 'All' },
  { value: 'current', label: 'Current' },
  { value: 'in_preparation', label: 'In preparation' },
  { value: 'review_due', label: 'Review due' },
  { value: 'not_in_effect', label: 'Not in effect' },
  { value: 'withdrawn', label: 'Withdrawn' },
];

function AttentionStrip() {
  const { data } = useDocumentAttention(true);
  if (!data) return null;
  const items = [
    { n: data.reviews_due, label: `Reviews due within 30 days${data.reviews_overdue ? ` (${data.reviews_overdue} overdue)` : ''}`, to: '/documents/register?state=review_due' },
    { n: data.awaiting_release + data.drafts, label: 'Revisions in preparation', to: '/documents/register?state=in_preparation' },
    { n: data.copies_to_replace, label: 'Controlled copies to replace or withdraw', to: '/documents/register?state=current' },
    { n: data.change_requests, label: 'Change requests to decide', to: '/documents/change-requests' },
    { n: data.expired_temporary, label: 'Temporary instructions past their validity', to: '/documents/register?state=not_in_effect' },
    { n: data.records_due_disposal, label: 'Records past their retention period', to: '/documents/records?due_disposal=1' },
  ].filter((i) => i.n > 0);
  if (items.length === 0) return null;
  return (
    <section className="rounded border border-divider bg-paper" aria-label="Needs attention">
      <p className="kicker px-4 pt-3">Needs attention</p>
      <ul className="divide-y divide-divider">
        {items.map((i) => (
          <li key={i.label} className="flex items-center gap-3 px-4 py-2.5 text-sm">
            <span className="w-7 font-heading text-lg text-ink">{i.n}</span>
            <span className="min-w-0 flex-1">{i.label}</span>
            <Link to={i.to} className="link">Open →</Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

function NumberingSettings() {
  const { data } = useDocumentSettings(true);
  const [prefix, setPrefix] = useState('');
  const [months, setMonths] = useState(24);
  useEffect(() => {
    if (data) {
      setPrefix(data.id_prefix);
      setMonths(data.review_period_months);
    }
  }, [data]);
  const save = useDocumentMutation(() => documentsApi.updateSettings({ id_prefix: prefix, review_period_months: months }));
  return (
    <details className="rounded border border-divider bg-paper px-4 py-3 text-sm">
      <summary className="cursor-pointer text-accent-700">
        Numbering and review period{data?.id_prefix ? ` · prefix ${data.id_prefix}, review every ${data.review_period_months} months` : ' · prefix not set'}
      </summary>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label>
          <span className="mb-1 block text-neutral-700">ID prefix</span>
          <input className={cn(input, 'w-28 uppercase')} maxLength={10} value={prefix} onChange={(e) => setPrefix(e.target.value)} />
        </label>
        <label>
          <span className="mb-1 block text-neutral-700">Default review period (months)</span>
          <input className={cn(input, 'w-28')} type="number" min={1} max={60} value={months}
                 onChange={(e) => setMonths(Number(e.target.value))} />
        </label>
        <button type="button" className={primary} disabled={save.isPending} onClick={() => save.mutate(undefined)}>Save</button>
      </div>
      <p className="mt-2 text-xs text-neutral-600">
        IDs follow GPS-HSP-750 §4, e.g. PREFIX-HSP-750, PREFIX-OPS-SOP01, PREFIX-HSF-750-01. The period applies to documents
        registered from now on; each document keeps its own.
      </p>
      {save.error && <p role="alert" className="mt-2 text-red-700">{apiError(save.error)}</p>}
    </details>
  );
}

/** The master document register (and the external document register with ?external=1). */
export default function RegisterPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const external = params.get('external') === '1';
  const state = (params.get('state') ?? '') as DocumentFilters['state'] | '';
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const { data = [], isLoading } = useDocuments({
    external: external ? '1' : '0', state: state || undefined, q: q.trim() || undefined,
    category: category || undefined,
  });
  const controller = can.maintainDocuments(user);

  function setState(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set('state', value);
    else next.delete('state');
    setParams(next, { replace: true });
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">
            {external ? 'External document register' : 'Master document register'}
          </h1>
          <p className="text-sm text-neutral-600">
            {external
              ? 'Laws, customer station rules, permit requirements, manufacturer manuals and other safety-critical references. The process owner checks the source and current edition.'
              : 'Every controlled document: ID, type, owner, revision, effective and review dates, distribution and status (GPS-HSP-750 §6).'}
          </p>
        </div>
        {controller && (
          <Link to={external ? '/documents/new?category=external' : '/documents/new'} className={primary}>
            {external ? 'Register external document' : 'Register document'}
          </Link>
        )}
      </div>
      <DocumentTabs />
      {controller && !external && <AttentionStrip />}
      {hasCapability(user, 'ohs.manage') && !external && <NumberingSettings />}

      <div className="flex flex-wrap items-center gap-2">
        <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search ID, title or old ID" value={q}
               onChange={(e) => setQ(e.target.value)} aria-label="Search the register" />
        {!external && (
          <select className={cn(input, 'w-auto')} value={category} onChange={(e) => setCategory(e.target.value)}
                  aria-label="Document type">
            <option value="">All types</option>
            {(Object.keys(CATEGORY_LABELS) as DocumentCategory[]).filter((c) => c !== 'external').map((c) => (
              <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>
            ))}
          </select>
        )}
        <div className="flex flex-wrap gap-1.5">
          {STATES.map((s) => (
            <button key={s.label} type="button" aria-pressed={state === s.value} onClick={() => setState(s.value ?? '')}
                    className={cn('rounded-sm px-2.5 py-1 text-xs',
                      state === s.value ? 'bg-accent-100 text-accent-800' : 'border border-divider text-neutral-700')}>
              {s.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : data.length === 0 ? (
        <p className="text-sm text-neutral-600">Nothing registered{state ? ' in this view' : ' yet'}.</p>
      ) : (
        <div className="overflow-x-auto rounded border border-divider bg-paper">
          <table className="w-full min-w-[860px] text-sm">
            <thead className="border-b border-divider text-left text-xs text-neutral-600">
              <tr>
                <th className="px-3 py-2.5 font-normal">ID</th>
                <th className="px-3 py-2.5 font-normal">Title</th>
                <th className="px-3 py-2.5 font-normal">{external ? 'Issuer' : 'Type'}</th>
                <th className="px-3 py-2.5 font-normal">Owner</th>
                <th className="px-3 py-2.5 font-normal">{external ? 'Edition' : 'In effect'}</th>
                <th className="px-3 py-2.5 font-normal">Review due</th>
                <th className="px-3 py-2.5 font-normal">Next</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {data.map((d) => (
                <tr key={d.id} className={d.is_withdrawn ? 'text-neutral-500' : undefined}>
                  <td className="whitespace-nowrap px-3 py-2.5 font-mono text-xs">
                    <Link className="link" to={`/documents/${d.id}`}>{d.doc_number}</Link>
                    {d.legacy_id && <span className="block text-[11px] text-neutral-500">was {d.legacy_id}</span>}
                  </td>
                  <td className="px-3 py-2.5">
                    {d.title}
                    {d.site_name && <span className="block text-xs text-neutral-600">{d.site_name}{d.customer_project && ` · ${d.customer_project}`}</span>}
                  </td>
                  <td className="px-3 py-2.5 text-xs">{external ? d.issuer : CATEGORY_LABELS[d.category]}</td>
                  <td className="px-3 py-2.5 text-xs">{d.owner?.full_name ?? d.owner_role}</td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-xs">
                    {d.is_withdrawn ? <StateTag state="withdrawn" /> : d.current ? (
                      <span className="flex flex-col items-start gap-1">
                        <span>{revisionLabel(d.current, d.category)} · {formatDate(d.current.effective_date)}</span>
                        {d.current.state !== 'current' && <StateTag state={d.current.state} />}
                      </span>
                    ) : <span className="text-neutral-500">Not issued</span>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-xs">
                    {d.current?.review_due ? formatDate(d.current.review_due) : '—'}
                    {d.review_status && (
                      <span className={cn('ml-1.5 font-semibold', d.review_status === 'overdue' ? 'text-red-700' : 'text-accent-800')}>
                        {d.review_status === 'overdue' ? 'overdue' : 'due soon'}
                      </span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-xs">
                    {d.pending ? (
                      <span className="flex flex-col items-start gap-1">
                        <span>{revisionLabel(d.pending, d.category)}{d.pending.effective_date && ` · ${formatDate(d.pending.effective_date)}`}</span>
                        <StateTag state={d.pending.state} />
                      </span>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

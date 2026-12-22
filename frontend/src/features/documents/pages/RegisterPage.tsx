import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import RegisterTable, { type Column } from '@/features/context/components/RegisterTable';
import { RegisterTabs, RegisterToolbar } from '@/features/context/components/RegisterPage';
import { Cards } from '@/features/context/pages/ContextPage';
import { documentsApi } from '../api/documentsApi';
import DocumentTabs from '../components/DocumentTabs';
import StateTag from '../components/StateTag';
import { apiError, input, primary, revisionLabel, secondary } from '../format';
import { useDocumentAttention, useDocumentMutation, useDocuments, useDocumentSettings } from '../hooks/useDocuments';
import type { DocumentCategory, DocumentListItem } from '../types';

/** The kinds of OHS documents GPS-HSP-750 controls, one tab each. */
const TYPE_TABS: { key: string; label: string; categories: DocumentCategory[] }[] = [
  { key: 'system', label: 'System procedures', categories: ['system_procedure', 'manual'] },
  { key: 'sops', label: 'SOPs and instructions', categories: ['operational_sop', 'functional_sop', 'work_instruction'] },
  { key: 'policies', label: 'Policies', categories: ['policy'] },
  { key: 'forms', label: 'Forms and templates', categories: ['form'] },
  { key: 'other', label: 'Other', categories: ['temporary_instruction', 'other'] },
  { key: 'external', label: 'External', categories: ['external'] },
];

const STATES: [string, string][] = [
  ['current', 'In effect'], ['in_preparation', 'In preparation'], ['review_due', 'Review due'],
  ['not_in_effect', 'Not in effect'], ['withdrawn', 'Withdrawn'],
];

function inState(d: DocumentListItem, state: string): boolean {
  switch (state) {
    case 'current': return !d.is_withdrawn && d.current?.state === 'current';
    case 'in_preparation': return Boolean(d.pending);
    case 'review_due': return Boolean(d.review_status);
    case 'withdrawn': return d.is_withdrawn;
    case 'not_in_effect': return !d.is_withdrawn && d.current?.state !== 'current';
    default: return true;
  }
}

/** SOPs belong to a department, named by the code in their ID (HSP-750 §4: PREFIX-OPS-SOP01, PREFIX-HSE-SOP01). */
const DEPARTMENTS: [string, string][] = [['OPS', 'Operations'], ['HSE', 'OHS'], ['FIN', 'Finance & Stores']];

function departmentOf(docNumber: string): string {
  const code = docNumber.split('-')[1] ?? '';
  return DEPARTMENTS.find(([c]) => c === code)?.[1] ?? 'Other';
}

type Row = DocumentListItem & { ref: string };

const dash = <span className="text-neutral-400">—</span>;

function inEffect(d: Row) {
  if (d.is_withdrawn) return <StateTag state="withdrawn" />;
  if (!d.current) return <span className="text-neutral-500">Not issued</span>;
  return (
    <span className="flex flex-col items-start gap-1">
      <span>{revisionLabel(d.current, d.category)} · {formatDate(d.current.effective_date)}</span>
      {d.current.state !== 'current' && <StateTag state={d.current.state} />}
    </span>
  );
}

function columns(external: boolean, sops: boolean): Column<Row>[] {
  const department: Column<Row>[] = sops
    ? [{ key: 'department', label: 'Department', width: 110, sort: (d) => departmentOf(d.doc_number), render: (d) => departmentOf(d.doc_number) }]
    : [];
  return [
    { key: 'ref', label: 'ID', width: 130, sort: (d) => d.doc_number,
      render: (d) => (
        <span className="font-mono text-xs">
          <Link to={`/documents/${d.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">{d.doc_number}</Link>
          {d.legacy_id && <span className="block text-[11px] text-neutral-500">was {d.legacy_id}</span>}
        </span>
      ) },
    { key: 'title', label: 'Title', width: sops ? 260 : 320, sort: (d) => d.title,
      render: (d) => <>{d.title}{d.site_name && <span className="block text-xs text-neutral-600">{d.site_name}{d.customer_project && ` · ${d.customer_project}`}</span>}</> },
    ...department,
    external
      ? { key: 'issuer', label: 'Issuer', width: 170, sort: (d) => d.issuer || null, render: (d) => d.issuer || dash }
      : { key: 'owner', label: 'Owner', width: 150, sort: (d) => d.owner?.full_name ?? d.owner_role, render: (d) => d.owner?.full_name ?? d.owner_role },
    { key: 'effect', label: external ? 'Edition' : 'In effect', width: 150, sort: (d) => d.current?.effective_date ?? null, render: inEffect },
    { key: 'review', label: 'Review due', width: 130, sort: (d) => d.current?.review_due ?? null,
      render: (d) => (
        <>
          {d.current?.review_due ? formatDate(d.current.review_due) : dash}
          {d.review_status && (
            <span className={cn('ml-1.5 font-semibold', d.review_status === 'overdue' ? 'text-red-700' : 'text-accent-800')}>
              {d.review_status === 'overdue' ? 'overdue' : 'due soon'}
            </span>
          )}
        </>
      ) },
    { key: 'next', label: 'Next revision', width: 150, sort: (d) => d.pending?.revision_number ?? null,
      render: (d) => (d.pending ? (
        <span className="flex flex-col items-start gap-1">
          <span>{revisionLabel(d.pending, d.category)}{d.pending.effective_date && ` · ${formatDate(d.pending.effective_date)}`}</span>
          <StateTag state={d.pending.state} />
        </span>
      ) : dash) },
  ];
}

/** One line of what needs doing, each part a link (controllers). */
function StatusLine() {
  const { data } = useDocumentAttention(true);
  if (!data) return null;
  const items = [
    { n: data.reviews_due, label: `review${data.reviews_due === 1 ? '' : 's'} due${data.reviews_overdue ? ` (${data.reviews_overdue} overdue)` : ''}`, to: '/documents/register?state=review_due' },
    { n: data.awaiting_release + data.drafts, label: 'in preparation', to: '/documents/register?state=in_preparation' },
    { n: data.copies_to_replace, label: `controlled cop${data.copies_to_replace === 1 ? 'y' : 'ies'} to replace`, to: '/documents/register?state=current' },
    { n: data.change_requests, label: `change request${data.change_requests === 1 ? '' : 's'} to decide`, to: '/documents/change-requests' },
    { n: data.expired_temporary, label: 'temporary instructions past validity', to: '/documents/register?tab=other&state=not_in_effect' },
    { n: data.records_due_disposal, label: 'records past retention', to: '/documents/records?due_disposal=1' },
  ].filter((i) => i.n > 0);
  if (items.length === 0) return <p className="text-sm text-neutral-600">Nothing needs attention.</p>;
  return (
    <p className="text-sm text-neutral-700">
      {items.map((i, index) => (
        <span key={i.label}>{index > 0 && <span className="text-neutral-400"> · </span>}
          <Link to={i.to} className="hover:underline"><b className="text-ink">{i.n}</b> {i.label}</Link>
        </span>
      ))}
    </p>
  );
}

/** Numbering, review period and the cover logo (HSE Manager). */
function Settings() {
  const { data } = useDocumentSettings(true);
  const [prefix, setPrefix] = useState('');
  const [months, setMonths] = useState(24);
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    setPrefix(data.id_prefix);
    setMonths(data.review_period_months);
  }, [data]);
  useEffect(() => {
    if (!data?.has_logo) return undefined;
    let url: string | null = null;
    documentsApi.logo().then((blob) => { url = URL.createObjectURL(blob); setLogoUrl(url); }).catch(() => setLogoUrl(null));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [data?.has_logo, data?.updated_at]);
  const save = useDocumentMutation(() => documentsApi.updateSettings({ id_prefix: prefix, review_period_months: months }));
  const logo = useDocumentMutation((file: File) => documentsApi.setLogo(file));
  return (
    <details className="rounded border border-divider bg-paper px-4 py-3 text-sm">
      <summary className="cursor-pointer text-accent-700">
        Settings{data?.id_prefix ? ` · prefix ${data.id_prefix}, review every ${data.review_period_months} months` : ' · prefix not set'}
      </summary>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label>
          <span className="mb-1 block text-neutral-700">ID prefix</span>
          <input className={cn(input, 'w-28 uppercase')} maxLength={10} value={prefix} onChange={(e) => setPrefix(e.target.value)} />
        </label>
        <label>
          <span className="mb-1 block text-neutral-700">Default review period (months)</span>
          <input className={cn(input, 'w-28')} type="number" min={1} max={60} value={months} onChange={(e) => setMonths(Number(e.target.value))} />
        </label>
        <button type="button" className={primary} disabled={save.isPending} onClick={() => save.mutate(undefined)}>Save</button>
      </div>
      <p className="mt-2 text-xs text-neutral-600">
        IDs follow GPS-HSP-750 §4, e.g. PREFIX-HSP-750, PREFIX-OPS-SOP01, PREFIX-HSF-750-01. The period applies to documents
        registered from now on; each document keeps its own.
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-divider pt-3">
        <span className="text-neutral-700">Logo on document covers</span>
        {logoUrl ? <img src={logoUrl} alt="Current cover logo" className="h-10 w-auto" /> : <span className="text-neutral-500">none yet (taken from the first Word import)</span>}
        <label className={cn(secondary, 'cursor-pointer')}>
          Replace…
          <input type="file" accept="image/png,image/jpeg" className="sr-only"
                 onChange={(e) => { const f = e.target.files?.[0]; if (f) logo.mutate(f); e.target.value = ''; }} />
        </label>
      </div>
      {(save.error || logo.error) ? <p role="alert" className="mt-2 text-red-700">{apiError(save.error ?? logo.error)}</p> : null}
    </details>
  );
}

/** The master document register: one tab per kind of document, external documents included. */
export default function RegisterPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = params.get('external') === '1' ? 'external' : TYPE_TABS.some((t) => t.key === params.get('tab')) ? params.get('tab')! : 'system';
  const state = params.get('state') ?? '';
  const sops = tab === 'sops';
  const dept = sops ? params.get('dept') ?? '' : '';
  const q = (params.get('q') ?? '').trim().toLowerCase();
  const { data = [], isLoading } = useDocuments({});
  const controller = can.maintainDocuments(user);
  const manager = hasCapability(user, 'ohs.manage');
  const external = tab === 'external';

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    setParams(next, { replace: true });
  };
  const go = (key: string) => {
    const next = new URLSearchParams(params);
    next.delete('external');
    next.delete('dept');
    next.delete('sort');
    next.delete('dir');
    if (key === 'system') next.delete('tab'); else next.set('tab', key);
    setParams(next, { replace: true });
  };

  // Counts follow the status and search filters, so a filter from a link shows which tab holds the matches.
  const matching = useMemo(() => data
    .filter((d) => (state ? inState(d, state) : !d.is_withdrawn))
    .filter((d) => !q || [d.doc_number, d.title, d.legacy_id, d.owner_role, d.issuer].some((v) => v?.toLowerCase().includes(q))),
  [data, state, q]);
  const counts = useMemo(() => Object.fromEntries(TYPE_TABS.map((t) => [
    t.key, matching.filter((d) => t.categories.includes(d.category)).length,
  ])), [matching]);
  const categories = TYPE_TABS.find((t) => t.key === tab)!.categories;
  const rows: Row[] = useMemo(() => data
    .filter((d) => categories.includes(d.category) && inState(d, state))
    .filter((d) => !dept || departmentOf(d.doc_number) === dept)
    .filter((d) => !q || [d.doc_number, d.title, d.legacy_id, d.owner_role, d.issuer].some((v) => v?.toLowerCase().includes(q)))
    .map((d) => ({ ...d, ref: d.doc_number }))
    .sort((a, b) => a.doc_number.localeCompare(b.doc_number, undefined, { numeric: true })),
  [data, categories, state, q, dept]);
  const tabs = TYPE_TABS.filter((t) => t.key !== 'other' || counts.other > 0 || tab === 'other')
    .map((t) => ({ key: t.key, label: t.label, count: counts[t.key] }));

  return (
    <div className="mx-auto max-w-6xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-heading text-[26px] font-medium text-ink">Documents</h1>
          <div className="flex flex-wrap gap-2">
            {manager && !external && <Link to="/documents/import" className={secondary}>Import document</Link>}
            {controller && (
              <Link to={external ? '/documents/new?category=external' : '/documents/new'} className={primary}>
                {external ? 'Register external document' : 'Register document'}
              </Link>
            )}
          </div>
        </div>
        <DocumentTabs />
      </div>
      <RegisterTabs name="Document types" tab={tab} onTab={go} tabs={tabs} />
      {controller && <StatusLine />}

      <RegisterToolbar key={tab} params={params} set={set} fullText={false}
                       placeholder={external ? 'Search ID, title or issuer' : 'Search ID, title or old ID'}>
        <select className={cn(input, 'w-auto')} value={state} onChange={(e) => set('state', e.target.value)} aria-label="Status">
          <option value="">Any status</option>
          {STATES.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select>
        {sops && (
          <select className={cn(input, 'w-auto')} value={dept} onChange={(e) => set('dept', e.target.value)} aria-label="Department">
            <option value="">All departments</option>
            {DEPARTMENTS.map(([, name]) => <option key={name} value={name}>{name}</option>)}
          </select>
        )}
      </RegisterToolbar>

      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <>
          <div className="hidden sm:block">
            <RegisterTable columns={columns(external, sops)} rows={rows} rowLink={(d) => `/documents/${d.id}`} fullText
                           empty={state || q || dept ? 'Nothing here matches.' : 'Nothing registered yet.'} />
          </div>
          <Cards sections={sops
            ? [...DEPARTMENTS.map(([, name]) => name), 'Other']
              .map((name) => ({ label: name, rows: rows.filter((d) => departmentOf(d.doc_number) === name) }))
              .filter((s) => s.rows.length > 0)
            : [{ label: TYPE_TABS.find((t) => t.key === tab)!.label, rows }]} to={(d) => `/documents/${d.id}`}
                 title={(d) => d.title}
                 meta={(d) => (d.is_withdrawn ? <StateTag state="withdrawn" /> : d.current
                   ? <span className="text-xs text-neutral-600">{revisionLabel(d.current, d.category)}</span>
                   : <span className="text-xs text-neutral-500">Not issued</span>)} />
          {rows.length === 0 && <p className="text-sm text-neutral-600 sm:hidden">{state || q ? 'Nothing here matches.' : 'Nothing registered yet.'}</p>}
        </>
      )}

      {manager && <Settings />}
    </div>
  );
}

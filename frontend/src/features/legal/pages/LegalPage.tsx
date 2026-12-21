import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { SparklesIcon } from '@heroicons/react/24/outline';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import RegisterTable, { type Column, type Section } from '@/features/context/components/RegisterTable';
import { RegisterTabs, RegisterToolbar } from '@/features/context/components/RegisterPage';
import { byRef, refColumn } from '@/features/context/components/columns';
import { Cards } from '@/features/context/pages/ContextPage';
import { apiError, input, label, matches, primary, secondary, today } from '@/features/context/format';
import AiUpdates from '../components/AiUpdates';
import AskPanel from '../components/AskPanel';
import { ApplicabilityBadge, StatusBadge } from '../components/parts';
import {
  useAddLegalReview, useDecisions, useLegalReviews, useLegalSummary, useRenewals, useRequirements, useSources,
} from '../hooks';
import {
  ALERT_CELL, APPLICABILITY_LABELS, PRIORITY_LABELS, STATUS_CELL, STATUS_LABELS, type Decision, type Renewal,
  type Requirement, type Source, type Status,
} from '../types';

const dash = <span className="text-neutral-400">—</span>;
const text = (v: string) => v || dash;
const date = (v: string | null) => (v ? formatDate(v) : dash);
const url = (v: string) => (/^https?:\/\//.test(v)
  ? <a href={v} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()} className="link break-all">{v.replace(/^https?:\/\/(www\.)?/, '')}</a>
  : text(v));
const unverified = (clause: string) => !clause || /verify|pending|to identify|confirm/i.test(clause);

function idColumn<T extends { id: string; ref: string }>(path: string, heading: string): Column<T> {
  return { key: 'ref', label: heading, width: 104, sort: (r) => r.ref,
    render: (r) => <Link to={`${path}/${r.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">{r.ref}</Link> };
}

const statusCol: Column<Requirement> = {
  key: 'status', label: 'Compliance status', width: 130, sort: (r) => r.status_display,
  cellClass: (r) => STATUS_CELL[r.status], render: (r) => r.status_display,
};
const applicabilityCol = (heading: string): Column<Requirement> => ({
  key: 'applicability', label: heading, width: 140, sort: (r) => r.applicability_display,
  render: (r) => <ApplicabilityBadge value={r.applicability} label={r.applicability_display} />,
});
const reviewCols: Column<Requirement>[] = [
  { key: 'last', label: 'Last assessed', width: 104, sort: (r) => r.last_assessed, render: (r) => date(r.last_assessed) },
];

/** 03 Compliance register: the workbook's columns, in its order. */
const LEGAL_COLUMNS: Column<Requirement>[] = [
  { ...refColumn<Requirement>('/legal'), label: 'Obligation ID', width: 108 },
  { key: 'source', label: 'Instrument ID', width: 92, sort: (r) => r.source?.code ?? null,
    render: (r) => <span title={r.source ? `${r.source.title} (${r.source.citation})` : undefined}>{r.source?.code ?? '—'}</span> },
  { key: 'theme', label: 'Theme', width: 150, sort: (r) => r.theme || null, render: (r) => <b className="font-medium">{text(r.theme)}</b> },
  { key: 'clause', label: 'Exact section / clause', width: 170, sort: (r) => r.clause || null,
    render: (r) => <span className={cn(unverified(r.clause) && 'italic text-amber-800')}>{r.clause || 'Not verified'}</span> },
  { key: 'requirement', label: 'GPS-facing obligation / assessment question', width: 320, long: true, render: (r) => r.requirement },
  { key: 'trigger', label: 'Trigger / scope condition', width: 200, long: true, render: (r) => text(r.trigger) },
  { key: 'sites', label: 'Site / operation', width: 160, sort: (r) => r.sites || null, render: (r) => text(r.sites) },
  { key: 'accountable', label: 'Accountable owner', width: 150, sort: (r) => r.accountable || null, render: (r) => text(r.accountable) },
  { key: 'supporting', label: 'Supporting function(s)', width: 150, render: (r) => text(r.supporting) },
  { key: 'proposed', label: 'Initial applicability proposal', width: 128, sort: (r) => r.proposed_applicability_display || null,
    render: (r) => text(r.proposed_applicability_display) },
  applicabilityCol('Validated applicability'),
  { key: 'reason', label: 'Applicability justification', width: 240, long: true, render: (r) => text(r.applicability_reason) },
  { key: 'evidence', label: 'Required evidence', width: 220, long: true, render: (r) => text(r.required_evidence) },
  { key: 'cadence', label: 'Evaluation cadence', width: 130, sort: (r) => r.cadence || null, render: (r) => text(r.cadence) },
  { key: 'regulator', label: 'Regulator / authority', width: 160, sort: (r) => r.regulator || null, render: (r) => text(r.regulator) },
  { key: 'evref', label: 'Evidence reference', width: 160, long: true, render: (r) => text(r.evidence_reference) },
  statusCol,
  ...reviewCols,
  { key: 'next', label: 'Next review / due', width: 108, sort: (r) => r.review_due,
    render: (r) => (r.review_due ? <span className={cn(r.review_due < today() && 'font-semibold text-red-700')}>{formatDate(r.review_due)}</span> : dash) },
  { key: 'actions', label: 'Gap / corrective action ID', width: 130, render: (r) => text(r.action_refs) },
  { key: 'priority', label: 'Risk / priority', width: 110, sort: (r) => ['critical', 'high', 'medium', 'low', 'to_prioritise'].indexOf(r.priority),
    render: (r) => <span className={cn(['critical', 'high'].includes(r.priority) && 'font-semibold text-red-800')}>{r.priority_display}</span> },
  { key: 'verifiedby', label: 'Evidence verified by', width: 140, render: (r) => text(r.evidence_verified_by) },
  { key: 'url', label: 'Source URL', width: 200, long: true, render: (r) => url(r.source_url) },
  { key: 'caution', label: 'Legal validation / caution', width: 260, long: true, render: (r) => text(r.caution) },
];

/** 05 Other requirements. */
const OTHER_COLUMNS: Column<Requirement>[] = [
  { ...refColumn<Requirement>('/legal'), label: 'Other Req ID', width: 96 },
  { key: 'party', label: 'Source / party', width: 160, sort: (r) => r.party, render: (r) => <b className="font-medium">{r.party}</b> },
  { key: 'stype', label: 'Source type', width: 140, sort: (r) => r.source_type || null, render: (r) => text(r.source_type) },
  { key: 'requirement', label: 'Requirement / expected practice', width: 320, long: true, render: (r) => r.requirement },
  { key: 'trigger', label: 'Applies when', width: 200, long: true, render: (r) => text(r.trigger) },
  { key: 'supporting', label: 'Applicable functions', width: 160, render: (r) => text(r.supporting) },
  { key: 'accountable', label: 'Accountable owner', width: 140, sort: (r) => r.accountable || null, render: (r) => text(r.accountable) },
  { key: 'evidence', label: 'Required evidence', width: 200, long: true, render: (r) => text(r.required_evidence) },
  { key: 'version', label: 'Document / clause version', width: 180, long: true, render: (r) => text(r.document_version) },
  applicabilityCol('Applicability status'),
  statusCol,
  ...reviewCols,
  { key: 'next', label: 'Next review', width: 104, sort: (r) => r.review_due, render: (r) => date(r.review_due) },
  { key: 'actions', label: 'Action ID', width: 110, render: (r) => text(r.action_refs) },
  { key: 'url', label: 'Source link / record location', width: 200, long: true, render: (r) => url(r.source_url) },
];

const SOURCE_COLUMNS: Column<Source>[] = [
  { key: 'code', label: 'Source ID', width: 84, sort: (s) => s.code,
    render: (s) => <Link to={`/legal/sources/${s.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">{s.code}</Link> },
  { key: 'title', label: 'Legislation / instrument', width: 260, sort: (s) => s.title,
    render: (s) => <span className={cn('font-medium', s.superseded && 'text-neutral-500 line-through decoration-neutral-400')}>{s.title}</span> },
  { key: 'citation', label: 'Citation', width: 100, sort: (s) => s.citation || null, render: (s) => text(s.citation) },
  { key: 'topic', label: 'Topic', width: 180, sort: (s) => s.topic || null, render: (s) => text(s.topic) },
  { key: 'status', label: 'Source status', width: 200, long: true, sort: (s) => s.status || null, render: (s) => text(s.status) },
  { key: 'note', label: 'Research / applicability note', width: 300, long: true, render: (s) => text(s.note) },
  { key: 'legacy', label: 'Legacy location', width: 160, long: true, render: (s) => text(s.legacy_location) },
  { key: 'url', label: 'Public source URL', width: 220, long: true, render: (s) => url(s.url) },
  { key: 'verification', label: 'Verification', width: 110, sort: (s) => s.verification || null,
    cellClass: (s) => (/^verify/i.test(s.verification) ? 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC]' : /reviewed/i.test(s.verification) ? 'bg-[#DDF1E3] group-hover:bg-[#DDF1E3]' : undefined),
    render: (s) => text(s.verification) },
];

const RENEWAL_COLUMNS: Column<Renewal>[] = [
  idColumn<Renewal>('/legal/renewals', 'Renewal ID'),
  { key: 'req', label: 'Obligation / other ID', width: 116, sort: (r) => r.requirement?.ref ?? null, render: (r) => r.requirement?.ref ?? dash },
  { key: 'type', label: 'Document / approval type', width: 200, sort: (r) => r.document_type, render: (r) => <b className="font-medium">{r.document_type}</b> },
  { key: 'holder', label: 'GPS legal holder / responsible party', width: 180, render: (r) => text(r.holder) },
  { key: 'asset', label: 'Asset / premises / vehicle', width: 170, sort: (r) => r.asset || null, render: (r) => text(r.asset) },
  { key: 'required', label: 'Required?', width: 130, render: (r) => text(r.required) },
  { key: 'number', label: 'Certificate / licence no.', width: 130, render: (r) => text(r.number) },
  { key: 'issue', label: 'Issue date', width: 100, sort: (r) => r.issue_date, render: (r) => date(r.issue_date) },
  { key: 'expiry', label: 'Expiry date', width: 100, sort: (r) => r.expiry_date, render: (r) => date(r.expiry_date) },
  { key: 'internal', label: 'Internal review by', width: 110, sort: (r) => r.internal_review_by, render: (r) => date(r.internal_review_by) },
  { key: 'accountable', label: 'Accountable owner', width: 150, sort: (r) => r.accountable || null, render: (r) => text(r.accountable) },
  { key: 'evidence', label: 'Latest evidence location', width: 200, long: true, render: (r) => text(r.evidence_location) },
  { key: 'days', label: 'Days to expiry', width: 90, sort: (r) => r.days_to_expiry, render: (r) => (r.days_to_expiry ?? dash) },
  { key: 'alert', label: 'Status / alert', width: 130, sort: (r) => r.alert_display, cellClass: (r) => ALERT_CELL[r.alert],
    render: (r) => <span className="text-xs font-medium tracking-wide">{r.alert_display}</span> },
  { key: 'action', label: 'Action ID', width: 100, render: (r) => text(r.action_refs) },
  { key: 'notes', label: 'Notes / applicability', width: 220, long: true, render: (r) => text(r.notes) },
];

const DECISION_COLUMNS: Column<Decision>[] = [
  idColumn<Decision>('/legal/decisions', 'Decision ID'),
  { key: 'refs', label: 'Obligation IDs', width: 150, render: (d) => text(d.requirement_refs) },
  { key: 'question', label: 'Question / trigger', width: 300, long: true, render: (d) => d.question },
  { key: 'evidence', label: 'Evidence or legal opinion required', width: 220, long: true, render: (d) => text(d.evidence_required) },
  { key: 'proposed', label: 'Proposed classification', width: 180, long: true, render: (d) => text(d.proposed) },
  { key: 'outcome', label: 'Validated outcome', width: 200, long: true, sort: (d) => d.outcome || null,
    cellClass: (d) => (d.outcome ? undefined : 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC]'),
    render: (d) => d.outcome || <span className="text-amber-900">Not decided</span> },
  { key: 'reviewer', label: 'Responsible reviewer', width: 160, sort: (d) => d.reviewer || null, render: (d) => text(d.reviewer) },
  { key: 'date', label: 'Decision date', width: 100, sort: (d) => d.decided_on, render: (d) => date(d.decided_on) },
  { key: 'reference', label: 'Reference / evidence', width: 180, long: true, render: (d) => text(d.reference) },
  { key: 'follow', label: 'Change impact / follow-up', width: 200, long: true, render: (d) => text(d.follow_up) },
];

/** Unsorted, obligations sit under their instrument (other requirements under their party), in workbook order. */
function grouped(rows: Requirement[]): Section<Requirement>[] {
  const order: string[] = [];
  const key = (r: Requirement) => (r.kind === 'legal' ? r.source?.code ?? '—' : r.party);
  for (const r of rows) if (!order.includes(key(r))) order.push(key(r));
  return order.map((k) => {
    const mine = rows.filter((r) => key(r) === k).sort((a, b) => a.position - b.position || byRef(a, b));
    const s = mine[0].source;
    return { label: mine[0].kind === 'legal' && s ? `${s.code} · ${s.title.toUpperCase()}${s.citation ? ` (${s.citation})` : ''}` : k.toUpperCase(), rows: mine };
  });
}

function Reviews({ manager }: { manager: boolean }) {
  const { data = [] } = useLegalReviews();
  const add = useAddLegalReview();
  type Form = { kind: 'quarterly' | 'evaluation'; held_on: string; participants: string; changes_found: string; outcome: string; next_due: string };
  const [form, setForm] = useState<Form | null>(null);
  return (
    <section className="card p-4 sm:p-5 max-w-3xl space-y-3">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Quarterly change and action checks · six-monthly compliance evaluations (HSP-613)</p>
        {manager && !form && (
          <button type="button" className="link text-sm"
                  onClick={() => setForm({ kind: 'quarterly', held_on: today(), participants: '', changes_found: '', outcome: '', next_due: '' })}>Record a review</button>
        )}
      </div>
      {form && (
        <form className="grid gap-3 border-b border-divider pb-4 sm:grid-cols-2" onSubmit={(e) => {
          e.preventDefault();
          add.mutate({ ...form, next_due: form.next_due || null }, { onSuccess: () => setForm(null) });
        }}>
          <div className="sm:col-span-2"><label className={label} htmlFor="lr-kind">Kind</label>
            <select id="lr-kind" className={input} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as Form['kind'] })}>
              <option value="quarterly">Quarterly change and action check</option>
              <option value="evaluation">Six-monthly compliance evaluation (all applicable obligations and locations)</option>
            </select></div>
          <div><label className={label} htmlFor="lr-held">Held on</label>
            <input id="lr-held" type="date" className={input} value={form.held_on} max={today()} onChange={(e) => setForm({ ...form, held_on: e.target.value })} /></div>
          <div><label className={label} htmlFor="lr-next">Next due</label>
            <input id="lr-next" type="date" className={input} value={form.next_due} onChange={(e) => setForm({ ...form, next_due: e.target.value })} />
            <p className="mt-1 text-xs text-neutral-600">Blank: three months (check) or six months (evaluation) later.</p></div>
          {([['participants', 'Participants (HSE and process owners)'], ['changes_found', 'New or changed requirements (record “none found” too)'], ['outcome', 'Outcome and actions']] as const).map(([k, t]) => (
            <div key={k} className="sm:col-span-2"><label className={label} htmlFor={`lr-${k}`}>{t}</label>
              <textarea id={`lr-${k}`} rows={2} className={input} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></div>
          ))}
          {add.error && <p role="alert" className="text-sm text-red-700 sm:col-span-2">{apiError(add.error)}</p>}
          <div className="flex gap-2 sm:col-span-2"><button className={primary} disabled={add.isPending}>Save</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      {data.length === 0 ? <p className="text-sm text-neutral-600">No review recorded yet.</p> : (
        <ul className="divide-y divide-divider text-sm">
          {data.map((r) => (
            <li key={r.id} className="space-y-1 py-3">
              <p><b>{r.kind_display}</b> · {formatDate(r.held_on)} · recorded by {r.recorded_by} · next due {formatDate(r.next_due)}</p>
              <p className="text-neutral-700"><span className="text-neutral-500">Participants:</span> {r.participants}</p>
              {r.changes_found && <p className="text-neutral-700"><span className="text-neutral-500">Changes:</span> {r.changes_found}</p>}
              {r.outcome && <p className="text-neutral-700"><span className="text-neutral-500">Outcome:</span> {r.outcome}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const TABS = [
  ['legal', 'Legal obligations'], ['other', 'Other requirements'], ['renewals', 'Renewals & permits'],
  ['decisions', 'Applicability decisions'], ['sources', 'Legal sources'], ['reviews', 'Reviews'], ['ai', 'AI updates'],
] as const;
type Tab = (typeof TABS)[number][0];
const ADD: Partial<Record<Tab, [string, string]>> = {
  legal: ['/legal/new?kind=legal', 'Add obligation'], other: ['/legal/new?kind=other', 'Add requirement'],
  sources: ['/legal/sources/new', 'Add source'], renewals: ['/legal/renewals/new', 'Add renewal'], decisions: ['/legal/decisions/new', 'Add decision'],
};
const REQUIREMENT_FILTERS = ['applicability', 'status', 'priority', 'source', 'accountable', 'gap', 'due', 'incomplete', 'refs'];
/** Filters that only arrive from links (Overview, a source's page, an AI answer): shown as removable chips. */
const LINKED: Record<string, (v: string) => string> = {
  gap: () => 'Not met', due: () => 'Evaluation due', incomplete: () => 'Missing details', refs: () => 'AI answer only',
  source: (v) => `Instrument: ${v}`, accountable: (v) => `Function: ${v}`,
  priority: (v) => `Priority: ${PRIORITY_LABELS[v as keyof typeof PRIORITY_LABELS] ?? v}`,
};
const ALERTS = [['expired', 'Expired'], ['due', 'Due within 60 days'], ['date_missing', 'Date missing'], ['current', 'Current']] as const;

/** One line: where compliance stands on this sheet. Each figure filters the register; nothing blank counts as compliant. */
function Standing({ rows, onPick }: { rows: Requirement[]; onPick: (key: string, value: string) => void }) {
  const count = (s: Status) => rows.filter((r) => r.status === s).length;
  const toValidate = rows.filter((r) => r.applicability === 'to_validate').length;
  const items: [string, number, string, string][] = (['compliant', 'partially_compliant', 'non_compliant', 'not_assessed', 'not_applicable'] as Status[])
    .filter((s) => s === 'compliant' || count(s))
    .map((s) => [STATUS_LABELS[s].toLowerCase(), count(s), 'status', s]);
  if (toValidate) items.push(['with applicability to validate', toValidate, 'applicability', 'to_validate']);
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-neutral-700">
      <span>GPS-HSP-613</span>
      {items.map(([t, n, k, v]) => (
        <span key={t}>· <button type="button" className="hover:text-ink hover:underline" onClick={() => onPick(k, v)}><b className="tabular-nums text-ink">{n}</b> {t}</button></span>
      ))}
    </p>
  );
}

/** Legal and other requirements (GPS-HSP-613): one header, where compliance stands, then the workbook's sheets. */
export default function LegalPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const [params, setParams] = useSearchParams();
  const [asking, setAsking] = useState(false);
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const go = (t: string, also: Record<string, string> = {}) => setParams({ ...(t !== 'legal' && { tab: t }), ...also }, { replace: true });
  const tab = (params.get('tab') ?? 'legal') as Tab;
  const q = params.get('q') ?? '';
  const alert = params.get('alert') ?? '';
  const isReq = tab === 'legal' || tab === 'other';
  const query = { kind: tab === 'other' ? 'other' : 'legal', q, ...Object.fromEntries(REQUIREMENT_FILTERS.map((k) => [k, params.get(k) ?? undefined])) };
  const { data: summary } = useLegalSummary();
  const { data: requirements = [], isLoading } = useRequirements(query);
  const { data: sheet } = useRequirements({ kind: query.kind });
  const { data: sources = [] } = useSources(tab === 'sources' && q ? { q } : undefined);
  const { data: allRenewals = [] } = useRenewals();
  const { data: allDecisions = [] } = useDecisions();
  const renewals = allRenewals
    .filter((r) => !alert || (alert === 'due' ? ['due_30', 'due_60'].includes(r.alert) : r.alert === alert))
    .filter((r) => matches(q, [r.ref, r.requirement?.ref, r.document_type, r.holder, r.asset, r.number, r.accountable, r.notes]));
  const decisions = allDecisions
    .filter((d) => matches(q, [d.ref, d.requirement_refs, d.question, d.evidence_required, d.proposed, d.outcome, d.reviewer]));
  const full = params.get('full') === '1';
  const a = summary?.attention;
  const add = ADD[tab];
  const toolbar = { params, set };

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-heading text-[26px] font-medium text-ink">Legal and other requirements</h1>
          <div className="flex flex-wrap gap-2">
            {manager && <Link to="/context/import" className={secondary}>Import / export</Link>}
            {manager && add && <Link className={primary} to={add[0]}>{add[1]}</Link>}
          </div>
        </div>
        <RegisterTabs name="Register sheets" tab={tab} onTab={(t) => go(t)}
          tabs={TABS.filter(([k]) => k !== 'ai' || (manager && summary?.ai_enabled)).map(([key, text]) => ({
            key, label: text,
            count: { legal: a?.legal, other: a?.other, renewals: allRenewals.length, decisions: allDecisions.length }[key as string],
            due: key === 'renewals' ? !!a && a.renewals_expired + a.renewals_due > 0 && 'renewals expired or due'
              : key === 'reviews' && !!a && (a.quarterly_due || a.evaluation_due) && 'review due',
          }))} />
        {isReq && sheet && <Standing rows={sheet} onPick={(k, v) => go(tab, { [k]: v })} />}
      </div>

      {isReq && (
        <>
          <RegisterToolbar key={tab} {...toolbar} placeholder="Search ID, law, theme, site…" linked={LINKED}>
            <select className={cn(input, 'w-auto')} value={params.get('status') ?? ''} onChange={(e) => set('status', e.target.value)} aria-label="Compliance status">
              <option value="">Any compliance status</option>
              {Object.entries(STATUS_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
            <select className={cn(input, 'w-auto')} value={params.get('applicability') ?? ''} onChange={(e) => set('applicability', e.target.value)} aria-label="Applicability">
              <option value="">Any applicability</option>
              {Object.entries(APPLICABILITY_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
            {summary?.ai_enabled && (
              <button type="button" className={cn(secondary, 'gap-1.5')} aria-expanded={asking} onClick={() => setAsking(!asking)}>
                <SparklesIcon className="h-4 w-4" aria-hidden /> Ask AI</button>
            )}
          </RegisterToolbar>
          {asking && summary?.ai_enabled && (
            <AskPanel onShowRefs={(refs) => go('legal', { refs: refs.filter((r) => r.startsWith('GPS-LR') || r.startsWith('OR-')).join(',') })} />
          )}
          {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
            <>
              <div className="hidden sm:block">
                <RegisterTable columns={tab === 'legal' ? LEGAL_COLUMNS : OTHER_COLUMNS} rows={requirements} sections={grouped}
                               fullText={full} rowLink={(r) => `/legal/${r.id}`} empty="Nothing here matches." />
              </div>
              <Cards sections={grouped(requirements)} to={(r) => `/legal/${r.id}`} title={(r) => r.requirement}
                     meta={(r) => <StatusBadge status={r.status} label={r.status_display} />} />
              {requirements.length === 0 && <p className="text-sm text-neutral-600 sm:hidden">Nothing here matches.</p>}
            </>
          )}
        </>
      )}
      {tab === 'renewals' && (
        <>
          <RegisterToolbar key={tab} {...toolbar} placeholder="Search document, holder, vehicle…">
            <select className={cn(input, 'w-auto')} value={alert} onChange={(e) => set('alert', e.target.value)} aria-label="Status / alert">
              <option value="">Any status</option>
              {ALERTS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
          </RegisterToolbar>
          <div className="hidden sm:block">
            <RegisterTable columns={RENEWAL_COLUMNS} rows={renewals} fullText={full} rowLink={(r) => `/legal/renewals/${r.id}`} empty="No renewals match." />
          </div>
          <Cards sections={[{ label: 'Renewals & permits', rows: renewals }]} to={(r) => `/legal/renewals/${r.id}`}
                 title={(r) => [r.document_type, r.asset].filter(Boolean).join(' — ')}
                 meta={(r) => <span className={cn('rounded-sm px-1.5 py-0.5 text-xs', ALERT_CELL[r.alert])}>{r.alert_display}</span>} />
        </>
      )}
      {tab === 'decisions' && (
        <>
          <RegisterToolbar key={tab} {...toolbar} placeholder="Search question, obligation…" />
          <div className="hidden sm:block">
            <RegisterTable columns={DECISION_COLUMNS} rows={decisions} fullText={full} rowLink={(d) => `/legal/decisions/${d.id}`} empty="No applicability decisions match." />
          </div>
          <Cards sections={[{ label: 'Applicability decisions', rows: decisions }]} to={(d) => `/legal/decisions/${d.id}`} title={(d) => d.question}
                 meta={(d) => <span className="text-xs text-neutral-600">{d.outcome ? 'Decided' : 'Not decided'}</span>} />
        </>
      )}
      {tab === 'sources' && (
        <>
          <RegisterToolbar key={tab} {...toolbar} placeholder="Search law, citation, topic…" />
          <div className="hidden sm:block">
            <RegisterTable columns={SOURCE_COLUMNS} rows={sources} fullText={full} rowLink={(s) => `/legal/sources/${s.id}`} empty="No legal sources match." />
          </div>
          <Cards sections={[{ label: 'Legal sources', rows: sources.map((s) => ({ ...s, ref: s.code })) }]} to={(s) => `/legal/sources/${s.id}`}
                 title={(s) => [s.title, s.citation && `(${s.citation})`].filter(Boolean).join(' ')}
                 meta={(s) => <span className="text-xs text-neutral-600">{s.superseded ? 'Superseded' : s.verification}</span>} />
        </>
      )}
      {tab === 'reviews' && <Reviews manager={manager} />}
      {tab === 'ai' && manager && <AiUpdates />}
    </div>
  );
}

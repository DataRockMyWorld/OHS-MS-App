import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { contextApi } from '@/features/context/api/contextApi';
import RegisterTable, { FullText, TableHint, type Column, type Section } from '@/features/context/components/RegisterTable';
import { appColumns, byRef, refColumn } from '@/features/context/components/columns';
import { apiError, input, label, openBlob, primary, secondary, today } from '@/features/context/format';
import AiUpdates from '../components/AiUpdates';
import AskPanel from '../components/AskPanel';
import { ApplicabilityBadge, Chip, StatusBar, Tile } from '../components/parts';
import {
  useAddLegalReview, useDecisions, useLegalReviews, useLegalSummary, useRenewals, useRequirements, useSources,
} from '../hooks';
import {
  ALERT_CELL, APPLICABILITY_LABELS, PRIORITY_LABELS, STATUS_CELL, STATUS_LABELS, type Decision, type Renewal,
  type Requirement, type Source,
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

/** 03 Compliance register, columns in workbook order; the app's after. */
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
  ...appColumns<Requirement>().filter((c) => c.key !== 'review'),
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
  ...appColumns<Requirement>().filter((c) => c.key !== 'review'),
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
  { key: 'n', label: 'Obligations', width: 96, app: true, sort: (s) => s.requirements, render: (s) => s.requirements ?? 0 },
  { key: 'checked', label: 'Last checked', width: 104, app: true, sort: (s) => s.checked_on, render: (s) => date(s.checked_on) },
  { key: 'sup', label: 'Superseded by', width: 104, app: true, render: (s) => s.superseded_by?.code ?? dash },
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
  ['legal', 'Compliance register'], ['other', 'Other requirements'], ['sources', 'Legal sources'],
  ['renewals', 'Renewals & permits'], ['decisions', 'Applicability decisions'], ['reviews', 'Reviews'], ['ai', 'AI updates'],
] as const;
type Tab = (typeof TABS)[number][0];
const REQUIREMENT_FILTERS = ['applicability', 'status', 'priority', 'source', 'accountable', 'gap', 'due', 'incomplete', 'refs'];

/** The GPS legal and other requirements register (GPS-HSP-613): search and ask, status, then the workbook as tables. */
export default function LegalPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const [params, setParams] = useSearchParams();
  const set = (key: string, value: string, also: Record<string, string> = {}) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries({ [key]: value, ...also })) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    setParams(next, { replace: true });
  };
  const tab = (params.get('tab') ?? 'legal') as Tab;
  const isReq = tab === 'legal' || tab === 'other';
  const q = params.get('q') ?? '';
  const query = { kind: tab === 'other' ? 'other' : 'legal', q, ...Object.fromEntries(REQUIREMENT_FILTERS.map((k) => [k, params.get(k) ?? undefined])) };
  const { data: summary } = useLegalSummary();
  const { data: requirements = [], isLoading } = useRequirements(query);
  const { data: allReqs = [] } = useRequirements();
  const { data: sources = [] } = useSources(tab === 'sources' ? { q } : undefined);
  const { data: renewals = [] } = useRenewals({ alert: params.get('alert') ?? undefined });
  const { data: decisions = [] } = useDecisions();
  const full = params.get('full') === '1';
  const [downloading, setDownloading] = useState(false);
  const a = summary?.attention;
  const accountables = useMemo(
    () => [...new Set(allReqs.flatMap((r) => r.accountable.split(/[;/]| and /).map((x) => x.trim())).filter(Boolean))].sort(),
    [allReqs],
  );
  const go = (t: Tab, also: Record<string, string> = {}) => {
    const next = new URLSearchParams();
    if (t !== 'legal') next.set('tab', t);
    for (const [k, v] of Object.entries(also)) next.set(k, v);
    setParams(next, { replace: true });
  };
  const filtered = REQUIREMENT_FILTERS.some((k) => params.get(k));

  const download = async () => {
    setDownloading(true);
    try {
      openBlob(await contextApi.exportFile('legal'), `GPS_Legal_and_Other_Requirements_${today()}.xlsx`, true);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Legal and other requirements</h1>
          <p className="text-sm text-neutral-600">
            GPS-HSP-613 · register GPS-HSF-615-01 (proposed) · ISO 45001 6.1.3 and 9.1.2.
            {a ? ` ${a.legal} legal obligations, ${a.other} other requirements.` : ''}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondary} onClick={download} disabled={downloading}>{downloading ? 'Preparing…' : 'Download Excel'}</button>
          {manager && <Link to="/context/import" className={secondary}>Import Excel</Link>}
          {manager && (
            <Link className={primary} to={tab === 'sources' ? '/legal/sources/new' : tab === 'renewals' ? '/legal/renewals/new'
              : tab === 'decisions' ? '/legal/decisions/new' : `/legal/new?kind=${tab === 'other' ? 'other' : 'legal'}`}>
              {tab === 'sources' ? 'Add source' : tab === 'renewals' ? 'Add renewal' : tab === 'decisions' ? 'Add decision'
                : tab === 'other' ? 'Add requirement' : 'Add obligation'}
            </Link>
          )}
        </div>
      </div>

      <AskPanel q={q} setQ={(v) => set('q', v)} aiEnabled={!!summary?.ai_enabled}
                onShowRefs={(refs) => go('legal', { refs: refs.filter((r) => r.startsWith('GPS-LR') || r.startsWith('OR-')).join(',') })} />

      {summary && a && (
        <section className="grid gap-3 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <div className="card p-4 sm:p-5 space-y-3">
            <div className="flex items-baseline justify-between">
              <p className="kicker">Compliance status — all requirements</p>
              <span className="text-xs text-neutral-600">A blank or unverified field is never compliant.</span>
            </div>
            <StatusBar counts={summary.by_status} onPick={(s) => go('legal', { status: s })} />
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Tile value={a.to_validate} label="Applicability to validate" tone="warn" onClick={() => go('legal', { applicability: 'to_validate' })} />
            <Tile value={a.gaps} label="Not met" hint="Noncompliant or partial" tone={a.gaps ? 'bad' : 'good'} onClick={() => go('legal', { gap: '1' })} />
            <Tile value={a.evaluations_due} label="Evaluations due" hint="within 14 days" tone="warn" onClick={() => go('legal', { due: '1' })} />
            <Tile value={a.renewals_expired + a.renewals_due} label="Renewals expired or due" hint={`${a.renewals_date_missing} with date missing`}
                  tone={a.renewals_expired ? 'bad' : 'warn'} onClick={() => go('renewals', a.renewals_expired ? { alert: 'expired' } : { alert: 'due' })} />
            <Tile value={a.open_actions} label="Open legal actions" onClick={undefined} />
            <Tile value={a.quarterly_due ? 'Due' : 'OK'} label="Quarterly check"
                  hint={a.quarterly_next ? `next ${formatDate(a.quarterly_next)}` : 'none recorded'} tone={a.quarterly_due ? 'warn' : 'good'}
                  onClick={() => go('reviews')} />
          </div>
        </section>
      )}

      <nav aria-label="Register sheets" className="flex gap-x-5 overflow-x-auto border-b border-divider text-sm">
        {TABS.filter(([k]) => k !== 'ai' || (manager && summary?.ai_enabled)).map(([k, t]) => {
          const n = { legal: a?.legal, other: a?.other, sources: undefined, renewals: renewals.length || undefined,
            decisions: decisions.length || undefined, reviews: undefined, ai: undefined }[k];
          return (
            <button key={k} type="button" onClick={() => go(k)} aria-current={tab === k ? 'page' : undefined}
                    className={cn('-mb-px whitespace-nowrap border-b-2 py-2', tab === k ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>
              {t}{n !== undefined && <span className="ml-1 text-xs font-normal text-neutral-500">{n}</span>}
            </button>
          );
        })}
      </nav>

      {isReq && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <select className={cn(input, 'w-auto')} value={params.get('applicability') ?? ''} onChange={(e) => set('applicability', e.target.value)} aria-label="Applicability">
              <option value="">Any applicability</option>
              {Object.entries(APPLICABILITY_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
            <select className={cn(input, 'w-auto')} value={params.get('status') ?? ''} onChange={(e) => set('status', e.target.value)} aria-label="Compliance status">
              <option value="">Any compliance status</option>
              {Object.entries(STATUS_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
            <select className={cn(input, 'w-auto')} value={params.get('priority') ?? ''} onChange={(e) => set('priority', e.target.value)} aria-label="Priority">
              <option value="">Any priority</option>
              {Object.entries(PRIORITY_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
            {tab === 'legal' && (
              <select className={cn(input, 'w-auto max-w-[16rem]')} value={params.get('source') ?? ''} onChange={(e) => set('source', e.target.value)} aria-label="Instrument">
                <option value="">Any instrument</option>
                {sources.map((s) => <option key={s.id} value={s.code}>{s.code} · {s.title}</option>)}
              </select>
            )}
            <select className={cn(input, 'w-auto')} value={params.get('accountable') ?? ''} onChange={(e) => set('accountable', e.target.value)} aria-label="Function">
              <option value="">Any function</option>
              {accountables.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
            <Chip on={params.get('gap') === '1'} onClick={() => set('gap', params.get('gap') ? '' : '1')}>Not met</Chip>
            <Chip on={params.get('due') === '1'} onClick={() => set('due', params.get('due') ? '' : '1')}>Evaluation due</Chip>
            <Chip on={params.get('incomplete') === '1'} onClick={() => set('incomplete', params.get('incomplete') ? '' : '1')}>Missing details</Chip>
            {params.get('refs') && <Chip on onClick={() => set('refs', '')}>AI answer only ×</Chip>}
            {filtered && <button type="button" className="link text-xs" onClick={() => go(tab)}>Clear filters</button>}
            <FullText on={full} set={set} />
          </div>
          <TableHint count={isLoading ? null : requirements.length} noun={tab === 'legal' ? 'obligations' : 'requirements'} />
          {!isLoading && (
            <RegisterTable columns={tab === 'legal' ? LEGAL_COLUMNS : OTHER_COLUMNS} rows={requirements} sections={grouped}
                           fullText={full} rowLink={(r) => `/legal/${r.id}`}
                           empty={q || filtered ? 'Nothing matches. Clear the search or filters.' : 'No entries yet. Import the GPS legal register workbook or add one.'} />
          )}
        </>
      )}

      {tab === 'sources' && (
        <>
          <TableHint count={sources.length} noun="legal sources (struck through: superseded)" />
          <RegisterTable columns={SOURCE_COLUMNS} rows={sources} fullText={full} rowLink={(s) => `/legal/sources/${s.id}`} empty="No legal sources yet." />
        </>
      )}
      {tab === 'renewals' && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {([['', 'All'], ['expired', 'Expired'], ['due', 'Due ≤60 days'], ['date_missing', 'Date missing'], ['current', 'Current']] as const).map(([k, t]) => (
              <Chip key={k} on={(params.get('alert') ?? '') === k} onClick={() => set('alert', k)}>{t}</Chip>
            ))}
            <FullText on={full} set={set} />
          </div>
          <TableHint count={renewals.length} noun="renewals" />
          <RegisterTable columns={RENEWAL_COLUMNS} rows={renewals} fullText={full} rowLink={(r) => `/legal/renewals/${r.id}`}
                         empty="No renewals match." />
        </>
      )}
      {tab === 'decisions' && (
        <>
          <TableHint count={decisions.length} noun="applicability decisions" />
          <RegisterTable columns={DECISION_COLUMNS} rows={decisions} fullText={full} rowLink={(d) => `/legal/decisions/${d.id}`}
                         empty="No applicability decisions recorded." />
        </>
      )}
      {tab === 'reviews' && <Reviews manager={manager} />}
      {tab === 'ai' && manager && <AiUpdates />}
    </div>
  );
}


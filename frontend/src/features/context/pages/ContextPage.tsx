import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '../format';
import { useAddReview, useRegister, useReviews, useSaveScope, useScope, useSummary } from '../hooks/useContext';
import { AttentionStrip, RegisterTabs } from '../components/parts';
import RegisterTable, { FullText, TableHint, type Column, type Section } from '../components/RegisterTable';
import { appColumns, byRef, refColumn } from '../components/columns';
import { PRIORITY_LABELS, STATUS_LABELS, SWOT_LABELS, type Issue, type Party, type ScopeStatement } from '../types';

/** Filters shared by the issue and party lists; kept in the URL so overview links land filtered. */
function useFilters() {
  const [params, setParams] = useSearchParams();
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  return { params, set };
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
            className={cn('rounded-sm px-2.5 py-1 text-xs', on ? 'bg-accent text-white' : 'border border-divider bg-paper text-ink')}>
      {children}
    </button>
  );
}


const SWOT_ORDER: Record<string, number> = { strength: 1, weakness: 2, opportunity: 3, threat: 4 };
const SECTION_NAMES: Record<string, string> = { strength: 'STRENGTHS', weakness: 'WEAKNESSES', opportunity: 'OPPORTUNITIES', threat: 'THREATS' };

function responsible(i: Issue): string {
  return [i.lead_department && `${i.lead_department.name} (Lead)`, ...i.supporting_departments.map((d) => d.name),
    i.responsibility_note].filter(Boolean).join('; ');
}

const ISSUE_COLUMNS: Column<Issue>[] = [
  refColumn<Issue>('/context/issues'),
  { key: 'date', label: 'Date', width: 104, sort: (i) => i.recorded_on, render: (i) => (i.recorded_on ? formatDate(i.recorded_on) : '—') },
  { key: 'issue', label: 'Issue', width: 300, long: true, sort: (i) => i.description, render: (i) => i.description },
  { key: 'effect', label: 'Effect on OHSMS', width: 260, long: true, render: (i) => i.effect_on_ohsms },
  { key: 'action', label: 'Action', width: 280, long: true, render: (i) => i.action },
  { key: 'expected', label: 'Expected result / effectiveness evidence', width: 250, long: true, render: (i) => i.expected_result },
  { key: 'status', label: 'Final status', width: 96, sort: (i) => i.status_display, render: (i) => i.status_display },
  { key: 'responsible', label: 'Responsible department(s)', width: 200, sort: (i) => responsible(i), render: (i) => responsible(i) || '—' },
  { key: 'scope', label: 'Int. / ext.', width: 92, sort: (i) => i.scope, render: (i) => (i.scope === 'internal' ? 'Internal' : 'External') },
  { key: 'swot', label: 'SWOT', width: 108, sort: (i) => SWOT_ORDER[i.swot] ?? null, render: (i) => i.swot_display || '—' },
  ...appColumns<Issue>(),
];

/** Unsorted, issues sit under the workbook's section rows: internal strengths/weaknesses, external opportunities/threats. */
function issueSections(rows: Issue[]): Section<Issue>[] {
  const groups: Section<Issue>[] = [];
  for (const scope of ['internal', 'external'] as const) {
    const mine = rows.filter((i) => i.scope === scope);
    const word = scope === 'internal' ? 'Internal' : 'External';
    for (const swot of (scope === 'internal' ? ['strength', 'weakness', 'opportunity', 'threat'] : ['opportunity', 'threat', 'strength', 'weakness'])) {
      const group = mine.filter((i) => i.swot === swot).sort(byRef);
      if (group.length) groups.push({ label: `${word} · ${SECTION_NAMES[swot]}`, rows: group });
    }
    const other = mine.filter((i) => !i.swot).sort(byRef);
    if (other.length) groups.push({ label: `${word} · NOT CLASSIFIED`, rows: other });
  }
  return groups;
}

function IssueList() {
  const { params, set } = useFilters();
  const query = Object.fromEntries(['scope', 'swot', 'status', 'q', 'incomplete', 'due'].map((k) => [k, params.get(k) ?? undefined]));
  const { data = [], isLoading } = useRegister('issues', query);
  const full = params.get('full') === '1';
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search ref or text" aria-label="Search issues"
               defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
        <select className={cn(input, 'w-auto')} value={params.get('scope') ?? ''} onChange={(e) => set('scope', e.target.value)} aria-label="Internal or external">
          <option value="">Internal & external</option><option value="internal">Internal</option><option value="external">External</option>
        </select>
        <select className={cn(input, 'w-auto')} value={params.get('swot') ?? ''} onChange={(e) => set('swot', e.target.value)} aria-label="SWOT">
          <option value="">All SWOT</option>
          {Object.entries(SWOT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select className={cn(input, 'w-auto')} value={params.get('status') ?? ''} onChange={(e) => set('status', e.target.value)} aria-label="Status">
          <option value="">Any status</option>
          {Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <Chip on={params.get('incomplete') === '1'} onClick={() => set('incomplete', params.get('incomplete') ? '' : '1')}>Missing details</Chip>
        <Chip on={params.get('due') === '1'} onClick={() => set('due', params.get('due') ? '' : '1')}>Review due</Chip>
        <FullText on={full} set={set} />
      </div>
      <TableHint count={isLoading ? null : data.length} noun="issues" />
      {!isLoading && (
        <RegisterTable columns={ISSUE_COLUMNS} rows={data} sections={issueSections} fullText={full}
                       rowLink={(i) => `/context/issues/${i.id}`} empty="No issues match. Import GPS-OHS-410-001 or add an issue." />
      )}
    </>
  );
}

const PRIORITY_ORDER: Record<string, number> = { manage_closely: 1, keep_satisfied: 2, keep_informed: 3, monitor: 4 };

const PARTY_COLUMNS: Column<Party>[] = [
  refColumn<Party>('/context/parties'),
  { key: 'party', label: 'Interested parties', width: 230, long: true, sort: (p) => p.name, render: (p) => p.name },
  { key: 'needs', label: 'Needs & expectations (OH&S)', width: 300, long: true, render: (p) => p.needs_expectations },
  { key: 'issues', label: 'Issues related to needs & expectations', width: 260, long: true, render: (p) => p.related_issues },
  { key: 'ro', label: 'Possible OH&S risk or opportunity', width: 260, long: true, render: (p) => p.risk_or_opportunity },
  { key: 'legal', label: 'Legal requirements (to verify)', width: 240, long: true, render: (p) => p.legal_requirements },
  { key: 'other', label: 'Other requirements / commitments', width: 240, long: true, render: (p) => p.other_requirements },
  { key: 'priority', label: 'Priority', width: 118, sort: (p) => PRIORITY_ORDER[p.priority] ?? null, render: (p) => p.priority_display || '—' },
  { key: 'scope', label: 'Int. / ext.', width: 92, sort: (p) => p.scope, render: (p) => (p.scope === 'internal' ? 'Internal' : 'External') },
  { key: 'verified', label: 'Legal verified', width: 96, app: true, sort: (p) => (p.legal_requirements ? Number(p.legal_verified) : null),
    render: (p) => (!p.legal_requirements ? '—' : p.legal_verified ? 'Yes' : <span className="text-amber-800">To verify</span>) },
  ...appColumns<Party>(),
];

function partySections(rows: Party[]): Section<Party>[] {
  return (['internal', 'external'] as const)
    .map((scope) => ({ label: scope === 'internal' ? 'INTERNAL INTERESTED PARTIES' : 'EXTERNAL INTERESTED PARTIES',
                       rows: rows.filter((p) => p.scope === scope).sort(byRef) }))
    .filter((g) => g.rows.length);
}

function PartyList() {
  const { params, set } = useFilters();
  const query = Object.fromEntries(['scope', 'priority', 'legal', 'q', 'incomplete', 'due'].map((k) => [k, params.get(k) ?? undefined]));
  const { data = [], isLoading } = useRegister('parties', query);
  const full = params.get('full') === '1';
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search ref, party or needs" aria-label="Search parties"
               defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
        <select className={cn(input, 'w-auto')} value={params.get('scope') ?? ''} onChange={(e) => set('scope', e.target.value)} aria-label="Internal or external">
          <option value="">Internal & external</option><option value="internal">Internal</option><option value="external">External</option>
        </select>
        <select className={cn(input, 'w-auto')} value={params.get('priority') ?? ''} onChange={(e) => set('priority', e.target.value)} aria-label="Priority">
          <option value="">Any priority</option>
          {Object.entries(PRIORITY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <Chip on={params.get('legal') === 'unverified'} onClick={() => set('legal', params.get('legal') ? '' : 'unverified')}>Legal not verified</Chip>
        <Chip on={params.get('incomplete') === '1'} onClick={() => set('incomplete', params.get('incomplete') ? '' : '1')}>Missing details</Chip>
        <Chip on={params.get('due') === '1'} onClick={() => set('due', params.get('due') ? '' : '1')}>Review due</Chip>
        <FullText on={full} set={set} />
      </div>
      <TableHint count={isLoading ? null : data.length} noun="interested parties" />
      {!isLoading && (
        <RegisterTable columns={PARTY_COLUMNS} rows={data} sections={partySections} fullText={full}
                       rowLink={(p) => `/context/parties/${p.id}`} empty="No interested parties match. Import GPS-OHS-420-001 or add a party." />
      )}
    </>
  );
}

// ── Reviews & scope ─────────────────────────────────────────────────────────────

function ScopeCard({ manager }: { manager: boolean }) {
  const { data: scope, isLoading } = useScope();
  const save = useSaveScope();
  const [draft, setDraft] = useState<ScopeStatement | null>(null);
  const blank: ScopeStatement = { scope_statement: '', boundaries_and_applicability: '', activities_products_services: '',
    exclusions: '', approved_on: null, approved_by_name: '', approval_reference: '' };
  const fields: [keyof ScopeStatement, string][] = [
    ['scope_statement', 'Scope statement'], ['boundaries_and_applicability', 'Boundaries and applicability'],
    ['activities_products_services', 'Activities, products and services'], ['exclusions', 'Exclusions (with justification)'],
  ];
  if (isLoading) return null;
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="kicker">OH&S management system scope (4.3)</p>
        {manager && !draft && <button type="button" className="link text-sm" onClick={() => setDraft({ ...blank, ...(scope ?? {}) })}>Edit</button>}
      </div>
      {draft ? (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate({ ...draft, approved_on: draft.approved_on || null }, { onSuccess: () => setDraft(null) }); }}>
          {fields.map(([k, text]) => (
            <div key={k}>
              <label className={label} htmlFor={`scope-${k}`}>{text}</label>
              <textarea id={`scope-${k}`} rows={k === 'scope_statement' ? 4 : 2} className={input} value={String(draft[k] ?? '')}
                        onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} />
            </div>
          ))}
          <p className="text-xs text-neutral-600">The Managing Director approves the scope and its changes (HSP-400 §9).</p>
          <div className="grid gap-3 sm:grid-cols-3">
            <div><label className={label} htmlFor="scope-ao">Approved on</label>
              <input id="scope-ao" type="date" className={input} value={draft.approved_on ?? ''} max={today()} onChange={(e) => setDraft({ ...draft, approved_on: e.target.value })} /></div>
            <div><label className={label} htmlFor="scope-ab">Approved by</label>
              <input id="scope-ab" className={input} value={draft.approved_by_name} onChange={(e) => setDraft({ ...draft, approved_by_name: e.target.value })} /></div>
            <div><label className={label} htmlFor="scope-ar">Approval reference</label>
              <input id="scope-ar" className={input} value={draft.approval_reference} onChange={(e) => setDraft({ ...draft, approval_reference: e.target.value })} /></div>
          </div>
          {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
          <div className="flex gap-2"><button className={primary} disabled={save.isPending}>Save scope</button>
            <button type="button" className={secondary} onClick={() => setDraft(null)}>Cancel</button></div>
        </form>
      ) : scope ? (
        <dl className="space-y-2 text-sm">
          {fields.map(([k, text]) => scope[k] ? <div key={k}><dt className="text-xs text-neutral-600">{text}</dt><dd className="whitespace-pre-line">{String(scope[k])}</dd></div> : null)}
          <p className="text-xs text-neutral-600">
            {scope.approved_on ? `Approved ${formatDate(scope.approved_on)} by ${scope.approved_by_name}${scope.approval_reference ? ` (${scope.approval_reference})` : ''}.` : 'Not approved yet.'}
          </p>
        </dl>
      ) : <p className="text-sm text-neutral-600">No scope statement recorded yet.</p>}
    </section>
  );
}

function Reviews({ manager }: { manager: boolean }) {
  const { data = [] } = useReviews();
  const add = useAddReview();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ held_on: today(), participants: '', worker_input: '', outcomes: '', climate: '',
    climate_reasons: '', climate_evidence: '', next_review_due: '' });
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    add.mutate({ held_on: form.held_on, participants: form.participants, worker_input: form.worker_input,
      outcomes: form.outcomes, climate_relevant: form.climate === '' ? null : form.climate === 'yes',
      climate_reasons: form.climate_reasons, climate_evidence: form.climate_evidence,
      next_review_due: form.next_review_due || null }, { onSuccess: () => setOpen(false) });
  };
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="kicker">Annual context reviews (HSP-400 §5, §10)</p>
        {manager && !open && <button type="button" className="link text-sm" onClick={() => setOpen(true)}>Record a review</button>}
      </div>
      {open && (
        <form onSubmit={submit} className="grid gap-3 border-b border-divider pb-4 sm:grid-cols-2">
          <div><label className={label} htmlFor="rv-held">Held on</label>
            <input id="rv-held" type="date" className={input} value={form.held_on} max={today()} onChange={(e) => setForm({ ...form, held_on: e.target.value })} /></div>
          <div><label className={label} htmlFor="rv-next">Next review due</label>
            <input id="rv-next" type="date" className={input} value={form.next_review_due} onChange={(e) => setForm({ ...form, next_review_due: e.target.value })} />
            <p className="mt-1 text-xs text-neutral-600">Blank: one year after the review.</p></div>
          {([['participants', 'Who took part'], ['worker_input', 'Worker input (how workers contributed, what they raised)'], ['outcomes', 'Outcomes and decisions']] as const).map(([k, text]) => (
            <div key={k} className="sm:col-span-2"><label className={label} htmlFor={`rv-${k}`}>{text}</label>
              <textarea id={`rv-${k}`} rows={2} className={input} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></div>
          ))}
          <div><label className={label} htmlFor="rv-climate">Is climate change relevant to GPS’s OH&S outcomes? (§6.1)</label>
            <select id="rv-climate" className={input} value={form.climate} onChange={(e) => setForm({ ...form, climate: e.target.value })}>
              <option value="">Not decided</option><option value="yes">Yes, relevant</option><option value="no">No, not relevant</option>
            </select></div>
          <div><label className={label} htmlFor="rv-cr">Reasons</label>
            <textarea id="rv-cr" rows={2} className={input} value={form.climate_reasons} onChange={(e) => setForm({ ...form, climate_reasons: e.target.value })} /></div>
          <div className="sm:col-span-2"><label className={label} htmlFor="rv-ce">Climate evidence</label>
            <textarea id="rv-ce" rows={2} className={input} value={form.climate_evidence} onChange={(e) => setForm({ ...form, climate_evidence: e.target.value })} /></div>
          {add.error && <p role="alert" className="text-sm text-red-700 sm:col-span-2">{apiError(add.error)}</p>}
          <div className="flex gap-2 sm:col-span-2"><button className={primary} disabled={add.isPending}>Save review</button>
            <button type="button" className={secondary} onClick={() => setOpen(false)}>Cancel</button></div>
        </form>
      )}
      {data.length === 0 ? <p className="text-sm text-neutral-600">No context review recorded yet.</p> : (
        <ul className="divide-y divide-divider text-sm">
          {data.map((r) => (
            <li key={r.id} className="space-y-1 py-3">
              <p><b>{formatDate(r.held_on)}</b> · recorded by {r.recorded_by} · next due {formatDate(r.next_review_due)}</p>
              <p className="text-neutral-700"><span className="text-neutral-500">Participants:</span> {r.participants}</p>
              <p className="text-neutral-700"><span className="text-neutral-500">Worker input:</span> {r.worker_input}</p>
              {r.outcomes && <p className="text-neutral-700"><span className="text-neutral-500">Outcomes:</span> {r.outcomes}</p>}
              <p className="text-neutral-700"><span className="text-neutral-500">Climate:</span>{' '}
                {r.climate_relevant === null ? 'not decided' : r.climate_relevant ? 'relevant' : 'not relevant'}{r.climate_reasons && ` — ${r.climate_reasons}`}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Context of the organization: issues (4.1), interested parties (4.2), reviews and scope (4.3). */
export default function ContextPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const [params] = useSearchParams();
  const tab = params.get('tab') ?? 'issues';
  const { data: summary } = useSummary();
  return (
    <div className={cn('mx-auto space-y-4 px-4 py-5 lg:px-8 lg:py-8', tab === 'reviews' ? 'max-w-6xl' : 'max-w-[100rem]')}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Context of the organization</h1>
          <p className="text-sm text-neutral-600">
            GPS-HSP-400. {summary ? `${summary.issues} issues · ${summary.parties} interested parties · ${summary.risks} risk & opportunity entries.` : ''}
          </p>
        </div>
        {manager && tab !== 'reviews' && (
          <Link to={tab === 'parties' ? '/context/parties/new' : '/context/issues/new'} className={primary}>
            {tab === 'parties' ? 'Add interested party' : 'Add issue'}
          </Link>
        )}
      </div>
      <RegisterTabs />
      {manager && <AttentionStrip summary={summary} />}
      {tab === 'parties' ? <PartyList /> : tab === 'reviews' ? (
        <div className="grid gap-4 lg:grid-cols-2"><ScopeCard manager={manager} /><Reviews manager={manager} /></div>
      ) : <IssueList />}
    </div>
  );
}

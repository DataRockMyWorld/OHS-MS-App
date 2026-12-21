import { useMemo, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '../format';
import { useAddReview, useRegister, useReviews, useSaveScope, useScope, useSummary } from '../hooks/useContext';
import { ContextHeader } from '../components/Header';
import RegisterTable, { type Column, type Section } from '../components/RegisterTable';
import { byRef, refColumn } from '../components/columns';
import { PRIORITY_LABELS, STATUS_LABELS, SWOT_LABELS, type Issue, type Party, type ScopeStatement } from '../types';

/** Filters live in the URL so overview links land filtered. */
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

/** Filters that only arrive from links (the overview): shown as removable chips, not as controls. */
const LINKED: Record<string, (v: string) => string> = {
  quarter_due: () => 'Quarterly review due', band: (v) => `Rating: ${v}`,
  due: () => 'Review due', incomplete: () => 'Missing details', legal: () => 'Legal requirements not verified',
  status: (v) => `Status: ${STATUS_LABELS[v as keyof typeof STATUS_LABELS] ?? v}`,
  swot: (v) => SWOT_LABELS[v as keyof typeof SWOT_LABELS] ?? v,
  priority: (v) => PRIORITY_LABELS[v as keyof typeof PRIORITY_LABELS] ?? v,
};

const SCOPES: [string, string][] = [['', 'All'], ['internal', 'Internal'], ['external', 'External']];
/** The risks register splits by source (internal, external, interested party), the others by scope. */
const scopeKey = (scopes: [string, string][]) => (scopes.some(([k]) => k === 'party') ? 'source' : 'scope');

/** Search, internal / external, and any filter a link brought in. Nothing else. */
export function Toolbar({ placeholder, full, scopes = SCOPES, children }: { placeholder: string; full: boolean; scopes?: [string, string][]; children?: ReactNode }) {
  const { params, set } = useFilters();
  const scope = params.get(scopeKey(scopes)) ?? '';
  const linked = Object.keys(LINKED).filter((k) => params.get(k));
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input className={cn(input, 'w-full sm:max-w-xs')} type="search" placeholder={placeholder} aria-label={placeholder}
             defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
      <div className="inline-flex overflow-hidden rounded-md border border-divider bg-paper text-sm" role="group" aria-label="Internal or external">
        {scopes.map(([k, t]) => (
          <button key={k} type="button" aria-pressed={scope === k} onClick={() => set(scopeKey(scopes), k)}
                  className={cn('px-3 py-1.5', scope === k ? 'bg-accent text-white' : 'text-ink hover:bg-ink/[0.05]')}>{t}</button>
        ))}
      </div>
      {children}
      {linked.map((k) => (
        <button key={k} type="button" onClick={() => set(k, '')} className="rounded-sm bg-accent px-2.5 py-1 text-xs text-white">
          {LINKED[k](params.get(k)!)} ×
        </button>
      ))}
      <label className="ml-auto hidden items-center gap-1.5 text-xs text-neutral-700 sm:inline-flex">
        <input type="checkbox" checked={full} onChange={(e) => set('full', e.target.checked ? '1' : '')} /> Full text
      </label>
    </div>
  );
}

/** Phones: one card per row, in the same sections. */
export function Cards<T extends { id: string; ref: string }>({ sections, to, title, meta }: {
  sections: Section<T>[]; to: (row: T) => string; title: (row: T) => string; meta: (row: T) => ReactNode;
}) {
  return (
    <div className="space-y-4 sm:hidden">
      {sections.map((g) => (
        <section key={g.label} className="space-y-2">
          <p className="kicker">{g.label} <span className="text-neutral-500">· {g.rows.length}</span></p>
          <ul className="divide-y divide-divider rounded border border-divider bg-paper">
            {g.rows.map((r) => (
              <li key={r.id}>
                <Link to={to(r)} className="block space-y-1 px-3 py-2.5 hover:bg-accent-100">
                  <p className="flex items-baseline justify-between gap-2"><b className="tabular-nums text-accent-800">{r.ref}</b>{meta(r)}</p>
                  <p className="text-sm text-ink">{title(r)}</p>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const SECTION_NAMES: Record<string, string> = { strength: 'Strengths', weakness: 'Weaknesses', opportunity: 'Opportunities', threat: 'Threats' };

function responsible(i: Issue): string {
  return i.responsibility_note || [i.lead_department && `${i.lead_department.name} (Lead)`, ...i.supporting_departments.map((d) => d.name)]
    .filter(Boolean).join('; ');
}

const STATUS_TONE: Record<string, string> = { open: 'text-ink', closed: 'text-emerald-800', na: 'text-neutral-500' };

/** The workbook's columns (GPS-HSF-410-001), nothing more; the sections say internal/external and SWOT. */
const ISSUE_COLUMNS: Column<Issue>[] = [
  refColumn<Issue>('/context/issues'),
  { key: 'date', label: 'Date', width: 88, sort: (i) => i.recorded_on, render: (i) => (i.recorded_on ? formatDate(i.recorded_on) : '—') },
  { key: 'issue', label: 'Issue', width: 210, long: true, sort: (i) => i.description, render: (i) => i.description },
  { key: 'effect', label: 'Effect on OHSMS', width: 170, long: true, render: (i) => i.effect_on_ohsms },
  { key: 'action', label: 'Action', width: 200, long: true, render: (i) => i.action },
  { key: 'expected', label: 'Expected result / effectiveness evidence', width: 170, long: true, render: (i) => i.expected_result },
  { key: 'status', label: 'Final status', width: 70, sort: (i) => i.status_display,
    render: (i) => <span className={STATUS_TONE[i.status]}>{i.status_display}</span> },
  { key: 'responsible', label: 'Responsible department(s)', width: 150, sort: (i) => responsible(i), render: (i) => responsible(i) || '—' },
];

/** Unsorted, issues sit under the workbook's sections: internal strengths/weaknesses, external opportunities/threats. */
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
    if (other.length) groups.push({ label: `${word} · Not classified`, rows: other });
  }
  return groups;
}

function IssueList() {
  const { params } = useFilters();
  const query = Object.fromEntries(['scope', 'swot', 'status', 'q', 'incomplete', 'due'].map((k) => [k, params.get(k) ?? undefined]));
  const { data = [], isLoading } = useRegister('issues', query);
  const full = params.get('full') === '1';
  const sections = useMemo(() => issueSections(data), [data]);
  return (
    <>
      <Toolbar placeholder="Search issues" full={full} />
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : !data.length ? (
        <p className="card p-4 text-sm text-neutral-600 sm:p-5">No issues match.</p>
      ) : (
        <>
          <div className="hidden sm:block">
            <RegisterTable columns={ISSUE_COLUMNS} rows={data} sections={issueSections} fullText={full}
                           rowLink={(i) => `/context/issues/${i.id}`} empty="" />
          </div>
          <Cards sections={sections} to={(i) => `/context/issues/${i.id}`} title={(i) => i.description}
                 meta={(i) => <span className={cn('text-xs', STATUS_TONE[i.status])}>{i.status_display}</span>} />
        </>
      )}
    </>
  );
}

const PRIORITY_ORDER: Record<string, number> = { manage_closely: 1, keep_satisfied: 2, keep_informed: 3, monitor: 4 };

/** The workbook's columns (GPS-HSF-420-001). */
const PARTY_COLUMNS: Column<Party>[] = [
  refColumn<Party>('/context/parties'),
  { key: 'party', label: 'Interested parties', width: 200, long: true, sort: (p) => p.name, render: (p) => p.name },
  { key: 'needs', label: 'Needs & expectations (OH&S)', width: 250, long: true, render: (p) => p.needs_expectations },
  { key: 'issues', label: 'Issues related to needs & expectations', width: 220, long: true, render: (p) => p.related_issues },
  { key: 'ro', label: 'Possible OH&S risk or opportunity', width: 220, long: true, render: (p) => p.risk_or_opportunity },
  { key: 'legal', label: 'Legal requirements (to verify)', width: 200, long: true, render: (p) => p.legal_requirements },
  { key: 'other', label: 'Other requirements / commitments', width: 200, long: true, render: (p) => p.other_requirements },
  { key: 'priority', label: 'Priority', width: 112, sort: (p) => PRIORITY_ORDER[p.priority] ?? null, render: (p) => p.priority_display || '—' },
];

function partySections(rows: Party[]): Section<Party>[] {
  return (['internal', 'external'] as const)
    .map((scope) => ({ label: scope === 'internal' ? 'Internal interested parties' : 'External interested parties',
                       rows: rows.filter((p) => p.scope === scope).sort(byRef) }))
    .filter((g) => g.rows.length);
}

function PartyList() {
  const { params } = useFilters();
  const query = Object.fromEntries(['scope', 'priority', 'legal', 'q', 'incomplete', 'due'].map((k) => [k, params.get(k) ?? undefined]));
  const { data = [], isLoading } = useRegister('parties', query);
  const full = params.get('full') === '1';
  const sections = useMemo(() => partySections(data), [data]);
  return (
    <>
      <Toolbar placeholder="Search interested parties" full={full} />
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : !data.length ? (
        <p className="card p-4 text-sm text-neutral-600 sm:p-5">No interested parties match.</p>
      ) : (
        <>
          <div className="hidden sm:block">
            <RegisterTable columns={PARTY_COLUMNS} rows={data} sections={partySections} fullText={full}
                           rowLink={(p) => `/context/parties/${p.id}`} empty="" />
          </div>
          <Cards sections={sections} to={(p) => `/context/parties/${p.id}`} title={(p) => p.name}
                 meta={(p) => <span className="text-xs text-neutral-600">{p.priority_display}</span>} />
        </>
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
  const a = summary?.attention;
  return (
    <div className={cn('mx-auto space-y-4 px-4 py-5 lg:px-8 lg:py-8', tab === 'reviews' ? 'max-w-6xl' : 'max-w-[100rem]')}>
      <ContextHeader action={tab !== 'reviews' && (
        <Link to={tab === 'parties' ? '/context/parties/new' : '/context/issues/new'} className={primary}>
          {tab === 'parties' ? 'Add interested party' : 'Add issue'}
        </Link>
      )} />
      {tab === 'parties' ? <PartyList /> : tab === 'reviews' ? (
        <>
          {a?.context_review_due && (
            <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              {a.context_review_next ? `The annual context review is due (${formatDate(a.context_review_next)}).` : 'No annual context review recorded yet.'}
            </p>
          )}
          <div className="grid gap-4 lg:grid-cols-2"><ScopeCard manager={manager} /><Reviews manager={manager} /></div>
        </>
      ) : <IssueList />}
    </div>
  );
}

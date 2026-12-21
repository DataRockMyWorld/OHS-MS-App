import { useMemo, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { useMatrix } from '@/features/context/hooks/useContext';
import RegisterTable, { type Column, type Section } from '@/features/context/components/RegisterTable';
import { byRef, refColumn } from '@/features/context/components/columns';
import { DocumentControl } from '@/features/context/components/Header';
import { Cards } from '@/features/context/pages/ContextPage';
import { apiError, input, label, primary, secondary, today } from '@/features/context/format';
import HiraMatrix from '../components/HiraMatrix';
import RatingCell from '../components/RatingCell';
import { useAddHiraReview, useAreas, useHazards, useHiraReviews, useHiraSummary, useSaveValidation, useValidation } from '../hooks';
import { BAND_CELL, RATING_CELL, VALIDATION_STATUS_LABELS, type Hazard, type ValidationAction } from '../types';

const score = (n: number | null) => n ?? '—';
const text = (v: string) => v || <span className="text-neutral-500">—</span>;

/** The columns of GPS-HSF-612-001, in the workbook's order. */
const COLUMNS: Column<Hazard>[] = [
  { ...refColumn<Hazard>('/hira/hazards'), label: 'Master ID', sort: (h) => h.ref },
  { key: 'category', label: 'Category', width: 170, long: true, sort: (h) => h.category || null, render: (h) => text(h.category) },
  { key: 'area', label: 'Source area', width: 130, sort: (h) => h.source_area || null, render: (h) => text(h.source_area) },
  { key: 'source', label: 'Source reference', width: 92, sort: (h) => h.source_ref || null, render: (h) => text(h.source_ref) },
  { key: 'activity', label: 'Activity / location', width: 190, long: true, sort: (h) => h.activity || null, render: (h) => h.activity },
  { key: 'hazard', label: 'Hazard', width: 180, long: true, sort: (h) => h.hazard, render: (h) => h.hazard },
  { key: 'event', label: 'Event / exposure', width: 230, long: true, render: (h) => h.hazardous_event },
  { key: 'causes', label: 'Causes / triggers', width: 210, long: true, render: (h) => h.causes },
  { key: 'consequences', label: 'Human consequences', width: 200, long: true, render: (h) => h.consequences },
  { key: 'persons', label: 'Persons / functions exposed', width: 190, long: true, render: (h) => h.persons_exposed },
  { key: 'ip', label: 'Initial P', width: 70, sort: (h) => h.initial_probability, render: (h) => score(h.initial_probability) },
  { key: 'ie', label: 'Initial E', width: 70, sort: (h) => h.initial_effect, render: (h) => score(h.initial_effect) },
  { key: 'initial', label: 'Initial rating', width: 80, sort: (h) => h.initial?.score ?? null,
    cellClass: (h) => (h.initial ? RATING_CELL[h.initial.tone] : undefined),
    render: (h) => (h.initial ? <b className="tabular-nums">{h.initial.score}</b> : <span className="text-neutral-500">—</span>) },
  { key: 'preventive', label: 'Existing preventive controls (reported)', width: 230, long: true, render: (h) => h.preventive_controls },
  { key: 'protective', label: 'Existing protective controls (reported)', width: 210, long: true, render: (h) => h.protective_controls },
  { key: 'rp', label: 'Residual P', width: 76, sort: (h) => h.residual_probability, render: (h) => score(h.residual_probability) },
  { key: 're', label: 'Residual E', width: 76, sort: (h) => h.residual_effect, render: (h) => score(h.residual_effect) },
  { key: 'residual', label: 'Residual rating', width: 84, sort: (h) => h.residual?.score ?? null,
    cellClass: (h) => (h.residual ? RATING_CELL[h.residual.tone] : undefined),
    render: (h) => (h.residual ? <b className="tabular-nums">{h.residual.score}</b> : <span className="text-neutral-500">—</span>) },
  { key: 'band', label: 'Risk band', width: 96, sort: (h) => h.residual?.score ?? null,
    cellClass: (h) => (h.residual ? BAND_CELL[h.residual.tone] : undefined),
    render: (h) => h.residual?.label ?? <span className="text-neutral-500">Not scored</span> },
  { key: 'further', label: 'Additional controls / actions', width: 260, long: true, render: (h) => h.further_controls },
  { key: 'owner', label: 'Action owner', width: 160, sort: (h) => h.responsible_function || null, render: (h) => h.responsible_function },
  { key: 'status', label: 'Status / verification', width: 200, long: true, sort: (h) => h.review_status || null, render: (h) => h.review_status },
  { key: 'original', label: 'Original source', width: 200, long: true, render: (h) => h.original_source },
];

/** Unsorted, rows sit under their activity tab in workbook order, like the sheets. */
function areaSections(rows: Hazard[]): Section<Hazard>[] {
  const order: string[] = [];
  for (const h of rows) if (!order.includes(h.assessment.id)) order.push(h.assessment.id);
  return order.map((id) => {
    const mine = rows.filter((h) => h.assessment.id === id).sort((a, b) => a.position - b.position || byRef(a, b));
    return { label: `${mine[0].assessment.code} - ${mine[0].assessment.title}`, rows: mine };
  });
}

/** Filters that arrive from links (Overview, the matrix): shown as removable chips. */
const LINKED: Record<string, (v: string) => string> = {
  cell: (v) => `Cell ${v.replace('-', ' × ')}`, unscored: () => 'Not scored', acceptance: () => 'No acceptance decision',
  unverified: () => 'Controls not verified', incomplete: () => 'Missing details', due: () => 'Review due',
};

function Toolbar({ set, params, areas, bands }: {
  set: (k: string, v: string) => void; params: URLSearchParams;
  areas: { id: string; code: string; title: string; hazards: number | null }[]; bands: { code: string; label: string }[];
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input className={cn(input, 'w-full sm:max-w-xs')} type="search" placeholder="Search ID, activity, hazard…" aria-label="Search the HIRA"
             defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
      <select className={cn(input, 'w-auto')} value={params.get('assessment') ?? ''} onChange={(e) => set('assessment', e.target.value)}
              aria-label="Activity tab">
        <option value="">All activity tabs</option>
        {areas.map((a) => <option key={a.id} value={a.id}>{a.code} - {a.title} ({a.hazards ?? 0})</option>)}
      </select>
      <select className={cn(input, 'w-auto')} value={params.get('band') ?? ''} onChange={(e) => set('band', e.target.value)}
              aria-label="Risk band">
        <option value="">Any risk band</option>
        {bands.map((b) => <option key={b.code} value={b.code}>{b.label}</option>)}
      </select>
      {Object.keys(LINKED).filter((k) => params.get(k)).map((k) => (
        <button key={k} type="button" onClick={() => set(k, '')} className="rounded-sm bg-accent px-2.5 py-1 text-xs text-white">
          {LINKED[k](params.get(k)!)} ×
        </button>
      ))}
      <label className="ml-auto hidden items-center gap-1.5 text-xs text-neutral-700 sm:inline-flex">
        <input type="checkbox" checked={params.get('full') === '1'} onChange={(e) => set('full', e.target.checked ? '1' : '')} /> Full text
      </label>
    </div>
  );
}

const STATUS_CHIP: Record<string, string> = {
  pending: 'border-amber-500 bg-amber-50 text-amber-900',
  in_progress: 'border-accent-400 bg-accent-100 text-accent-800',
  deferred: 'border-neutral-400 text-neutral-700',
  done: 'border-emerald-600 bg-emerald-50 text-emerald-900',
};

function ValidationRow({ v, manager, canRaise }: { v: ValidationAction; manager: boolean; canRaise: boolean }) {
  const save = useSaveValidation();
  const [form, setForm] = useState<{ status: string; note: string } | null>(null);
  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-sm text-ink"><b className="tabular-nums text-accent-800">{v.number}</b> · {v.action}</p>
          <p className="mt-0.5 text-xs text-neutral-600">{v.area}{v.owner && ` · ${v.owner}`}</p>
          {v.note && <p className="mt-1 text-xs text-neutral-700">{v.note}</p>}
        </div>
        <div className="flex items-center gap-3">
          <span className={cn('rounded-sm border px-2 py-0.5 text-xs', STATUS_CHIP[v.status])}>{v.status_display}</span>
          {manager && !form && <button type="button" className="link text-xs" onClick={() => setForm({ status: v.status, note: v.note })}>Update</button>}
          {canRaise && v.status !== 'done' && (
            <Link className="link text-xs" to={`/corrective-actions/new?title=${encodeURIComponent(`HIRA validation ${v.number}: ${v.action}`.slice(0, 250))}`}>Raise action</Link>
          )}
        </div>
      </div>
      {form && (
        <form className="grid gap-3 rounded border border-divider bg-canvas p-3 sm:grid-cols-[180px_1fr]" onSubmit={(e) => {
          e.preventDefault();
          save.mutate({ id: v.id, data: form }, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor={`vs-${v.id}`}>Status</label>
            <select id={`vs-${v.id}`} className={input} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              {Object.entries(VALIDATION_STATUS_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select></div>
          <div><label className={label} htmlFor={`vn-${v.id}`}>Verification note and evidence</label>
            <textarea id={`vn-${v.id}`} rows={2} className={input} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></div>
          {save.error && <p role="alert" className="text-sm text-red-700 sm:col-span-2">{apiError(save.error)}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2">
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button>
            <button className={primary} disabled={save.isPending}>Save</button>
          </div>
        </form>
      )}
    </li>
  );
}

function Validation({ manager, canRaise }: { manager: boolean; canRaise: boolean }) {
  const { data = [], isLoading } = useValidation();
  const open = data.filter((v) => v.status !== 'done').length;
  return (
    <section className="card max-w-4xl space-y-1 p-4 sm:p-5">
      <p className="kicker">Assessment validation and control evidence</p>
      <p className="text-xs text-neutral-600">
        {isLoading ? 'Loading…' : `${open} of ${data.length} open.`} Ratings, controls and ownership are relied on only once validated
        with the affected workers and managers. Marking one done needs the evidence.
      </p>
      {data.length === 0 && !isLoading ? <p className="py-3 text-sm text-neutral-600">None recorded. They come from the workbook's VALIDATION ACTIONS sheet.</p> : (
        <ul className="divide-y divide-divider">
          {data.map((v) => <ValidationRow key={v.id} v={v} manager={manager} canRaise={canRaise} />)}
        </ul>
      )}
    </section>
  );
}

function Reviews({ manager }: { manager: boolean }) {
  const { data = [] } = useHiraReviews();
  const add = useAddHiraReview();
  const [form, setForm] = useState<{ held_on: string; reviewers: string; worker_input: string; outcome: string; next_review_due: string } | null>(null);
  return (
    <section className="card p-4 sm:p-5 max-w-3xl space-y-3">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Formal HIRA reviews — at least every six months (HSP-612 §10)</p>
        {manager && !form && (
          <button type="button" className="link text-sm"
                  onClick={() => setForm({ held_on: today(), reviewers: '', worker_input: '', outcome: '', next_review_due: '' })}>Record a review</button>
        )}
      </div>
      {form && (
        <form className="grid gap-3 border-b border-divider pb-4 sm:grid-cols-2" onSubmit={(e) => {
          e.preventDefault();
          add.mutate({ ...form, next_review_due: form.next_review_due || null }, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor="hr-held">Held on</label>
            <input id="hr-held" type="date" className={input} value={form.held_on} max={today()} onChange={(e) => setForm({ ...form, held_on: e.target.value })} /></div>
          <div><label className={label} htmlFor="hr-next">Next review due</label>
            <input id="hr-next" type="date" className={input} value={form.next_review_due} onChange={(e) => setForm({ ...form, next_review_due: e.target.value })} />
            <p className="mt-1 text-xs text-neutral-600">Blank: six months after the review.</p></div>
          {([['reviewers', 'Reviewers (HSE and process owners)'], ['worker_input', 'Worker input'], ['outcome', 'Outcome: changes, ineffective controls, new hazards']] as const).map(([k, text]) => (
            <div key={k} className="sm:col-span-2"><label className={label} htmlFor={`hr-${k}`}>{text}</label>
              <textarea id={`hr-${k}`} rows={2} className={input} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></div>
          ))}
          {add.error && <p role="alert" className="text-sm text-red-700 sm:col-span-2">{apiError(add.error)}</p>}
          <div className="flex gap-2 sm:col-span-2"><button className={primary} disabled={add.isPending}>Save review</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      {data.length === 0 ? <p className="text-sm text-neutral-600">No HIRA review recorded yet.</p> : (
        <ul className="divide-y divide-divider text-sm">
          {data.map((r) => (
            <li key={r.id} className="space-y-1 py-3">
              <p><b>{formatDate(r.held_on)}</b> · recorded by {r.recorded_by} · next due {formatDate(r.next_review_due)}</p>
              <p className="text-neutral-700"><span className="text-neutral-500">Reviewers:</span> {r.reviewers}</p>
              {r.worker_input && <p className="text-neutral-700"><span className="text-neutral-500">Worker input:</span> {r.worker_input}</p>}
              {r.outcome && <p className="text-neutral-700"><span className="text-neutral-500">Outcome:</span> {r.outcome}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The HIRA (GPS-HSF-612-001): one header, the register in the workbook's columns, validation and reviews. */
export default function HiraPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const [params, setParams] = useSearchParams();
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const tab = params.get('tab') ?? 'register';
  const area = params.get('assessment') ?? '';
  const which = params.get('which') === 'initial' ? 'initial' : 'residual';
  const query = Object.fromEntries(['assessment', 'q', 'band', 'cell', 'unscored', 'acceptance', 'unverified', 'incomplete', 'due']
    .map((k) => [k, params.get(k) ?? undefined]));
  const { data: areas = [] } = useAreas();
  const { data: hazards = [], isLoading } = useHazards({ ...query, which });
  const { data: summary } = useHiraSummary(area || undefined);
  const { data: matrix } = useMatrix();
  const full = params.get('full') === '1';
  const columns = useMemo(() => COLUMNS, []);
  const a = summary?.attention;
  const tabs: [string, string, ReactNode][] = [
    ['register', 'Register', a?.hazards],
    ['validation', 'Validation actions', a?.validation_open ? <span className="text-amber-700">{a.validation_open} open</span> : null],
    ['reviews', 'Six-monthly reviews', a?.hira_review_due ? <span className="inline-block h-1.5 w-1.5 rounded-full bg-amber-500 align-middle" aria-label="review due" /> : null],
  ];

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-heading text-[26px] font-medium text-ink">Hazard identification & risk assessment</h1>
          <div className="flex flex-wrap gap-2">
            {manager && <Link to="/context/import" className={secondary}>Import / export</Link>}
            {manager && <Link to={`/hira/hazards/new${area ? `?assessment=${area}` : ''}`} className={primary}>Add assessment</Link>}
          </div>
        </div>
        <nav aria-label="HIRA" className="flex gap-x-6 overflow-x-auto border-b border-divider text-sm">
          {tabs.map(([k, t, extra]) => (
            <button key={k} type="button" onClick={() => set('tab', k === 'register' ? '' : k)} aria-current={tab === k ? 'page' : undefined}
                    className={cn('-mb-px whitespace-nowrap border-b-2 py-2', tab === k ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>
              {t}{extra !== null && extra !== undefined && <span className="ml-1.5 text-xs font-normal text-neutral-500">{extra}</span>}
            </button>
          ))}
        </nav>
        {summary?.control && <DocumentControl c={summary.control} manager={manager} />}
      </div>

      {tab === 'reviews' ? <Reviews manager={manager} /> : tab === 'validation' ? (
        <Validation manager={manager} canRaise={hasCapability(user, 'actions.raise')} />
      ) : (
        <>
          {matrix && summary && (
            <details className="card group" open={!!params.get('cell')}>
              <summary className="cursor-pointer list-none px-4 py-3 text-sm font-semibold text-ink sm:px-5">
                <span className="mr-1 inline-block transition-transform group-open:rotate-90">▸</span> Risk matrix (5 × 5)
                <span className="ml-2 text-xs font-normal text-neutral-600">GPS-HSP-612 · human injury and ill health only · click a cell to filter</span>
              </summary>
              <div className="border-t border-divider p-3 sm:p-4">
                <HiraMatrix matrix={matrix} counts={summary.heat[which]} unscored={summary.heat[which].unscored ?? 0}
                            which={which} onWhich={(w) => set('which', w === 'residual' ? '' : w)}
                            selected={params.get('cell')} onSelect={(cell) => set('cell', cell ?? '')} />
              </div>
            </details>
          )}
          <Toolbar set={set} params={params} areas={areas} bands={matrix?.bands ?? []} />
          {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
            <>
              <div className="hidden sm:block">
                <RegisterTable columns={columns} rows={hazards} sections={areaSections} fullText={full}
                               rowLink={(h) => `/hira/hazards/${h.id}`}
                               empty="No assessments match. Import GPS-HSF-612-001 or add an assessment." />
              </div>
              <Cards sections={areaSections(hazards)} to={(h) => `/hira/hazards/${h.id}`}
                     title={(h) => `${h.hazard} — ${h.activity}`}
                     meta={(h) => <RatingCell rating={h.residual} />} />
            </>
          )}
        </>
      )}
    </div>
  );
}

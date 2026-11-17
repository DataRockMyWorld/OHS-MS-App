import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { contextApi } from '@/features/context/api/contextApi';
import { useMatrix } from '@/features/context/hooks/useContext';
import RegisterTable, { FullText, TableHint, type Column, type Section } from '@/features/context/components/RegisterTable';
import { appColumns, byRef, refColumn } from '@/features/context/components/columns';
import { apiError, input, label, openBlob, primary, secondary, today } from '@/features/context/format';
import HiraMatrix from '../components/HiraMatrix';
import { useAddHiraReview, useAreas, useHazards, useHiraReviews, useHiraSummary } from '../hooks';
import { BAND_CELL, RATING_CELL, type Hazard } from '../types';

const score = (n: number | null) => n ?? '—';

const COLUMNS: Column<Hazard>[] = [
  { ...refColumn<Hazard>('/hira/hazards'), label: 'Entry ID', sort: (h) => h.ref },
  { key: 'source', label: 'Ref (source)', width: 92, sort: (h) => h.source_ref || null, render: (h) => h.source_ref || '—' },
  { key: 'activity', label: 'Location / Activity', width: 190, long: true, sort: (h) => h.activity || null, render: (h) => h.activity },
  { key: 'hazard', label: 'Hazard', width: 190, long: true, sort: (h) => h.hazard, render: (h) => h.hazard },
  { key: 'event', label: 'Hazardous Event / Exposure', width: 240, long: true, render: (h) => h.hazardous_event },
  { key: 'causes', label: 'Causes / Triggers', width: 220, long: true, render: (h) => h.causes },
  { key: 'consequences', label: 'Human Injury or Ill Health Consequences', width: 220, long: true, render: (h) => h.consequences },
  { key: 'ip', label: 'Initial Probability (1–5)', width: 92, sort: (h) => h.initial_probability, render: (h) => score(h.initial_probability) },
  { key: 'ie', label: 'Initial Effect (1–5)', width: 84, sort: (h) => h.initial_effect, render: (h) => score(h.initial_effect) },
  { key: 'initial', label: 'Initial Rating', width: 84, sort: (h) => h.initial?.score ?? null,
    cellClass: (h) => (h.initial ? RATING_CELL[h.initial.tone] : undefined),
    render: (h) => (h.initial ? <b className="tabular-nums">{h.initial.score}</b> : <span className="text-neutral-500">—</span>) },
  { key: 'preventive', label: 'Existing Preventive Controls', width: 240, long: true, render: (h) => h.preventive_controls },
  { key: 'protective', label: 'Existing Protective Controls', width: 220, long: true, render: (h) => h.protective_controls },
  { key: 'rp', label: 'Residual Probability (1–5)', width: 96, sort: (h) => h.residual_probability, render: (h) => score(h.residual_probability) },
  { key: 're', label: 'Residual Effect (1–5)', width: 88, sort: (h) => h.residual_effect, render: (h) => score(h.residual_effect) },
  { key: 'residual', label: 'Residual Rating', width: 88, sort: (h) => h.residual?.score ?? null,
    cellClass: (h) => (h.residual ? RATING_CELL[h.residual.tone] : undefined),
    render: (h) => (h.residual ? <b className="tabular-nums">{h.residual.score}</b> : <span className="text-neutral-500">—</span>) },
  { key: 'band', label: 'Risk Band', width: 104, sort: (h) => h.residual?.score ?? null,
    cellClass: (h) => (h.residual ? BAND_CELL[h.residual.tone] : undefined),
    render: (h) => h.residual?.label ?? <span className="text-neutral-500">Not scored</span> },
  { key: 'further', label: 'Further Controls / Action', width: 280, long: true, render: (h) => h.further_controls },
  { key: 'function', label: 'Responsible Function', width: 170, sort: (h) => h.responsible_function || null, render: (h) => h.responsible_function },
  { key: 'status', label: 'Review Status', width: 200, long: true, sort: (h) => h.review_status || null, render: (h) => h.review_status },
  { key: 'persons', label: 'Persons exposed', width: 170, app: true, long: true, render: (h) => h.persons_exposed || '—' },
  { key: 'verified', label: 'Controls verified', width: 120, app: true, sort: (h) => h.controls_verified_on,
    render: (h) => (h.controls_verified_on ? formatDate(h.controls_verified_on) : h.residual ? <span className="text-amber-800">Indicative</span> : '—') },
  { key: 'acceptance', label: 'Acceptance', width: 170, app: true, sort: (h) => h.acceptance || null,
    render: (h) => (h.acceptance ? h.acceptance_display : h.residual ? <span className="text-amber-800">No decision</span> : '—') },
  ...appColumns<Hazard>(),
];

/** Unsorted, rows sit under their assessment area in workbook order, like the sheets. */
function areaSections(rows: Hazard[]): Section<Hazard>[] {
  const order: string[] = [];
  for (const h of rows) if (!order.includes(h.assessment.id)) order.push(h.assessment.id);
  return order.map((id) => {
    const mine = rows.filter((h) => h.assessment.id === id).sort((a, b) => a.position - b.position || byRef(a, b));
    return { label: `OH&S ${mine[0].assessment.title.toUpperCase()}`, rows: mine };
  });
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
            className={cn('rounded-sm px-2.5 py-1 text-xs', on ? 'bg-accent text-white' : 'border border-divider bg-paper text-ink')}>
      {children}
    </button>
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

/** The GPS HIRA register (GPS-HSP-612): matrix, then the workbook as a sortable table. */
export default function HiraPage() {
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
  const [downloading, setDownloading] = useState(false);
  const a = summary?.attention;

  const download = async () => {
    setDownloading(true);
    try {
      openBlob(await contextApi.exportFile('hira'), `GPS_HIRA_${today()}.xlsx`, true);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Hazard identification and risk assessment</h1>
          <p className="text-sm text-neutral-600">
            GPS-HSP-612 · human injury and ill health only. {a ? `${a.hazards} hazards in ${areas.length} assessment areas.` : ''}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondary} onClick={download} disabled={downloading}>{downloading ? 'Preparing…' : 'Download Excel'}</button>
          {manager && <Link to="/context/import" className={secondary}>Import Excel</Link>}
          {manager && <Link to={`/hira/hazards/new${area ? `?assessment=${area}` : ''}`} className={primary}>Add hazard</Link>}
        </div>
      </div>

      <nav aria-label="HIRA" className="flex gap-x-5 border-b border-divider text-sm">
        {([['register', 'Register'], ['reviews', 'Six-monthly reviews']] as const).map(([k, text]) => (
          <button key={k} type="button" onClick={() => set('tab', k === 'register' ? '' : k)} aria-current={tab === k ? 'page' : undefined}
                  className={cn('-mb-px border-b-2 py-2', tab === k ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>
            {text}
          </button>
        ))}
      </nav>

      {tab === 'reviews' ? <Reviews manager={manager} /> : (
        <>
          {manager && a && (a.high_residual > 0 || a.unscored > 0 || a.awaiting_acceptance > 0 || a.hira_review_due) && (
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
              {([
                [a.high_residual, 'High residual risks: no uncontrolled work', () => set('band', 'high', { which: '' })],
                [a.unscored, 'entries not scored (unassessed)', () => set('unscored', '1')],
                [a.awaiting_acceptance, 'without an acceptance decision', () => set('acceptance', 'missing')],
                [a.hira_review_due ? '!' : 0, a.hira_review_next ? `Six-monthly review due ${formatDate(a.hira_review_next)}` : 'No six-monthly HIRA review recorded', () => set('tab', 'reviews')],
              ] as const).filter(([n]) => n).map(([n, text, go]) => (
                <li key={text}>
                  <button type="button" onClick={go}
                          className="flex w-full items-center gap-3 rounded border border-l-[3px] border-divider border-l-accent-400 bg-paper px-3 py-2 text-left text-sm text-ink hover:border-accent-400">
                    <span className="w-8 flex-none font-heading text-xl font-medium lining-nums tabular-nums text-accent-800">{n}</span>
                    <span>{text}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {matrix && summary && (
            <HiraMatrix matrix={matrix} counts={summary.heat[which]} unscored={summary.heat[which].unscored ?? 0}
                        which={which} onWhich={(w) => set('which', w === 'residual' ? '' : w)}
                        selected={params.get('cell')} onSelect={(cell) => set('cell', cell ?? '')} />
          )}

          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Assessment area">
            <Chip on={!area} onClick={() => set('assessment', '')}>All areas</Chip>
            {areas.map((ar) => (
              <Chip key={ar.id} on={area === ar.id} onClick={() => set('assessment', ar.id)}>
                {ar.title} <span className="opacity-70">· {ar.hazards ?? 0}</span>
              </Chip>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search ID, activity, hazard…" aria-label="Search the HIRA"
                   defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
            <select className={cn(input, 'w-auto')} value={params.get('band') ?? ''} onChange={(e) => set('band', e.target.value)}
                    aria-label={`${which === 'initial' ? 'Initial' : 'Residual'} band`}>
              <option value="">Any {which} band</option>
              {matrix?.bands.map((b) => <option key={b.code} value={b.code}>{b.label}</option>)}
            </select>
            <Chip on={params.get('unscored') === '1'} onClick={() => set('unscored', params.get('unscored') ? '' : '1')}>Not scored</Chip>
            <Chip on={params.get('acceptance') === 'missing'} onClick={() => set('acceptance', params.get('acceptance') ? '' : 'missing')}>No acceptance decision</Chip>
            <Chip on={params.get('unverified') === '1'} onClick={() => set('unverified', params.get('unverified') ? '' : '1')}>Controls not verified</Chip>
            <Chip on={params.get('incomplete') === '1'} onClick={() => set('incomplete', params.get('incomplete') ? '' : '1')}>Missing details</Chip>
            <Chip on={params.get('due') === '1'} onClick={() => set('due', params.get('due') ? '' : '1')}>Review due</Chip>
            <FullText on={full} set={set} />
          </div>
          <TableHint count={isLoading ? null : hazards.length} noun="hazards" />
          {!isLoading && (
            <RegisterTable columns={columns} rows={hazards} sections={areaSections} fullText={full}
                           rowLink={(h) => `/hira/hazards/${h.id}`}
                           empty="No hazards match. Import the GPS HIRA workbook or add a hazard." />
          )}
        </>
      )}
    </div>
  );
}

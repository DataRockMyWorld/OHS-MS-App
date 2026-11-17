import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, primary, secondary, toneClass } from '../format';
import { useMatrix, useRegister, useSaveMatrix, useSummary } from '../hooks/useContext';
import { AttentionStrip, RatingChip, RegisterTabs } from '../components/parts';
import RegisterTable, { FullText, TableHint, type Column, type Section } from '../components/RegisterTable';
import { appColumns, byRef, refColumn } from '../components/columns';
import {
  DECISION_LABELS, EFFECT_LABELS, OPP_PRIORITY_LABELS, PROBABILITY_LABELS, STATUS_LABELS, type MatrixData, type Risk,
} from '../types';

/** The 5 × 5 matrix: the band of each cell, as GPS set it (re-banding is for the HSE Manager). */
function Matrix({ manager }: { manager: boolean }) {
  const { data } = useMatrix();
  const save = useSaveMatrix();
  const [draft, setDraft] = useState<MatrixData['cells'] | null>(null);
  if (!data) return null;
  const cells = draft ?? data.cells;
  const bandOf = (p: number, e: number) => data.bands.find((b) => b.code === cells.find((c) => c.probability === p && c.effect === e)?.band);
  const cycle = (p: number, e: number) => {
    if (!draft) return;
    const codes = data.bands.map((b) => b.code);
    setDraft(draft.map((c) => c.probability === p && c.effect === e
      ? { ...c, band: codes[(codes.indexOf(c.band) + 1) % codes.length] } : c));
  };
  return (
    <details className="card p-4 sm:p-5 text-sm">
      <summary className="cursor-pointer font-semibold text-ink">Risk matrix (5 × 5)</summary>
      <p className="mt-2 text-xs text-neutral-600">
        The band comes from the cell, not from a score threshold. Seeded from the GPS HIRA Operations Rev02 matrix.
        {manager && ' Changing a cell re-rates every entry at once; the change is kept in the history.'}
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="text-xs">
          <thead>
            <tr><th className="p-1 text-left font-normal text-neutral-600">Effect ↓ / Probability →</th>
              {[1, 2, 3, 4, 5].map((p) => <th key={p} className="p-1 font-normal text-neutral-600">{p} {PROBABILITY_LABELS[p]}</th>)}</tr>
          </thead>
          <tbody>
            {[5, 4, 3, 2, 1].map((e) => (
              <tr key={e}>
                <th className="p-1 text-left font-normal text-neutral-600">{e} {EFFECT_LABELS[e]}</th>
                {[1, 2, 3, 4, 5].map((p) => {
                  const band = bandOf(p, e);
                  return (
                    <td key={p} className="p-0.5">
                      <button type="button" disabled={!draft} onClick={() => cycle(p, e)}
                              className={cn(toneClass(band?.tone), 'w-full justify-center py-1.5', draft && 'cursor-pointer ring-accent hover:ring-1')}>
                        {p * e} {band?.label}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="mt-3 space-y-1 text-xs">
        {data.bands.map((b) => <li key={b.code}><span className={toneClass(b.tone)}>{b.label}</span> {b.guidance}</li>)}
      </ul>
      {manager && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {draft ? (
            <>
              <span className="text-xs text-neutral-600">Click a cell to change its band.</span>
              <button type="button" className={primary} disabled={save.isPending}
                      onClick={() => save.mutate(draft, { onSuccess: () => setDraft(null) })}>Save matrix</button>
              <button type="button" className={secondary} onClick={() => setDraft(null)}>Cancel</button>
            </>
          ) : <button type="button" className={secondary} onClick={() => setDraft(data.cells)}>Change bands</button>}
          {save.error && <p role="alert" className="text-red-700">{apiError(save.error)}</p>}
        </div>
      )}
    </details>
  );
}

const SECTION_OF = (r: Risk) =>
  !r.source ? 'OTHER RISKS & OPPORTUNITIES' : r.source.kind === 'party' ? 'INTERESTED PARTIES'
    : r.source.scope === 'internal' ? 'INTERNAL ISSUES' : 'EXTERNAL ISSUES';
const SECTION_ORDER = ['INTERNAL ISSUES', 'EXTERNAL ISSUES', 'INTERESTED PARTIES', 'OTHER RISKS & OPPORTUNITIES'];

/** As the workbook: one sheet per source, here one section each. */
function riskSections(rows: Risk[]): Section<Risk>[] {
  return SECTION_ORDER.map((label) => ({ label, rows: rows.filter((r) => SECTION_OF(r) === label).sort(byRef) }))
    .filter((g) => g.rows.length);
}

const score = (n: number | null) => n ?? '—';

/** The 610 columns, in workbook order, then the app's; Q1–Q4 are for the chosen year. */
function riskColumns(year: number): Column<Risk>[] {
  const quarter = (q: number): Column<Risk> => ({
    key: `q${q}`, label: `Q${q} ${year}`, width: 104,
    sort: (r) => r.quarters.find((x) => x.year === year && x.quarter === q)?.rating ?? null,
    render: (r) => {
      const review = r.quarters.find((x) => x.year === year && x.quarter === q);
      return review ? <span title={review.evidence}>{review.rating_display}</span> : <span className="text-neutral-400">—</span>;
    },
  });
  return [
    refColumn<Risk>('/context/risks'),
    { key: 'source', label: 'Issue / interested party', width: 240, long: true, sort: (r) => r.source?.label ?? null,
      render: (r) => r.source?.label ?? <span className="text-neutral-400">No source</span> },
    { key: 'risk', label: 'Risks', width: 260, long: true, sort: (r) => r.risk || null, render: (r) => r.risk },
    { key: 'p', label: 'Probability', width: 84, sort: (r) => r.probability, render: (r) => score(r.probability) },
    { key: 'e', label: 'Likely effect', width: 84, sort: (r) => r.effect, render: (r) => score(r.effect) },
    { key: 'rating', label: 'Risk rating', width: 118, sort: (r) => r.rating?.score ?? null, render: (r) => (r.risk ? <RatingChip rating={r.rating} /> : '—') },
    { key: 'risk_actions', label: 'Actions to address risks', width: 300, long: true, render: (r) => r.risk_actions },
    { key: 'pp', label: 'Probability (predicted)', width: 92, sort: (r) => r.predicted_probability, render: (r) => score(r.predicted_probability) },
    { key: 'pe', label: 'Likely effect (predicted)', width: 92, sort: (r) => r.predicted_effect, render: (r) => score(r.predicted_effect) },
    { key: 'predicted', label: 'Predicted rating', width: 118, sort: (r) => r.predicted?.score ?? null, render: (r) => (r.predicted ? <RatingChip rating={r.predicted} /> : '—') },
    { key: 'opportunity', label: 'Opportunities', width: 260, long: true, sort: (r) => r.opportunity || null, render: (r) => r.opportunity },
    { key: 'opp_actions', label: 'Actions to achieve opportunities', width: 300, long: true, render: (r) => r.opportunity_actions },
    { key: 'responsibility', label: 'Responsibility', width: 190, sort: (r) => responsible(r) || null, render: (r) => responsible(r) || '—' },
    { key: 'last_reviewed', label: 'Date last reviewed', width: 108, sort: (r) => r.last_reviewed, render: (r) => (r.last_reviewed ? formatDate(r.last_reviewed) : '—') },
    { key: 'comments', label: 'Comments', width: 240, long: true, render: (r) => r.comments },
    { key: 'kpc', label: 'Key performance criteria', width: 240, long: true, render: (r) => r.performance_criteria },
    { key: 'expected', label: 'Expected results', width: 240, long: true, render: (r) => r.expected_results },
    quarter(1), quarter(2), quarter(3), quarter(4),
    { key: 'evidence', label: 'Referenced evidence of review', width: 200, long: true, render: (r) => r.evidence_reference },
    { key: 'ineffective', label: 'Required action for ineffectiveness', width: 220, long: true, render: (r) => r.ineffectiveness_action },
    { key: 'opp_priority', label: 'Opportunity priority', width: 104, app: true, sort: (r) => ({ high: 1, medium: 2, low: 3 })[r.opportunity_priority as string] ?? null,
      render: (r) => (r.opportunity_priority ? OPP_PRIORITY_LABELS[r.opportunity_priority] : '—') },
    { key: 'decision', label: 'Decision', width: 96, app: true, sort: (r) => r.opportunity_decision || null,
      render: (r) => (r.opportunity_decision ? DECISION_LABELS[r.opportunity_decision] : '—') },
    { key: 'status', label: 'Status', width: 84, app: true, sort: (r) => r.status_display, render: (r) => r.status_display },
    { key: 'residual', label: 'Verified residual', width: 118, app: true, sort: (r) => r.residual?.score ?? null,
      render: (r) => (r.residual ? <RatingChip rating={r.residual} /> : '—') },
    ...appColumns<Risk>(),
  ];
}

function responsible(r: Risk): string {
  return [r.lead_department && `${r.lead_department.name} (Lead)`, ...r.supporting_departments.map((d) => d.name),
    r.responsibility_note].filter(Boolean).join('; ');
}

/** Risks and opportunities on issues and interested parties (GPS-OHS-610-001, clause 6.1). */
export default function RisksPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const [params, setParams] = useSearchParams();
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const query = Object.fromEntries(['source', 'band', 'status', 'q', 'incomplete', 'due', 'quarter_due'].map((k) => [k, params.get(k) ?? undefined]));
  const { data = [], isLoading } = useRegister('risks', query);
  const { data: matrix } = useMatrix();
  const { data: summary } = useSummary();
  const thisYear = new Date().getFullYear();
  const year = Number(params.get('year')) || thisYear;
  const full = params.get('full') === '1';
  const columns = useMemo(() => riskColumns(year), [year]);

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Risks & opportunities</h1>
          <p className="text-sm text-neutral-600">GPS-HSP-610 · system risks and opportunities from issues and interested parties. Task hazards stay in the HIRA.</p>
        </div>
        {manager && <Link to="/context/risks/new" className={primary}>Add entry</Link>}
      </div>
      <RegisterTabs />
      {manager && <AttentionStrip summary={summary} />}
      <Matrix manager={manager} />

      <div className="flex flex-wrap items-center gap-2">
        <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search ref, risk or opportunity" aria-label="Search"
               defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
        <select className={cn(input, 'w-auto')} value={params.get('source') ?? ''} onChange={(e) => set('source', e.target.value)} aria-label="Source">
          <option value="">All sources</option><option value="internal">Internal issues</option>
          <option value="external">External issues</option><option value="party">Interested parties</option><option value="other">Other</option>
        </select>
        <select className={cn(input, 'w-auto')} value={params.get('band') ?? ''} onChange={(e) => set('band', e.target.value)} aria-label="Current band">
          <option value="">Any rating</option>
          {matrix?.bands.map((b) => <option key={b.code} value={b.code}>{b.label}</option>)}
        </select>
        <select className={cn(input, 'w-auto')} value={params.get('status') ?? ''} onChange={(e) => set('status', e.target.value)} aria-label="Status">
          <option value="">Any status</option>
          {Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {([['quarter_due', 'Quarterly review due'], ['incomplete', 'Missing details'], ['due', 'Review due']] as const).map(([k, text]) => (
          <button key={k} type="button" aria-pressed={params.get(k) === '1'} onClick={() => set(k, params.get(k) ? '' : '1')}
                  className={cn('rounded-sm px-2.5 py-1 text-xs', params.get(k) === '1' ? 'bg-accent text-white' : 'border border-divider bg-paper text-ink')}>
            {text}
          </button>
        ))}
        <select className={cn(input, 'w-auto')} value={year} onChange={(e) => set('year', e.target.value === String(thisYear) ? '' : e.target.value)}
                aria-label="Year for the Q1–Q4 columns">
          {[thisYear, thisYear - 1, thisYear - 2].map((y) => <option key={y} value={y}>Q1–Q4 {y}</option>)}
        </select>
        <FullText on={full} set={set} />
      </div>

      <TableHint count={isLoading ? null : data.length} noun="entries" />
      {!isLoading && (
        <RegisterTable columns={columns} rows={data} sections={riskSections} fullText={full}
                       rowLink={(r) => `/context/risks/${r.id}`} empty="No entries match. Import GPS-OHS-610-001 or add an entry." />
      )}
    </div>
  );
}

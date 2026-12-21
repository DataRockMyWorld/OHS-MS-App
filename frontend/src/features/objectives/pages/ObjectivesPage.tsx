import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import RegisterTable, { type Column, type Section } from '@/features/context/components/RegisterTable';
import { RegisterTabs, RegisterToolbar } from '@/features/context/components/RegisterPage';
import { Cards } from '@/features/context/pages/ContextPage';
import { apiError, input, matches, openBlob, primary, secondary, today } from '@/features/context/format';
import { objectivesApi } from '../api';
import { Badge } from '../components/parts';
import YearPanel from '../components/YearPanel';
import { ASSESSMENT_FILL, RESULT_FILL, STEP_FILL, scoreFill, scoreTitle } from '../format';
import { useCreateYear, useObjectives, useYears } from '../hooks';
import { RESULT_LABELS, figure, periodLabel, type Indicator, type Objective, type Quarter, type Step } from '../types';

const dash = <span className="text-neutral-400">—</span>;
const text = (v: string) => (v ? <span className="whitespace-pre-line">{v}</span> : dash);
const num = (o: Objective) => (
  <Link to={`/objectives/${o.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">{o.scored_quarterly ? o.number : String(o.number).padStart(2, '0')}</Link>
);
const actions = (o: Objective) => o.steps.map((s) => `${s.number}. ${s.action}`).join('\n') || o.programme;
const weight = (o: Objective) => (o.weight === null ? dash : `${o.weight}%`);

const quarterCol = (q: Quarter): Column<Objective> => ({
  key: `q${q}`, label: `Q${q}`, width: 52, sort: (o) => o.scores[q]?.score ?? null, cellClass: (o) => scoreFill(o.scores[q]),
  render: (o) => <span title={scoreTitle(o.scores[q])} className="font-semibold tabular-nums">{o.scores[q]?.score ?? '—'}</span>,
});

/** The 2027 register's columns, in workbook order. Q1–Q4 only where the year is scored by quarter. */
const REGISTER: Column<Objective>[] = [
  { key: 'no', label: 'Sr No', width: 60, sort: (o) => o.number, render: num },
  { key: 'title', label: 'Description of objectives', width: 280, long: true, sort: (o) => o.title, render: (o) => <b className="font-medium">{o.title}</b> },
  { key: 'present', label: 'Present status', width: 200, long: true, render: (o) => text(o.present_status) },
  { key: 'target', label: 'Set target', width: 230, long: true, render: (o) => text(o.target) },
  { key: 'time', label: 'Time frame', width: 130, render: (o) => text(o.time_frame) },
  { key: 'derived', label: 'Derived from', width: 190, long: true, render: (o) => text(o.derived_from) },
  { key: 'legal', label: 'Legal & other objectives', width: 190, long: true, render: (o) => text(o.legal_refs) },
  { key: 'action', label: 'Action', width: 340, long: true, render: (o) => text(actions(o)) },
  { key: 'resp', label: 'Responsibility', width: 160, sort: (o) => o.responsibility || null, render: (o) => text(o.responsibility) },
  { key: 'budget', label: 'Budget', width: 130, long: true, render: (o) => text(o.budget) },
  { key: 'remark', label: 'Remark', width: 200, long: true, render: (o) => text(o.remark) },
  { key: 'criteria', label: 'Key performance criteria', width: 200, long: true, render: (o) => text(o.criteria) },
  { key: 'expected', label: 'Expected results', width: 200, long: true, render: (o) => text(o.expected_results) },
  { key: 'weight', label: 'Weight', width: 76, sort: (o) => o.weight, render: weight },
  ...(['1', '2', '3', '4'] as Quarter[]).map(quarterCol),
  { key: 'overall', label: 'Overall target', width: 160, long: true, render: (o) => text(o.overall_target) },
  { key: 'evidence', label: 'Referenced documented evidence of review', width: 220, long: true, render: (o) => text(o.evidence_reference) },
  { key: 'result', label: 'Result', width: 180, long: true, render: (o) => text(o.result) },
];

const REVIEW: Column<Objective>[] = [
  { key: 'no', label: 'ID', width: 60, sort: (o) => o.number, render: num },
  { key: 'title', label: 'Objective', width: 240, sort: (o) => o.short_title || o.title, render: (o) => <b className="font-medium">{o.short_title || o.title}</b> },
  { key: 'weight', label: 'Weight', width: 76, sort: (o) => o.weight, render: weight },
  { key: 'assessment', label: 'Target assessment', width: 150, sort: (o) => o.assessment_display || null, cellClass: (o) => ASSESSMENT_FILL[o.assessment],
    render: (o) => o.assessment_display || dash },
  { key: 'evaluation', label: 'Management evaluation', width: 360, long: true, render: (o) => text(o.evaluation) },
  { key: 'retrieve', label: 'Evidence to retrieve', width: 240, long: true, render: (o) => text(o.evidence_to_retrieve) },
  { key: 'owner', label: 'Owner', width: 170, sort: (o) => o.review_owner || null, render: (o) => text(o.review_owner) },
];

type IndicatorRow = Indicator & { parent: Objective };
const INDICATORS: Column<IndicatorRow>[] = [
  { key: 'no', label: 'ID', width: 60, sort: (i) => i.parent.number, render: (i) => num(i.parent) },
  { key: 'name', label: 'Indicator', width: 260, sort: (i) => i.name, render: (i) => <b className="font-medium">{i.name}</b> },
  { key: 'target', label: 'Target', width: 84, sort: (i) => i.target, render: (i) => figure(i.target, i.unit) },
  { key: 'actual', label: 'Actual', width: 84, sort: (i) => i.actual?.value ?? null, 
    render: (i) => <span title={i.actual ? `${periodLabel(i.actual.period)}, as of ${formatDate(i.actual.as_of)}` : undefined}>{figure(i.actual?.value, i.unit)}</span> },
  { key: 'unit', label: 'Unit', width: 84, sort: (i) => i.unit_display, render: (i) => i.unit_display },
  { key: 'rule', label: 'Rule', width: 56, render: (i) => (i.target === null ? dash : i.rule) },
  { key: 'result', label: 'Assessment', width: 160, sort: (i) => i.result_display, cellClass: (i) => RESULT_FILL[i.result],
    render: (i) => <span title={i.override ? `Set by HSE: ${i.override_reason}` : undefined}>{i.result_display}{i.override && ' *'}</span> },
  { key: 'period', label: 'Period', width: 120, render: (i) => text(i.period_note) },
  { key: 'source', label: 'Evidence source', width: 180, long: true, render: (i) => text(i.evidence_source) },
  { key: 'notes', label: 'Notes', width: 300, long: true, render: (i) => text(i.notes) },
];

type StepRow = Step & { parent: Objective };
const STEPS: Column<StepRow>[] = [
  { key: 'no', label: 'ID', width: 60, sort: (s) => s.parent.number, render: (s) => num(s.parent) },
  { key: 'action', label: 'Activity', width: 380, long: true, sort: (s) => s.action, render: (s) => <>{s.number}. {s.action}</> },
  { key: 'timing', label: 'Original timing', width: 120, sort: (s) => s.timing || null, 
    render: (s) => <>{text(s.timing)}{s.overdue && <span className="block text-xs font-semibold text-red-700">Overdue since {formatDate(s.due_date!)}</span>}</> },
  { key: 'status', label: 'Implementation status', width: 150, sort: (s) => s.status_display, cellClass: (s) => STEP_FILL[s.status], render: (s) => s.status_display },
  { key: 'progress', label: 'Reported progress / effectiveness evidence', width: 280, long: true, render: (s) => text(s.progress) },
  { key: 'evidence', label: 'Evidence to retrieve', width: 220, long: true, render: (s) => text(s.evidence) },
];

function byObjective<T extends { parent: Objective }>(rows: T[]): Section<T>[] {
  const parents = [...new Map(rows.map((r) => [r.parent.id, r.parent])).values()];
  return parents.map((p) => ({ label: `${p.number} · ${p.short_title || p.title}`, rows: rows.filter((r) => r.parent.id === p.id) }));
}

/** Filters that arrive from the Overview: shown as removable chips. */
const LINKED = { due: (v: string) => (v === 'score' ? 'Score due' : 'Figure due'), overdue: () => 'Overdue' };
const TABS = [['register', 'Register'], ['indicators', 'Indicators'], ['programme', 'Programme'], ['review', 'Year review']] as const;

/** The yearly OHS objectives, targets and programmes register (GPS-HSF-620). */
export default function ObjectivesPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const [params, setParams] = useSearchParams();
  const { data: years, isLoading: loadingYears } = useYears();
  const thisYear = new Date().getFullYear();
  const wanted = Number(params.get('year'));
  const year = years?.find((y) => y.year === wanted) ?? years?.find((y) => y.year === thisYear) ?? years?.[0];
  const { data: rows = [], isLoading } = useObjectives(year?.year, !!year);
  const createYear = useCreateYear();
  const [download, setDownload] = useState<{ busy: boolean; error: boolean }>({ busy: false, error: false });

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const go = (y: number, tab = 'register') => setParams({ year: String(y), ...(tab !== 'register' && { tab }) }, { replace: true });

  const tab = params.get('tab') ?? 'register';
  const full = params.get('full') === '1';
  const q = params.get('q') ?? '';
  const due = params.get('due');
  const result = params.get('result');
  const overdue = params.get('overdue') === '1';
  const ended = useMemo(() => (year?.status === 'approved' && year.scored_quarterly ? year.ended_quarters : []), [year]);
  const lastEnded = ended[ended.length - 1];

  const register = useMemo(() => rows.filter((o) => matches(q, [o.ref, o.title, o.short_title, o.target, o.responsibility]))
    .filter((o) => due !== 'score' || ended.some((q) => !o.scores[String(q) as Quarter])), [rows, q, due, ended]);
  const indicators = useMemo(() => {
    const start = lastEnded && year ? `${year.year}-${String(3 * lastEnded - 2).padStart(2, '0')}-01` : null;
    return rows.flatMap((parent) => parent.indicators.map((i) => ({ ...i, parent })))
      .filter((i) => matches(q, [i.name, i.parent.title, i.parent.short_title, i.notes]))
      .filter((i) => !result || i.result === result)
      .filter((i) => due !== 'figure' || (start && i.target !== null && !i.reference_label && (!i.actual || i.actual.as_of < start)));
  }, [rows, q, result, due, lastEnded, year]);
  const steps = useMemo(() => rows.flatMap((parent) => parent.steps.map((s) => ({ ...s, parent })))
    .filter((s) => matches(q, [s.action, s.responsible, s.progress, s.parent.title, s.parent.short_title]))
    .filter((s) => !overdue || s.overdue), [rows, q, overdue]);

  const exportYear = async () => {
    if (!year) return;
    setDownload({ busy: true, error: false });
    try {
      openBlob(await objectivesApi.exportYear(year.year), `GPS-HSF-620_Objectives_${year.year}_${today()}.xlsx`, true);
      setDownload({ busy: false, error: false });
    } catch {
      setDownload({ busy: false, error: true });
    }
  };
  const nextYear = years?.length ? Math.max(...years.map((y) => y.year)) + 1 : thisYear;
  const startYear = () => {
    if (window.confirm(`Start an empty ${nextYear} objectives register?`)) createYear.mutate(nextYear, { onSuccess: (y) => go(y.year) });
  };
  const empty = q || due || result || overdue ? 'Nothing here matches.' : 'Nothing in this year yet.';

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <h1 className="font-heading text-[26px] font-medium text-ink">Objectives, targets and programmes</h1>
            {year && years && (
              <div className="inline-flex overflow-hidden rounded-md border border-divider bg-paper text-sm" role="group" aria-label="Year">
                {[...years].sort((x, y) => x.year - y.year).map((y) => (
                  <button key={y.id} type="button" aria-pressed={y.id === year.id} onClick={() => go(y.year, tab)}
                          className={cn('px-3 py-1.5 lining-nums tabular-nums', y.id === year.id ? 'bg-accent text-white' : 'text-ink hover:bg-ink/[0.05]')}>{y.year}</button>
                ))}
              </div>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {manager && <Link to="/context/import" className={secondary}>Import / export</Link>}
            {manager && year && year.status !== 'closed' && <Link to={`/objectives/new?year=${year.year}`} className={primary}>Add objective</Link>}
          </div>
        </div>
        {year && (
          <>
            <RegisterTabs name="Register sheets" tab={tab} onTab={(t) => go(year.year, t)} tabs={TABS.map(([key, text]) => ({
              key, label: text,
              count: isLoading ? undefined : { register: rows.length, indicators: rows.reduce((n, o) => n + o.indicators.length, 0),
                programme: rows.reduce((n, o) => n + o.steps.length, 0) }[key as string],
            }))} />
            <YearPanel key={year.id} year={year} manager={manager} extra={(
              <>
                <button type="button" className="link" onClick={exportYear} disabled={download.busy}>{download.busy ? 'Preparing…' : `Download ${year.year} workbook`}</button>
                {manager && <button type="button" className="link" onClick={startYear} disabled={createYear.isPending}>Start {nextYear}</button>}
              </>
            )} />
          </>
        )}
      </div>
      {createYear.error && <p role="alert" className="text-sm text-red-700">{apiError(createYear.error)}</p>}
      {download.error && <p role="alert" className="text-sm text-red-700">The workbook could not be prepared. Please try again.</p>}
      {loadingYears && <p className="text-sm text-neutral-600">Loading…</p>}
      {years?.length === 0 && (
        <div className="card space-y-3 p-4 text-sm text-neutral-600 sm:p-5">
          <p>No objectives register yet.{manager && ' Import the GPS objectives workbook, or start an empty year.'}</p>
          {manager && <button type="button" className={secondary} onClick={startYear} disabled={createYear.isPending}>Start {nextYear}</button>}
        </div>
      )}

      {year && (
        <>
          <RegisterToolbar key={`${year.id}${tab}`} params={params} set={set} placeholder="Search objectives…" linked={LINKED}>
            {tab === 'indicators' && (
              <select className={cn(input, 'w-auto')} value={result ?? ''} onChange={(e) => set('result', e.target.value)} aria-label="Assessment">
                <option value="">Any assessment</option>
                {Object.entries(RESULT_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
              </select>
            )}
          </RegisterToolbar>
          {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
            <>
              <div className="hidden sm:block">
                {tab === 'register' && <RegisterTable columns={year.scored_quarterly ? REGISTER : REGISTER.filter((c) => !/^q\d$/.test(c.key))} rows={register}
                                                      fullText={full} rowLink={(o) => `/objectives/${o.id}`} empty={empty} />}
                {tab === 'indicators' && <RegisterTable columns={INDICATORS} rows={indicators} sections={byObjective} fullText={full}
                                                        rowLink={(i) => `/objectives/${i.objective}`} empty={empty} />}
                {tab === 'programme' && <RegisterTable columns={STEPS} rows={steps} sections={byObjective} fullText={full}
                                                       rowLink={(s) => `/objectives/${s.objective}`} empty={empty} />}
                {tab === 'review' && <RegisterTable columns={REVIEW} rows={register} fullText={full} rowLink={(o) => `/objectives/${o.id}`} empty={empty} />}
              </div>
              {(tab === 'register' || tab === 'review') && (
                <Cards sections={[{ label: `${year.year} objectives`, rows: register }]} to={(o) => `/objectives/${o.id}`} title={(o) => o.short_title || o.title}
                       meta={(o) => (o.assessment_display ? <Badge fill={ASSESSMENT_FILL[o.assessment]}>{o.assessment_display}</Badge>
                         : <span className="text-xs text-neutral-600">{o.weight !== null && `Weight ${o.weight}%`}</span>)} />
              )}
              {tab === 'indicators' && (
                <Cards sections={byObjective(indicators.map((i) => ({ ...i, ref: `${figure(i.actual?.value, i.unit)} of ${figure(i.target, i.unit)}` })))}
                       to={(i) => `/objectives/${i.objective}`} title={(i) => i.name} meta={(i) => <Badge fill={RESULT_FILL[i.result]}>{i.result_display}</Badge>} />
              )}
              {tab === 'programme' && (
                <Cards sections={byObjective(steps.map((s) => ({ ...s, ref: `Step ${s.number}` })))} to={(s) => `/objectives/${s.objective}`} title={(s) => s.action}
                       meta={(s) => <Badge fill={STEP_FILL[s.status]}>{s.overdue ? 'Overdue' : s.status_display}</Badge>} />
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}

import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import RegisterTable, { FullText, TableHint, type Column, type Section } from '@/features/context/components/RegisterTable';
import { apiError, openBlob, primary, secondary, today } from '@/features/context/format';
import { objectivesApi } from '../api';
import { Chip } from '../components/parts';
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
  { key: 'next', label: 'What happens next', width: 240, long: true, app: true, render: (o) => text(o.follow_up) },
  { key: 'successor', label: 'Continued by', width: 170, app: true, render: (o) => (o.successor ? `${o.successor.ref} ${o.successor.title}` : dash) },
];

type IndicatorRow = Indicator & { parent: Objective };
const INDICATORS: Column<IndicatorRow>[] = [
  { key: 'no', label: 'ID', width: 60, sort: (i) => i.parent.number, render: (i) => num(i.parent) },
  { key: 'name', label: 'Indicator', width: 260, sort: (i) => i.name, render: (i) => <b className="font-medium">{i.name}</b> },
  { key: 'target', label: 'Target', width: 84, sort: (i) => i.target, render: (i) => figure(i.target, i.unit) },
  { key: 'actual', label: 'Actual', width: 84, sort: (i) => i.actual?.value ?? null, render: (i) => figure(i.actual?.value, i.unit) },
  { key: 'unit', label: 'Unit', width: 84, sort: (i) => i.unit_display, render: (i) => i.unit_display },
  { key: 'rule', label: 'Rule', width: 56, render: (i) => (i.target === null ? dash : i.rule) },
  { key: 'result', label: 'Assessment', width: 160, sort: (i) => i.result_display, cellClass: (i) => RESULT_FILL[i.result],
    render: (i) => <span title={i.override ? `Set by HSE: ${i.override_reason}` : undefined}>{i.result_display}{i.override && ' *'}</span> },
  { key: 'period', label: 'Period', width: 120, render: (i) => text(i.period_note) },
  { key: 'source', label: 'Evidence source', width: 180, long: true, render: (i) => text(i.evidence_source) },
  { key: 'notes', label: 'Notes', width: 300, long: true, render: (i) => text(i.notes) },
  { key: 'asof', label: 'Actual as of', width: 130, app: true, sort: (i) => i.actual?.as_of ?? null,
    render: (i) => (i.actual ? `${formatDate(i.actual.as_of)} (${periodLabel(i.actual.period)})` : dash) },
  { key: 'from', label: 'Figure from', width: 150, app: true, sort: (i) => i.source, render: (i) => (i.source === 'pi_accepted' ? 'PI tracker' : 'Entered') },
];

type StepRow = Step & { parent: Objective };
const STEPS: Column<StepRow>[] = [
  { key: 'no', label: 'ID', width: 60, sort: (s) => s.parent.number, render: (s) => num(s.parent) },
  { key: 'action', label: 'Activity', width: 380, long: true, sort: (s) => s.action, render: (s) => <>{s.number}. {s.action}</> },
  { key: 'timing', label: 'Original timing', width: 120, sort: (s) => s.timing || null, render: (s) => text(s.timing) },
  { key: 'status', label: 'Implementation status', width: 150, sort: (s) => s.status_display, cellClass: (s) => STEP_FILL[s.status], render: (s) => s.status_display },
  { key: 'progress', label: 'Reported progress / effectiveness evidence', width: 280, long: true, render: (s) => text(s.progress) },
  { key: 'evidence', label: 'Evidence to retrieve', width: 220, long: true, render: (s) => text(s.evidence) },
  { key: 'due', label: 'Due date', width: 110, app: true, sort: (s) => s.due_date,
    render: (s) => (s.due_date ? <span className={cn(s.overdue && 'font-semibold text-red-700')}>{formatDate(s.due_date)}{s.overdue && ' overdue'}</span> : dash) },
  { key: 'resp', label: 'Responsible', width: 160, app: true, sort: (s) => s.responsible || null, render: (s) => text(s.responsible) },
];

function byObjective<T extends { parent: Objective }>(rows: T[]): Section<T>[] {
  const parents = [...new Map(rows.map((r) => [r.parent.id, r.parent])).values()];
  return parents.map((p) => ({ label: `${p.number} · ${p.short_title || p.title}`, rows: rows.filter((r) => r.parent.id === p.id) }));
}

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
  const due = params.get('due');
  const result = params.get('result');
  const overdue = params.get('overdue') === '1';
  const ended = useMemo(() => (year?.status === 'approved' && year.scored_quarterly ? year.ended_quarters : []), [year]);
  const lastEnded = ended[ended.length - 1];

  const register = useMemo(() => rows.filter((o) => due !== 'score' || ended.some((q) => !o.scores[String(q) as Quarter])), [rows, due, ended]);
  const indicators = useMemo(() => {
    const start = lastEnded && year ? `${year.year}-${String(3 * lastEnded - 2).padStart(2, '0')}-01` : null;
    return rows.flatMap((parent) => parent.indicators.map((i) => ({ ...i, parent })))
      .filter((i) => !result || i.result === result)
      .filter((i) => due !== 'figure' || (start && i.target !== null && !i.reference_label && (!i.actual || i.actual.as_of < start)));
  }, [rows, result, due, lastEnded, year]);
  const steps = useMemo(() => rows.flatMap((parent) => parent.steps.map((s) => ({ ...s, parent }))).filter((s) => !overdue || s.overdue), [rows, overdue]);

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
  const start = (
    <button type="button" className={secondary} disabled={createYear.isPending}
            onClick={() => { if (window.confirm(`Start an empty ${nextYear} objectives register?`)) createYear.mutate(nextYear, { onSuccess: (y) => go(y.year) }); }}>
      Start {nextYear}
    </button>
  );

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Objectives, targets and programmes</h1>
          <p className="text-sm text-neutral-600">GPS-HSF-620 · ISO 45001 6.2</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {year && <button type="button" className={secondary} onClick={exportYear} disabled={download.busy}>{download.busy ? 'Preparing…' : 'Download Excel'}</button>}
          {manager && <Link to="/context/import" className={secondary}>Import Excel</Link>}
          {manager && start}
          {manager && year && year.status !== 'closed' && <Link to={`/objectives/new?year=${year.year}`} className={primary}>Add objective</Link>}
        </div>
      </div>
      {createYear.error && <p role="alert" className="text-sm text-red-700">{apiError(createYear.error)}</p>}
      {download.error && <p role="alert" className="text-sm text-red-700">The workbook could not be prepared. Please try again.</p>}

      {loadingYears && <p className="text-sm text-neutral-600">Loading…</p>}
      {years?.length === 0 && (
        <p className="card p-4 text-sm text-neutral-600 sm:p-5">No objectives register yet.{manager && ' Import the GPS objectives workbook, or start an empty year.'}</p>
      )}

      {year && years && (
        <>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Year">
            {[...years].sort((a, b) => a.year - b.year).map((y) => (
              <button key={y.id} type="button" aria-pressed={y.id === year.id} onClick={() => go(y.year, tab)}
                      className={cn('rounded-md border px-4 py-1.5 text-sm font-medium tabular-nums', y.id === year.id ? 'border-accent bg-accent text-white' : 'border-divider bg-paper text-ink hover:border-accent-400')}>
                {y.year} <span className="font-normal opacity-80">{y.status_display}</span>
              </button>
            ))}
          </div>

          <YearPanel key={year.id} year={year} manager={manager} />

          <nav aria-label="Register sheets" className="flex gap-x-5 overflow-x-auto border-b border-divider text-sm">
            {TABS.map(([k, t]) => (
              <button key={k} type="button" onClick={() => go(year.year, k)} aria-current={tab === k ? 'page' : undefined}
                      className={cn('-mb-px whitespace-nowrap border-b-2 py-2', tab === k ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>{t}</button>
            ))}
          </nav>

          <div className="flex flex-wrap items-center gap-2">
            {tab === 'register' && (ended.length > 0 || due === 'score') && <Chip on={due === 'score'} onClick={() => set('due', due ? '' : 'score')}>Score due</Chip>}
            {tab === 'indicators' && (Object.keys(RESULT_LABELS) as (keyof typeof RESULT_LABELS)[]).map((k) => (
              <Chip key={k} on={result === k} onClick={() => set('result', result === k ? '' : k)}>{RESULT_LABELS[k]}</Chip>
            ))}
            {tab === 'indicators' && (lastEnded || due === 'figure') && <Chip on={due === 'figure'} onClick={() => set('due', due ? '' : 'figure')}>{lastEnded ? `Q${lastEnded} figure due` : 'Figure due'}</Chip>}
            {tab === 'programme' && <Chip on={overdue} onClick={() => set('overdue', overdue ? '' : '1')}>Overdue</Chip>}
            <FullText on={full} set={set} />
          </div>

          {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
            <>
              {tab === 'register' && <>
                <TableHint count={register.length} noun="objectives" />
                <RegisterTable columns={year.scored_quarterly ? REGISTER : REGISTER.filter((c) => !/^q\d$/.test(c.key))} rows={register} fullText={full}
                               rowLink={(o) => `/objectives/${o.id}`} empty={due ? 'Every ended quarter is scored.' : 'No objectives in this year yet.'} />
              </>}
              {tab === 'indicators' && <>
                <TableHint count={indicators.length} noun="indicators (* set by HSE, not calculated)" />
                <RegisterTable columns={INDICATORS} rows={indicators} sections={byObjective} fullText={full} rowLink={(i) => `/objectives/${i.objective}`} empty="No indicators match." />
              </>}
              {tab === 'programme' && <>
                <TableHint count={steps.length} noun="activities" />
                <RegisterTable columns={STEPS} rows={steps} sections={byObjective} fullText={full} rowLink={(s) => `/objectives/${s.objective}`} empty={overdue ? 'Nothing is overdue.' : 'No activities listed.'} />
              </>}
              {tab === 'review' && <>
                <TableHint count={rows.length} noun="objectives" />
                <RegisterTable columns={REVIEW} rows={rows} fullText={full} rowLink={(o) => `/objectives/${o.id}`} empty="No objectives in this year yet." />
              </>}
            </>
          )}
        </>
      )}
    </div>
  );
}

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronLeftIcon, ChevronRightIcon } from '@heroicons/react/24/outline';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability, type Capability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { useOverview } from '../hooks/useDashboard';
import type { AttentionItem, GlanceRow, ReportStatus } from '../types/dashboard.types';

function thisMonth(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

function shiftMonth(month: string, by: number): string {
  const [y, m] = month.split('-').map(Number);
  const d = new Date(y, m - 1 + by, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

function monthLabel(month: string, style: 'long' | 'short' = 'long'): string {
  return new Date(`${month}-01T00:00:00`).toLocaleDateString('en-GB', { month: style, year: 'numeric' });
}

const EDGE: Record<AttentionItem['tone'], string> = {
  review: 'border-l-accent',
  due: 'border-l-accent-400',
  watch: 'border-l-accent-300',
};

function AttentionRow({ item }: { item: AttentionItem }) {
  return (
    <Link
      to={item.to}
      className={cn(
        'flex items-center gap-4 rounded border border-l-[3px] border-divider bg-paper px-4 py-3.5 text-sm text-ink',
        'transition-colors hover:border-accent-400',
        EDGE[item.tone],
      )}
    >
      <span className="w-[34px] flex-none font-heading text-[28px] font-medium leading-none tabular-nums lining-nums text-accent-800">
        {item.count}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block">{item.label}</span>
        <span className="block text-xs text-neutral-600">{item.detail}</span>
      </span>
      <span className="hidden whitespace-nowrap text-xs text-accent-700 sm:inline">{item.cta} →</span>
    </Link>
  );
}

/** A figure as GPS reads it: missing inputs say so and are never shown as zero. */
function GlanceValue({ row }: { row: GlanceRow }) {
  if (row.unit === 'not_applicable') return <span className="text-neutral-600">Not applicable</span>;
  if (row.value === null) {
    return row.unit === 'rate'
      ? <span className="text-neutral-600">—</span>
      : <span className="text-accent-700">⚠ Not entered</span>;
  }
  if (row.unit === 'ratio') {
    if (!row.of) return <>{row.value}</>;
    return <>{row.value} / {row.of} <span className="font-normal text-neutral-600">· {Math.round((100 * row.value) / row.of)}%</span></>;
  }
  return <>{row.value}</>;
}

function GlanceLine({ row }: { row: GlanceRow }) {
  const body = (
    <>
      <span className="min-w-0">
        {row.label}
        {row.note && <span className="block text-xs text-neutral-600">{row.note}</span>}
      </span>
      <span className="whitespace-nowrap font-semibold tabular-nums lining-nums"><GlanceValue row={row} /></span>
    </>
  );
  const line = 'flex w-full items-baseline justify-between gap-3 border-b border-divider py-[11px] text-sm text-ink last:border-b-0';
  return row.to
    ? <Link to={row.to} className={cn(line, 'hover:text-accent-800')}>{body}</Link>
    : <div className={line}>{body}</div>;
}

function ReportNote({ report }: { report: ReportStatus }) {
  const month = monthLabel(report.month);
  let text;
  if (report.state === 'approved' && report.approved) {
    text = <>{month} report <b>approved</b> (Rev {report.approved.revision}, {formatDate(report.approved.approved_at)}).</>;
  } else if (report.state === 'in_progress') {
    text = <>{month} is in progress. Its report can be approved once the month has ended.</>;
  } else {
    text = <>{month} report <b>not approved yet</b>.</>;
  }
  return (
    <div className="rounded border border-accent-300 bg-accent-100 px-3.5 py-3 text-[13px] text-ink">
      {text}{' '}
      {report.link && (
        <Link to={report.link} className="link">{report.state === 'approved' ? 'View snapshot' : 'Open report'}</Link>
      )}
    </div>
  );
}

/**
 * Overview (prototype wireframe 1a): work first, figures second. The queue
 * shows only what the viewer can act on; the figures are live, not a report.
 */
export default function OverviewPage() {
  const { user } = useAuth();
  const [month, setMonth] = useState(thisMonth());
  const { data, isLoading, isError } = useOverview(month);
  // Management observers see figures only; the queue is for members who do the work.
  const works = (['ohs.manage', 'records.view_all', 'documents.maintain', 'training.maintain'] as Capability[])
    .some((c) => hasCapability(user, c));
  const total = data?.attention.reduce((n, i) => n + i.count, 0) ?? 0;
  const current = month === thisMonth();

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-center justify-end gap-3">
        {/* The shell header already shows "Overview"; keep the heading for screen readers. */}
        <h1 className="sr-only">Overview</h1>
        <div className="flex items-center rounded border border-accent-400 text-[13px]">
          <button type="button" onClick={() => setMonth(shiftMonth(month, -1))}
                  className="px-2 py-1.5 text-accent-700 hover:text-accent-900" aria-label="Previous month">
            <ChevronLeftIcon className="h-3.5 w-3.5" />
          </button>
          <span className="min-w-[9.5rem] px-1.5 text-center tabular-nums">{monthLabel(month)}</span>
          <button type="button" onClick={() => setMonth(shiftMonth(month, 1))} disabled={current}
                  className="px-2 py-1.5 text-accent-700 hover:text-accent-900 disabled:opacity-30" aria-label="Next month">
            <ChevronRightIcon className="h-3.5 w-3.5" />
          </button>
        </div>
        <span className="rounded-sm border border-accent-300 bg-accent-100 px-2 py-0.5 text-xs text-accent-900">
          Live figures, not a report
        </span>
      </div>

      {isError && <p role="alert" className="text-sm text-red-700">The overview couldn’t be loaded. Try again shortly.</p>}

      <div className={cn('grid grid-cols-1 gap-7', works && 'lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]')}>
        {works && (
          <section className="flex flex-col gap-2.5" aria-labelledby="attention-heading">
            <div className="flex items-baseline justify-between">
              <h2 id="attention-heading" className="font-heading text-xl font-semibold text-ink">Needs your attention</h2>
              {data && <span className="text-xs text-neutral-600">{total} {total === 1 ? 'item' : 'items'}</span>}
            </div>
            {isLoading ? (
              <p className="text-sm text-neutral-600">Loading…</p>
            ) : data && data.attention.length === 0 ? (
              <p className="card text-sm text-neutral-600">Nothing is waiting on you.</p>
            ) : (
              data?.attention.map((item) => <AttentionRow key={item.key} item={item} />)
            )}
            {data && data.attention.length > 0 && (
              <p className="text-xs text-neutral-600">Counted now, whichever month is shown. Each row opens its list, filtered.</p>
            )}
          </section>
        )}

        <section className={cn('flex flex-col gap-2.5', !works && 'max-w-xl')} aria-labelledby="glance-heading">
          <h2 id="glance-heading" className="font-heading text-xl font-semibold text-ink">
            {monthLabel(month, 'long').split(' ')[0]} at a glance
          </h2>
          <div className="card px-4 py-1.5">
            {isLoading || !data
              ? <p className="py-3 text-sm text-neutral-600">Loading…</p>
              : data.glance.rows.map((row) => <GlanceLine key={row.key} row={row} />)}
          </div>
          <p className="text-xs leading-relaxed text-neutral-600">
            “Not entered” means the input is missing. It is never counted as zero. Figures open the list they were counted from.
          </p>
          {data && <ReportNote report={data.glance.report} />}
        </section>
      </div>
    </div>
  );
}

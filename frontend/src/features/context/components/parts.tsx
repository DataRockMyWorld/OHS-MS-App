import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import { toneClass } from '../format';
import type { HistoryEvent, Rating, Summary } from '../types';

/** "12 Medium" in the band's colour; the label always says the band. */
export function RatingChip({ rating, prefix }: { rating: Rating | null | undefined; prefix?: string }) {
  if (!rating) return <span className="text-xs text-neutral-500">{prefix ? `${prefix} —` : '—'}</span>;
  return (
    <span className={toneClass(rating.tone)} title={`Probability ${rating.probability} × effect ${rating.effect}`}>
      {prefix && <span className="text-[11px] opacity-80">{prefix}</span>}
      <b>{rating.score}</b> {rating.label}
    </span>
  );
}

/** Which register tab a location belongs to. */
function tabOf(pathname: string, search: string): string {
  if (pathname.startsWith('/context/risks')) return 'risks';
  if (pathname.startsWith('/context/import')) return 'import';
  if (pathname.startsWith('/context/parties')) return 'parties';
  if (pathname.startsWith('/context/issues')) return 'issues';
  return new URLSearchParams(search).get('tab') ?? 'issues';
}

export function RegisterTabs() {
  const { user } = useAuth();
  const { pathname, search } = useLocation();
  const current = tabOf(pathname, search);
  const tabs: [string, string, string][] = [
    ['issues', '/context?tab=issues', 'Issues (4.1)'],
    ['parties', '/context?tab=parties', 'Interested parties (4.2)'],
    ['risks', '/context/risks', 'Risks & opportunities (6.1)'],
    ['reviews', '/context?tab=reviews', 'Reviews & scope'],
  ];
  if (hasCapability(user, 'ohs.manage')) tabs.push(['import', '/context/import', 'Import / export']);
  return (
    <nav aria-label="Context registers" className="flex gap-x-5 overflow-x-auto border-b border-divider text-sm">
      {tabs.map(([key, to, text]) => (
        <Link key={key} to={to} aria-current={current === key ? 'page' : undefined}
              className={cn('-mb-px whitespace-nowrap border-b-2 py-2',
                current === key ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>
          {text}
        </Link>
      ))}
    </nav>
  );
}

/** What needs doing in the registers (HSP-400 §10, HSP-610 §10). */
export function AttentionStrip({ summary }: { summary: Summary | undefined }) {
  if (!summary) return null;
  const a = summary.attention;
  const items: [number | string, string, string][] = [];
  if (a.context_review_due) items.push(['!', a.context_review_next ? `Annual context review due (${formatDate(a.context_review_next)})` : 'No annual context review recorded yet', '/context?tab=reviews']);
  if (a.quarter_reviews_due) items.push([a.quarter_reviews_due, `entries without a ${a.quarter} effectiveness review`, '/context/risks?quarter_due=1']);
  if (a.reviews_due) items.push([a.reviews_due, `entries due for review within 30 days${a.reviews_overdue ? ` (${a.reviews_overdue} overdue)` : ''}`, '/context?due=1']);
  if (a.incomplete) items.push([a.incomplete, 'entries missing HSP-400 details (owner, review date …)', '/context?incomplete=1']);
  if (!items.length) return null;
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {items.map(([n, text, to]) => (
        <li key={text}>
          <Link to={to} className="flex items-center gap-3 rounded border border-l-[3px] border-divider border-l-accent-400 bg-paper px-3 py-2 text-sm text-ink hover:border-accent-400">
            <span className="w-7 flex-none font-heading text-xl font-medium lining-nums tabular-nums text-accent-800">{n}</span>
            <span>{text}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function show(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (Array.isArray(value)) return value.length ? value.join(', ') : '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  const text = String(value);
  return text.length > 160 ? `${text.slice(0, 160)}…` : text;
}

export function History({ events }: { events: HistoryEvent[] }) {
  if (!events.length) return null;
  return (
    <section className="card p-4 sm:p-5 space-y-3 text-sm">
      <p className="kicker">History</p>
      <ol className="space-y-3">
        {events.map((e) => (
          <li key={e.id} className="border-l-2 border-divider pl-3">
            <p>
              <b>{e.kind_display}</b> · {e.actor} · <span className="text-neutral-600">{formatDateTime(e.created_at)}</span>
              {e.import_file && <span className="text-neutral-600"> · {e.import_file}</span>}
            </p>
            {e.note && <p className="text-xs text-neutral-600">{e.note}</p>}
            {Object.entries(e.changes).length > 0 && e.kind !== 'created' && e.kind !== 'imported' && (
              <ul className="mt-1 space-y-0.5 text-xs text-neutral-700">
                {Object.entries(e.changes).map(([field, [before, after]]) => (
                  <li key={field}><span className="text-neutral-500">{field.replace(/_/g, ' ')}:</span> {show(before)} → {show(after)}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Missing({ items, procedure = 'GPS-HSP-400' }: { items: string[]; procedure?: string }) {
  if (!items.length) return null;
  return (
    <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      Still to complete ({procedure}): {items.join(', ')}.
    </p>
  );
}

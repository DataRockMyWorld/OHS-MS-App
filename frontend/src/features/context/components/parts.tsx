import { formatDateTime } from '@/lib/utils';
import { toneClass } from '../format';
import type { HistoryEvent, Rating } from '../types';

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
              {e.import_file && !e.note.includes(e.import_file) && <span className="text-neutral-600"> · {e.import_file}</span>}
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

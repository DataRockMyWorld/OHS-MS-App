import { useMemo, type ReactNode } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ChevronDownIcon, ChevronUpDownIcon, ChevronUpIcon } from '@heroicons/react/20/solid';
import { cn } from '@/lib/utils';

export interface Column<T> {
  key: string;
  label: string;
  /** Column width in px; text wraps inside it. */
  width: number;
  /** Sort key; columns without one can't be sorted. */
  sort?: (row: T) => string | number | null;
  render: (row: T) => ReactNode;
  /** Long text: clamped to three lines unless full text is shown. */
  long?: boolean;
  /** One of the app's columns (after the workbook ones): headed in a lighter shade, as on export. */
  app?: boolean;
  /** Extra classes for the cell, e.g. the workbook's rating fill. */
  cellClass?: (row: T) => string | undefined;
}

export interface Section<T> { label: string; rows: T[] }

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

function compare(a: string | number | null, b: string | number | null, dir: number): number {
  // Blanks sort last in both directions, like Excel.
  const blankA = a === null || a === '', blankB = b === null || b === '';
  if (blankA || blankB) return blankA === blankB ? 0 : blankA ? 1 : -1;
  return dir * (typeof a === 'number' && typeof b === 'number' ? a - b : collator.compare(String(a), String(b)));
}

/**
 * A register as a spreadsheet-like table: scrolls sideways with the ref column
 * and header frozen, and sorts on any column (kept in the URL as ?sort=&dir=).
 * Unsorted, rows show in their sections (STRENGTHS, WEAKNESSES …) as in the workbook.
 */
export default function RegisterTable<T extends { id: string }>({
  columns, rows, sections, rowLink, fullText, empty,
}: {
  columns: Column<T>[];
  rows: T[];
  sections?: (rows: T[]) => Section<T>[];
  rowLink: (row: T) => string;
  fullText: boolean;
  empty: string;
}) {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const sortKey = params.get('sort');
  const dir = params.get('dir') === 'desc' ? -1 : 1;
  const sortColumn = columns.find((c) => c.key === sortKey && c.sort);

  const setSort = (key: string) => {
    const next = new URLSearchParams(params);
    if (sortKey !== key) {
      next.set('sort', key);
      next.delete('dir');
    } else if (dir === 1) {
      next.set('dir', 'desc');
    } else {
      next.delete('sort');
      next.delete('dir');
    }
    setParams(next, { replace: true });
  };

  const groups: Section<T>[] = useMemo(() => {
    if (sortColumn) {
      const sorted = [...rows].sort((a, b) => compare(sortColumn.sort!(a), sortColumn.sort!(b), dir));
      return [{ label: '', rows: sorted }];
    }
    return sections ? sections(rows) : [{ label: '', rows }];
  }, [rows, sortColumn, dir, sections]);

  if (!rows.length) return <p className="card p-4 sm:p-5 text-sm text-neutral-600">{empty}</p>;
  const total = columns.reduce((n, c) => n + c.width, 0);

  return (
    <div className="max-h-[calc(100vh-14rem)] overflow-auto rounded border border-divider bg-paper"
         role="region" aria-label="Register table, scrolls sideways" tabIndex={0}>
      <table className="border-separate border-spacing-0 text-left text-[13px] text-ink" style={{ width: total, minWidth: '100%' }}>
        <colgroup>{columns.map((c) => <col key={c.key} style={{ width: c.width }} />)}</colgroup>
        <thead>
          <tr>
            {columns.map((c, i) => {
              const active = sortColumn?.key === c.key;
              const Icon = !active ? ChevronUpDownIcon : dir === 1 ? ChevronUpIcon : ChevronDownIcon;
              return (
                <th key={c.key} scope="col"
                    aria-sort={active ? (dir === 1 ? 'ascending' : 'descending') : undefined}
                    className={cn('sticky top-0 z-10 border-b border-r border-white/20 px-2.5 py-2 align-bottom text-[11px] font-semibold uppercase tracking-[0.04em] text-white',
                      c.app ? 'bg-[#5B7FA6]' : 'bg-[#244C70]', i === 0 && 'left-0 z-20')}>
                  {c.sort ? (
                    <button type="button" onClick={() => setSort(c.key)} className="flex w-full items-end gap-1 text-left uppercase hover:underline"
                            title="Sort by this column; click again to reverse">
                      <span>{c.label}</span><Icon className={cn('h-3.5 w-3.5 flex-none', !active && 'opacity-50')} aria-hidden />
                    </button>
                  ) : c.label}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => [
            g.label ? (
              <tr key={`section-${g.label}`}>
                <th colSpan={columns.length} scope="colgroup"
                    className="border-b border-divider bg-accent-100 py-1.5 text-left text-xs font-semibold tracking-[0.06em] text-accent-900">
                  {/* Pinned inside the full-width cell so the label stays in view when scrolled sideways. */}
                  <span className="sticky left-0 px-2.5">{g.label} <span className="font-normal text-neutral-600">· {g.rows.length}</span></span>
                </th>
              </tr>
            ) : null,
            ...g.rows.map((row) => (
              <tr key={row.id} onClick={() => navigate(rowLink(row))} className="group cursor-pointer">
                {columns.map((c, i) => (
                  <td key={c.key}
                      className={cn('border-b border-r border-divider px-2.5 py-2 align-top group-hover:bg-accent-100',
                        i === 0 ? 'sticky left-0 bg-paper font-semibold tabular-nums text-accent-800' : 'bg-paper',
                        c.cellClass?.(row))}>
                    {c.long && !fullText ? <div className="line-clamp-3">{c.render(row)}</div> : c.render(row)}
                  </td>
                ))}
              </tr>
            )),
          ])}
        </tbody>
      </table>
    </div>
  );
}

/** "Show full text" toggle, kept in the URL with the filters. */
export function FullText({ on, set }: { on: boolean; set: (key: string, value: string) => void }) {
  return (
    <label className="ml-auto inline-flex items-center gap-1.5 text-xs text-neutral-700">
      <input type="checkbox" checked={on} onChange={(e) => set('full', e.target.checked ? '1' : '')} /> Show full text
    </label>
  );
}

export function TableHint({ count, noun }: { count: number | null; noun: string }) {
  return (
    <p className="text-xs text-neutral-600">
      {count === null ? 'Loading…' : `${count} ${noun}.`} Scroll sideways for more columns; click a heading to sort
      (again to reverse, a third time for the workbook order).
    </p>
  );
}

import { Link } from 'react-router-dom';
import { formatDate } from '@/lib/utils';
import { today } from '../format';
import type { Column } from './RegisterTable';

interface Entry {
  id: string;
  ref: string;
  owner: { full_name: string } | null;
  review_due: string | null;
  missing: string[];
}

/** Columns shared by the registers. Refs sort in number order (INT-02 before INT-10). */
export function refColumn<T extends Entry>(path: string): Column<T> {
  return {
    key: 'ref', label: 'Ref no.', width: 92, sort: (e) => e.ref,
    render: (e) => <Link to={`${path}/${e.id}`} onClick={(ev) => ev.stopPropagation()} className="hover:underline">{e.ref}</Link>,
  };
}

/** The app's columns after the workbook ones: owner, next review, HSP-400 details still missing. */
export function appColumns<T extends Entry>(): Column<T>[] {
  return [
    { key: 'owner', label: 'Owner', width: 140, app: true, sort: (e) => e.owner?.full_name ?? null, render: (e) => e.owner?.full_name ?? '—' },
    { key: 'review', label: 'Next review', width: 112, app: true, sort: (e) => e.review_due,
      render: (e) => (e.review_due
        ? <span className={e.review_due < today() ? 'font-semibold text-red-700' : undefined}>{formatDate(e.review_due)}</span> : '—') },
    { key: 'missing', label: 'To complete', width: 190, app: true, sort: (e) => e.missing.length,
      render: (e) => (e.missing.length ? <span className="text-amber-800">{e.missing.join(', ')}</span> : <span className="text-neutral-500">Complete</span>) },
  ];
}

export const byRef = (a: { ref: string }, b: { ref: string }) => a.ref.localeCompare(b.ref, undefined, { numeric: true });

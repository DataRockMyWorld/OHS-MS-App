import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import OutboxList from '../components/OutboxList';
import PIStatusTag from '../components/PIStatusTag';
import { usePICounts, usePIs } from '../hooks/useObservations';

type Filter = 'submitted' | 'info_requested' | 'all' | 'mine';

export default function PIListPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const reviewer = hasCapability(user, 'records.view_all');
  const linked = params.get('status');
  const [filter, setFilter] = useState<Filter>(
    reviewer ? (linked === 'info_requested' ? 'info_requested' : 'submitted') : 'mine',
  );
  const [page, setPage] = useState(1);
  const query = {
    ...(filter === 'submitted' || filter === 'info_requested' ? { status: filter } : {}),
    ...(filter === 'mine' ? { mine: 1 as const } : {}),
    page,
  };
  const { data, isLoading } = usePIs(query);
  const { data: counts } = usePICounts(reviewer);
  const rows = data?.results ?? [];
  const pages = Math.max(1, Math.ceil((data?.count ?? 0) / 25));

  const filters: [Filter, string][] = reviewer
    ? [['submitted', `To review ${counts?.submitted ?? ''}`], ['info_requested', `Info requested ${counts?.info_requested ?? ''}`], ['all', 'All'], ['mine', 'Mine']]
    : [];

  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-heading text-[26px] font-medium text-ink">{reviewer ? 'Potential incidents' : 'My PIs'}</h1>
        <div className="flex flex-wrap gap-2 text-sm">
          <Link to="/pi-league" className="link">League</Link>
          {hasCapability(user, 'incidents.report') && (
            <Link to="/potential-incidents/new"
                  className="inline-flex h-9 items-center rounded-md border border-accent px-4 text-accent hover:bg-accent/[0.12]">
              Report a PI
            </Link>
          )}
        </div>
      </div>

      {params.get('sent') && (
        <p role="status" className="rounded border border-accent-300 bg-accent-100 px-3 py-2.5 text-sm text-ink">
          Saved. It sends automatically and shows “Submitted” once the server confirms it.
        </p>
      )}

      <OutboxList />

      {filters.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {filters.map(([value, label]) => (
            <button key={value} type="button" onClick={() => { setFilter(value); setPage(1); }}
                    aria-pressed={filter === value}
                    className={cn('rounded-sm px-2.5 py-1 text-xs',
                      filter === value ? 'bg-accent-100 text-accent-800' : 'border border-divider text-neutral-700')}>
              {label}
            </button>
          ))}
        </div>
      )}

      {isLoading ? (
        <p className="text-sm text-neutral-600">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-neutral-600">
          {filter === 'submitted' ? 'Nothing is waiting for review.' : 'No reports yet.'}
        </p>
      ) : (
        <ul className="space-y-2">
          {rows.map((pi) => (
            <li key={pi.id}>
              <Link to={`/potential-incidents/${pi.id}`}
                    className="block rounded-md border border-divider bg-paper px-3.5 py-3 text-sm hover:border-accent-400">
                <div className="flex justify-between gap-2">
                  <b className="font-semibold text-ink">{pi.title}</b>
                  <span className="whitespace-nowrap font-mono text-[11px] text-neutral-600">{pi.reference_number}</span>
                </div>
                <div className="mt-0.5 text-xs text-neutral-600">
                  {[pi.observation_type_display, reviewer ? pi.reported_by.full_name : null, pi.site_name, formatDate(pi.submitted_at)]
                    .filter(Boolean).join(' · ')}
                </div>
                <PIStatusTag pi={pi} className="mt-2" />
              </Link>
            </li>
          ))}
        </ul>
      )}

      {pages > 1 && (
        <div className="flex items-center justify-between text-sm">
          <button type="button" className="link disabled:opacity-40" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="text-neutral-600">Page {page} of {pages}</span>
          <button type="button" className="link disabled:opacity-40" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
    </div>
  );
}

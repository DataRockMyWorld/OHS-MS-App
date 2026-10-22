import { useState } from 'react';
import { Link } from 'react-router-dom';
import { cn, formatDate } from '@/lib/utils';
import { useIssues } from '../hooks/useObservations';

export default function IssueListPage() {
  const [status, setStatus] = useState<'open' | 'closed' | ''>('open');
  const { data, isLoading } = useIssues({ status: status || undefined });
  const rows = data?.results ?? [];
  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div>
        <h1 className="font-heading text-[26px] font-medium text-ink">Issues</h1>
        <p className="text-sm text-neutral-600">
          One issue per real hazard. Duplicate reports link to the same issue and share its actions.
        </p>
      </div>
      <div className="flex gap-1.5">
        {([['open', 'Open'], ['closed', 'Closed'], ['', 'All']] as const).map(([value, label]) => (
          <button key={label} type="button" aria-pressed={status === value} onClick={() => setStatus(value)}
                  className={cn('rounded-sm px-2.5 py-1 text-xs',
                    status === value ? 'bg-accent-100 text-accent-800' : 'border border-divider text-neutral-700')}>
            {label}
          </button>
        ))}
      </div>
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : rows.length === 0 ? (
        <p className="text-sm text-neutral-600">No issues.</p>
      ) : (
        <div className="overflow-x-auto rounded border border-divider bg-paper">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="border-b border-divider text-left text-xs text-neutral-600">
              <tr><th className="px-4 py-2.5 font-normal">Issue</th><th className="px-4 py-2.5 font-normal">Type</th>
                <th className="px-4 py-2.5 font-normal">Where</th><th className="px-4 py-2.5 font-normal">Reports</th>
                <th className="px-4 py-2.5 font-normal">Open actions</th><th className="px-4 py-2.5 font-normal">Raised</th></tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {rows.map((i) => (
                <tr key={i.id}>
                  <td className="px-4 py-2.5">
                    <Link className="link" to={`/issues/${i.id}`}>{i.reference_number}</Link> {i.title}
                    {i.status === 'closed' && <span className="ml-2 text-xs text-neutral-600">Closed</span>}
                  </td>
                  <td className="px-4 py-2.5">{i.observation_type_display}</td>
                  <td className="px-4 py-2.5">{[i.site_name, i.location_detail].filter(Boolean).join(', ') || '—'}</td>
                  <td className="px-4 py-2.5">{i.report_count}</td>
                  <td className="px-4 py-2.5">{i.open_action_count}</td>
                  <td className="px-4 py-2.5">{formatDate(i.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

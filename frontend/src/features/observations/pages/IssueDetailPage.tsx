import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { formatDate, formatDateTime } from '@/lib/utils';
import { observationsApi } from '../api/observationsApi';
import { piKeys, useIssue } from '../hooks/useObservations';

export default function IssueDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const qc = useQueryClient();
  const { data: issue, isLoading, error } = useIssue(id!);
  const [note, setNote] = useState('');
  const onSuccess = (data: Awaited<ReturnType<typeof observationsApi.issue>>) => {
    qc.setQueryData(piKeys.issue(id!), data);
    void qc.invalidateQueries({ queryKey: ['issues'] });
  };
  const close = useMutation({ mutationFn: () => observationsApi.closeIssue(id!, note), onSuccess });
  const reopen = useMutation({ mutationFn: () => observationsApi.reopenIssue(id!), onSuccess });

  if (isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (error || !issue) return <p className="px-4 py-8 text-sm lg:px-8">Issue not found.</p>;

  const isHSE = hasCapability(user, 'ohs.manage');
  const openActions = issue.actions.filter((a) => a.status !== 'closed');
  const closeError = (close.error as { response?: { data?: { detail?: string } } } | null)?.response?.data?.detail;

  return (
    <div className="mx-auto max-w-5xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/issues" className="link text-sm">← Issues</Link>
      <div className="mt-4 space-y-5 rounded border border-divider bg-paper px-5 py-5 lg:px-7 lg:py-6">
        <div className="flex flex-wrap items-baseline gap-2.5">
          <span className="font-mono text-[11px] font-semibold text-neutral-600">{issue.reference_number}</span>
          <h1 className="min-w-0 flex-1 font-heading text-[26px] font-medium leading-tight text-ink">
            {issue.title}{issue.site_name && ` · ${issue.site_name}`}
          </h1>
          <span className="rounded-sm border border-neutral-400 px-2 py-0.5 text-xs">{issue.status_display}</span>
        </div>
        {issue.description && <p className="whitespace-pre-wrap text-sm text-ink">{issue.description}</p>}

        <p className="text-sm">
          Linked reports:{' '}
          {issue.reports.map((r, n) => (
            <span key={r.id}>
              {n > 0 && ' · '}
              <Link className="link" to={`/potential-incidents/${r.id}`}>{r.reference_number}</Link> {r.reported_by}
            </span>
          ))}
          {issue.reports.length === 0 && '—'}
        </p>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="border-b border-divider text-left text-xs text-neutral-600">
              <tr><th className="py-2 pr-3 font-normal">Action</th><th className="py-2 pr-3 font-normal">Responsible</th>
                <th className="py-2 pr-3 font-normal">GPS follow-up</th><th className="py-2 pr-3 font-normal">Due</th>
                <th className="py-2 font-normal">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {issue.actions.map((a) => (
                <tr key={a.id}>
                  <td className="py-2 pr-3"><Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number}</Link> {a.title}</td>
                  <td className="py-2 pr-3">
                    {a.responsibility === 'external' ? `External · ${a.external_party}` : `Internal · ${a.assigned_to ?? 'unassigned'}`}
                  </td>
                  <td className="py-2 pr-3">{a.follow_up_owner ?? '—'}</td>
                  <td className="py-2 pr-3">{a.target_date ? formatDate(a.target_date) : '—'}</td>
                  <td className="py-2">
                    <span className="rounded-sm bg-accent-100 px-2 py-0.5 text-xs text-accent-800">{a.status_display}</span>
                    {a.is_overdue && <span className="ml-1.5 text-xs text-red-700">Overdue</span>}
                  </td>
                </tr>
              ))}
              {issue.actions.length === 0 && (
                <tr><td colSpan={5} className="py-3 text-neutral-600">No actions yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
        {issue.status === 'open' && can.manageCAs(user) && (
          <Link to={`/corrective-actions/new?issue=${issue.id}`}
                className="inline-flex h-9 items-center rounded-md border border-divider bg-paper px-4 text-sm text-ink hover:bg-ink/[0.07]">
            + Raise action
          </Link>
        )}

        {issue.status === 'closed' ? (
          <div className="border-t border-divider pt-4 text-sm">
            <p>Closed by {issue.closed_by?.full_name} · {formatDateTime(issue.closed_at)}</p>
            {issue.closure_note && <p className="mt-1 whitespace-pre-wrap">{issue.closure_note}</p>}
            {isHSE && (
              <button type="button" className="link mt-2" onClick={() => reopen.mutate()}>Reopen issue</button>
            )}
          </div>
        ) : isHSE && (
          <div className="space-y-2 border-t border-divider pt-4">
            <label className="block text-sm">
              <span className="mb-1 block text-neutral-700">How was it resolved?</span>
              <textarea className="min-h-[70px] w-full rounded-md border border-divider px-3 py-2 text-sm"
                        value={note} onChange={(e) => setNote(e.target.value)} />
            </label>
            <button type="button" disabled={openActions.length > 0 || !note.trim() || close.isPending}
                    onClick={() => close.mutate()}
                    className="inline-flex h-9 items-center rounded-md border border-accent px-4 text-sm text-accent disabled:opacity-50">
              Close issue
            </button>
            {openActions.length > 0 && (
              <p className="text-xs text-neutral-600">Close the {openActions.length} open action{openActions.length !== 1 && 's'} first.</p>
            )}
            {closeError && <p className="text-sm text-red-700">{closeError}</p>}
          </div>
        )}
      </div>
    </div>
  );
}

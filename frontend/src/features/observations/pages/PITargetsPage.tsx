import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useJobRoles } from '@/features/accounts/hooks/useTeam';
import { formatDate } from '@/lib/utils';
import { observationsApi } from '../api/observationsApi';
import { piKeys, useTargets } from '../hooks/useObservations';

function nextMonthStart(): string {
  const d = new Date();
  return `${d.getMonth() === 11 ? d.getFullYear() + 1 : d.getFullYear()}-${String(((d.getMonth() + 1) % 12) + 1).padStart(2, '0')}-01`;
}

/** Effective-dated PI targets per job role. HSE schedules changes; past months keep their target. */
export default function PITargetsPage() {
  const qc = useQueryClient();
  const { data: targets = [] } = useTargets();
  const { data: jobRoles = [] } = useJobRoles();
  const [jobRole, setJobRole] = useState('');
  const [target, setTarget] = useState(1);
  const [from, setFrom] = useState(nextMonthStart().slice(0, 7));
  const schedule = useMutation({
    mutationFn: () => observationsApi.scheduleTarget({
      job_role: jobRole || null, monthly_target: target, effective_from: `${from}-01`,
    }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: piKeys.targets });
      void qc.invalidateQueries({ queryKey: ['pi-league'] });
    },
  });
  const error = (schedule.error as { response?: { data?: Record<string, unknown> } } | null)?.response?.data;

  return (
    <div className="mx-auto max-w-4xl space-y-5 px-4 py-5 lg:px-8 lg:py-8">
      <div>
        <h1 className="font-heading text-[26px] font-medium text-ink">PI targets</h1>
        <p className="text-sm text-neutral-600">Accepted PIs expected per member per month, by job role.</p>
      </div>
      <div className="overflow-x-auto rounded border border-divider bg-paper">
        <table className="w-full min-w-[480px] text-sm">
          <thead className="border-b border-divider text-left text-xs text-neutral-600">
            <tr><th className="px-4 py-2.5 font-normal">Job role</th><th className="px-4 py-2.5 font-normal">Accepted PIs / month</th>
              <th className="px-4 py-2.5 font-normal">Effective from</th><th className="px-4 py-2.5 font-normal">Effective to</th></tr>
          </thead>
          <tbody className="divide-y divide-divider">
            {targets.map((t) => (
              <tr key={t.id} className={t.effective_to ? 'text-neutral-600' : undefined}>
                <td className="px-4 py-2.5">{t.job_role_name ?? 'All other roles (default)'}</td>
                <td className="px-4 py-2.5">{t.monthly_target}</td>
                <td className="px-4 py-2.5">{formatDate(t.effective_from)}</td>
                <td className="px-4 py-2.5">{t.effective_to ? formatDate(t.effective_to) : '—'}</td>
              </tr>
            ))}
            {targets.length === 0 && <tr><td colSpan={4} className="px-4 py-3 text-neutral-600">No targets set.</td></tr>}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-neutral-600">
        Target changes are effective-dated so past months keep the target that applied. Members without a job role
        target use the default, if one is set. Mid-month joiners currently get the full monthly target (proration is
        not applied).
      </p>

      <div className="card space-y-3">
        <p className="kicker">Schedule target change</p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-neutral-700">Job role</span>
            <select className="w-full rounded-md border border-divider px-3 py-2" value={jobRole} onChange={(e) => setJobRole(e.target.value)}>
              <option value="">All other roles (default)</option>
              {jobRoles.filter((r) => r.is_active).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-neutral-700">Accepted PIs / month</span>
            <input type="number" min={0} max={50} className="w-full rounded-md border border-divider px-3 py-2"
                   value={target} onChange={(e) => setTarget(Number(e.target.value))} />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-neutral-700">From (month)</span>
            <input type="month" className="w-full rounded-md border border-divider px-3 py-2" value={from}
                   onChange={(e) => setFrom(e.target.value)} />
          </label>
        </div>
        <button type="button" disabled={!from || schedule.isPending} onClick={() => schedule.mutate()}
                className="inline-flex h-9 items-center rounded-md border border-accent px-4 text-sm text-accent disabled:opacity-50">
          Schedule change
        </button>
        {schedule.isSuccess && <p className="text-sm text-accent-700">Scheduled.</p>}
        {error && <p className="text-sm text-red-700">{Object.values(error).flat().join(' ')}</p>}
      </div>
    </div>
  );
}

import { useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useJobRoles } from '@/features/accounts/hooks/useTeam';
import { can } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import CellLabel from '../components/CellLabel';
import RecordPanel from '../components/RecordPanel';
import TrainingTabs from '../components/TrainingTabs';
import { input } from '../format';
import { useMatrix, useTrainingAttention } from '../hooks/useTraining';

function Attention() {
  const { data } = useTrainingAttention(true);  // rendered for matrix viewers only
  if (!data) return null;
  const items = [
    [data.gaps, `Competence gaps${data.critical_gaps ? ` (${data.critical_gaps} critical)` : ''}`],
    [data.expired, 'Expired training or evidence'],
    [data.expiring, 'Expiring within 60 days'],
    [data.assessments_pending, 'Trained, competence assessment pending'],
    [data.sessions_overdue, 'Planned sessions past their date'],
    [data.evaluations_due, 'Sessions due an effectiveness evaluation'],
  ].filter(([n]) => (n as number) > 0) as [number, string][];
  if (items.length === 0) return null;
  return (
    <section className="flex flex-wrap gap-x-6 gap-y-1 rounded border border-divider bg-paper px-4 py-3 text-sm" aria-label="Needs attention">
      {items.map(([n, text]) => <span key={text}><b className="font-heading text-lg text-ink">{n}</b> {text}</span>)}
    </section>
  );
}

/** Role-required competence × workers (prototype 1m). */
export default function MatrixPage() {
  const { user } = useAuth();
  const { data: roles = [] } = useJobRoles();
  const active = roles.filter((r) => r.is_active);
  const [picked, setPicked] = useState('');
  const role = picked || active[0]?.id || '';
  const viewer = can.viewTrainingMatrix(user);
  const { data, isLoading } = useMatrix(role, viewer);
  const [open, setOpen] = useState<{ user: string; req: string } | null>(null);

  if (!viewer) return <Navigate to="/training/me" replace />;

  return (
    <div className="mx-auto max-w-7xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Training &amp; competence</h1>
          <p className="text-sm text-neutral-600">
            Requirements by role against each worker. Completing a course does not imply competence; competence and
            authorization are recorded separately (GPS-HSP-720).
          </p>
        </div>
        {can.maintainTraining(user) && <Link to="/training/sessions?new=1" className="link text-sm">Plan a session</Link>}
      </div>
      <TrainingTabs />
      <Attention />

      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm">Role
          <select className={cn(input, 'w-auto')} value={role} onChange={(e) => setPicked(e.target.value)}>
            {active.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </label>
        <p className="text-xs text-neutral-600">✓ current · ✕ expired · ○ not done · — not required · competence and authorization shown beneath</p>
      </div>

      {!role ? <p className="text-sm text-neutral-600">No job roles are set up.</p> : isLoading || !data ? (
        <p className="text-sm text-neutral-600">Loading…</p>
      ) : data.requirements.length === 0 ? (
        <p className="text-sm text-neutral-600">
          No requirements for {data.job_role.name} yet. <Link className="link" to="/training/requirements">Set them up</Link>.
        </p>
      ) : (
        <div className="overflow-x-auto rounded border border-divider bg-paper">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="border-b border-divider align-bottom text-left text-xs text-neutral-600">
              <tr>
                <th className="sticky left-0 bg-paper px-3 py-2.5 font-normal">Staff</th>
                {data.requirements.map((r) => (
                  <th key={r.id} className="min-w-[150px] px-3 py-2.5 font-normal">
                    <span className="block font-semibold text-ink">{r.critical && <span title="Critical">★ </span>}{r.name}</span>
                    <span className="block">{[r.requires_assessment && 'assessed', r.requires_authorization && 'authorized',
                      r.validity_months && `${r.validity_months} mo`].filter(Boolean).join(' · ')}</span>
                    {can.maintainTraining(user) && (
                      <Link className="link" to={`/training/sessions?new=1&requirement=${r.id}`}>Plan session for gaps</Link>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {data.workers.map((w) => (
                <tr key={w.id}>
                  <th scope="row" className="sticky left-0 bg-paper px-3 py-2.5 text-left font-normal">
                    <Link className="link" to={`/training/workers/${w.id}`}>{w.full_name}</Link>
                  </th>
                  {data.requirements.map((r) => {
                    const cell = data.cells[w.id][r.id];
                    return (
                      <td key={r.id} className="px-1.5 py-1.5 align-top">
                        <button type="button" onClick={() => setOpen({ user: w.id, req: r.id })}
                                aria-label={`${w.full_name}, ${r.name}`}
                                className="w-full rounded px-1.5 py-1 hover:bg-ink/[0.05]">
                          <CellLabel cell={cell} compact />
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
              {data.workers.length === 0 && (
                <tr><td colSpan={data.requirements.length + 1} className="px-3 py-3 text-neutral-600">Nobody holds this job role.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {open && <RecordPanel userId={open.user} requirementId={open.req} onClose={() => setOpen(null)} />}
    </div>
  );
}

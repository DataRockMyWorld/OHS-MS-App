import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import CellLabel from '../components/CellLabel';
import RecordPanel from '../components/RecordPanel';
import TrainingTabs from '../components/TrainingTabs';
import { useWorkerProfile } from '../hooks/useTraining';

/**
 * A worker's requirements: "My training" for everyone, or any worker for
 * matrix viewers. Restrictions and authorization limits are shown so they can
 * be checked before dispatch.
 */
export default function WorkerPage() {
  const { userId } = useParams<{ userId?: string }>();
  const { user } = useAuth();
  const id = userId ?? user?.id;
  const own = id === user?.id;
  const { data, isLoading, error } = useWorkerProfile(id);
  const [open, setOpen] = useState<string | null>(null);

  const gaps = data?.requirements.filter((r) => r.cell.compliant === false) ?? [];
  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div>
        <h1 className="font-heading text-[26px] font-medium text-ink">{own ? 'My training' : data?.worker.full_name ?? 'Training record'}</h1>
        <p className="text-sm text-neutral-600">
          {data?.job_role ? `${data.job_role}. ` : 'No job role assigned. '}
          {gaps.length ? `${gaps.length} requirement${gaps.length === 1 ? '' : 's'} not yet met.` : data ? 'All requirements met.' : ''}
        </p>
      </div>
      <TrainingTabs />
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : error || !data ? (
        <p className="text-sm text-neutral-700">This record isn’t available.</p>
      ) : data.requirements.length === 0 ? (
        <p className="text-sm text-neutral-600">No training requirements apply yet.</p>
      ) : (
        <ul className="divide-y divide-divider rounded border border-divider bg-paper">
          {data.requirements.map(({ requirement: r, cell, authorization_scope, action_due }) => (
            <li key={r.id}>
              <button type="button" className="flex w-full flex-wrap items-start gap-x-4 gap-y-1 px-4 py-3 text-left hover:bg-ink/[0.03]"
                      onClick={() => setOpen(r.id)}>
                <span className="min-w-0 flex-1">
                  <span className="block text-ink">{r.critical && '★ '}{r.name}</span>
                  <span className="block text-xs text-neutral-600">{r.kind_display}</span>
                  {cell.restrictions && <span className="mt-1 block text-xs text-amber-800">Restrictions: {cell.restrictions}</span>}
                  {authorization_scope && <span className="mt-1 block text-xs text-neutral-700">Authorized for: {authorization_scope}</span>}
                  {cell.competence === 'gap' && action_due && <span className="mt-1 block text-xs text-neutral-700">Development due {formatDate(action_due)}</span>}
                  {cell.reason && <span className="mt-1 block text-xs text-neutral-600">{cell.reason}</span>}
                </span>
                <span className="w-full text-sm sm:w-56"><CellLabel cell={cell} /></span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {own && (
        <p className="text-xs text-neutral-600">
          If something here is wrong or you are unsure whether you can do a task, tell your supervisor or HSE before
          starting it.
        </p>
      )}
      {!own && can.viewTrainingMatrix(user) && <Link to="/training" className="link text-sm">← Training matrix</Link>}
      {open && id && <RecordPanel userId={id} requirementId={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

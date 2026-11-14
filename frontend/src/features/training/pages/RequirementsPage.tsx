import { useState } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { useJobRoles } from '@/features/accounts/hooks/useTeam';
import { hasCapability } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import TrainingTabs from '../components/TrainingTabs';
import { apiError, ghost, input, label, primary, secondary } from '../format';
import { useRequirements, useTrainingMutation } from '../hooks/useTraining';
import { KIND_LABELS, type Requirement, type RequirementKind } from '../types';

const EMPTY: Partial<Requirement> = {
  name: '', kind: 'course', criteria: '', source: '', requires_assessment: false, requires_authorization: false,
  critical: false, validity_months: null, job_roles: [], is_active: true,
};

function RequirementForm({ initial, onDone }: { initial?: Requirement; onDone: () => void }) {
  const { data: roles = [] } = useJobRoles();
  const [v, setV] = useState<Partial<Requirement>>(initial ?? EMPTY);
  const save = useTrainingMutation(() => trainingApi.saveRequirement(v, initial?.id));
  const set = <K extends keyof Requirement>(k: K, value: Requirement[K]) => setV((x) => ({ ...x, [k]: value }));
  const practical = v.kind === 'practical';
  return (
    <form className="card space-y-3 p-4 sm:p-5" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined, { onSuccess: onDone }); }}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label><span className={label}>Requirement</span>
          <input className={input} required value={v.name} onChange={(e) => set('name', e.target.value)} /></label>
        <label><span className={label}>Kind</span>
          <select className={input} value={v.kind} onChange={(e) => {
            const kind = e.target.value as RequirementKind;
            setV((x) => ({ ...x, kind, requires_assessment: kind === 'practical' ? true : x.requires_assessment }));
          }}>
            {(Object.keys(KIND_LABELS) as RequirementKind[]).map((k) => <option key={k} value={k}>{KIND_LABELS[k]}</option>)}
          </select></label>
        <label className="sm:col-span-2"><span className={label}>Criteria (what must be demonstrated; critical safe steps)</span>
          <textarea className={cn(input, 'min-h-[64px]')} value={v.criteria} onChange={(e) => set('criteria', e.target.value)} /></label>
        <label><span className={label}>Source</span>
          <input className={input} placeholder="HIRA, law, customer, SOP, manufacturer…" value={v.source} onChange={(e) => set('source', e.target.value)} /></label>
        <label><span className={label}>Refresher / reassessment (months)</span>
          <input className={input} type="number" min={1} value={v.validity_months ?? ''} placeholder="No fixed expiry"
                 onChange={(e) => set('validity_months', e.target.value ? Number(e.target.value) : null)} />
          <span className="mt-1 block text-xs text-neutral-600">Set from risk, performance and licence or customer conditions.</span></label>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <label className="flex items-center gap-1.5"><input type="checkbox" checked={Boolean(v.requires_assessment)} disabled={practical}
                                                         onChange={(e) => set('requires_assessment', e.target.checked)} /> Competence assessed</label>
        <label className="flex items-center gap-1.5"><input type="checkbox" checked={Boolean(v.requires_authorization)}
                                                         onChange={(e) => set('requires_authorization', e.target.checked)} /> Authorization for independent work</label>
        <label className="flex items-center gap-1.5"><input type="checkbox" checked={Boolean(v.critical)}
                                                         onChange={(e) => set('critical', e.target.checked)} /> Critical</label>
      </div>
      <fieldset>
        <legend className={label}>Required for job roles</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {roles.filter((r) => r.is_active).map((r) => (
            <label key={r.id} className="flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={v.job_roles?.includes(r.id)}
                     onChange={(e) => set('job_roles', e.target.checked ? [...(v.job_roles ?? []), r.id] : (v.job_roles ?? []).filter((x) => x !== r.id))} />
              {r.name}
            </label>
          ))}
        </div>
      </fieldset>
      {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
      <div className="flex gap-2">
        <button type="submit" className={primary} disabled={save.isPending}>Save</button>
        <button type="button" className={ghost} onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

/** Competence requirements by role (HSP-720 §4). The HSE Manager defines them with Operations. */
export default function RequirementsPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data = [], isLoading } = useRequirements();
  const { data: roles = [] } = useJobRoles();
  const [editing, setEditing] = useState<Requirement | 'new' | null>(null);
  const starter = useTrainingMutation(() => trainingApi.addStarter());
  const roleName = (id: string) => roles.find((r) => r.id === id)?.name ?? '?';

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Competence requirements</h1>
          <p className="text-sm text-neutral-600">
            Defined before work is assigned, from HIRA, legal and customer requirements, SOPs and manufacturer information.
            Job title, seniority or course attendance alone never establishes competence.
          </p>
        </div>
        {manager && !editing && <button type="button" className={primary} onClick={() => setEditing('new')}>Add requirement</button>}
      </div>
      <TrainingTabs />
      {editing && <RequirementForm key={editing === 'new' ? 'new' : editing.id} initial={editing === 'new' ? undefined : editing} onDone={() => setEditing(null)} />}
      {manager && data.length === 0 && !isLoading && (
        <div className="card space-y-2 p-4 text-sm sm:p-5">
          <p>Start from the HSP-720 §4 table: induction, PPE, fuel and ignition hazards, isolation/LOTO, pump and tank-top
            safe methods, driving entitlement, toolbox-talk delivery and office topics. They’re added without roles or
            intervals for you and Operations to confirm.</p>
          <button type="button" className={secondary} disabled={starter.isPending} onClick={() => starter.mutate(undefined)}>Add HSP-720 starter requirements</button>
          {starter.error && <p role="alert" className="text-red-700">{apiError(starter.error)}</p>}
        </div>
      )}
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : data.length > 0 && (
        <div className="overflow-x-auto rounded border border-divider bg-paper">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="border-b border-divider text-left text-xs text-neutral-600">
              <tr><th className="px-3 py-2.5 font-normal">Requirement</th><th className="px-3 py-2.5 font-normal">Kind</th>
                <th className="px-3 py-2.5 font-normal">Checks</th><th className="px-3 py-2.5 font-normal">Interval</th>
                <th className="px-3 py-2.5 font-normal">Job roles</th>{manager && <th className="px-3 py-2.5" />}</tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {data.map((r) => (
                <tr key={r.id} className={cn(!r.is_active && 'text-neutral-500')}>
                  <td className="px-3 py-2.5">{r.critical && '★ '}{r.name}{!r.is_active && ' (retired)'}
                    {r.source && <span className="block text-xs text-neutral-600">{r.source}</span>}</td>
                  <td className="px-3 py-2.5 text-xs">{r.kind_display}</td>
                  <td className="px-3 py-2.5 text-xs">{[r.requires_assessment && 'Assessment', r.requires_authorization && 'Authorization'].filter(Boolean).join(', ') || 'Completion'}</td>
                  <td className="px-3 py-2.5 text-xs">{r.validity_months ? `${r.validity_months} months` : '—'}</td>
                  <td className="px-3 py-2.5 text-xs">{r.job_roles.map(roleName).join(', ') || <span className="text-amber-800">No role yet</span>}</td>
                  {manager && <td className="px-3 py-2.5"><button type="button" className="link text-xs" onClick={() => setEditing(r)}>Edit</button></td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

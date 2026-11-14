import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useTeamMembers } from '@/features/accounts/hooks/useTeam';
import { can } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import TrainingTabs from '../components/TrainingTabs';
import { apiError, ghost, input, label, primary } from '../format';
import { useRequirements, useSessions, useTrainingMutation } from '../hooks/useTraining';

function NewSession({ initialRequirement, onDone }: { initialRequirement: string | null; onDone: () => void }) {
  const navigate = useNavigate();
  const { data: requirements = [] } = useRequirements();
  const { data: team } = useTeamMembers();
  const people = (team ?? []).filter((m) => m.is_active);
  const [v, setV] = useState({
    title: '', planned_date: '', location: '', method: '', trainer_name: '', trainer_competence: '', intended_outcome: '',
  });
  const [reqs, setReqs] = useState<string[]>(initialRequirement ? [initialRequirement] : []);
  const [invitees, setInvitees] = useState<string[]>([]);
  const [note, setNote] = useState('');

  // "Plan session for gaps": invite the workers who don't meet the requirement yet.
  useEffect(() => {
    if (!initialRequirement) return;
    void trainingApi.gapCandidates(initialRequirement).then((people) => {
      setInvitees(people.map((p) => p.id));
      setNote(people.length ? `${people.length} worker${people.length === 1 ? '' : 's'} with a gap invited.` : 'Nobody has a gap for this requirement.');
    });
    const req = requirements.find((r) => r.id === initialRequirement);
    if (req) setV((x) => (x.title ? x : { ...x, title: req.name }));
  }, [initialRequirement, requirements]);

  const create = useTrainingMutation(() => trainingApi.createSession({ ...v, requirements: reqs, invitees }));
  const set = (k: keyof typeof v, value: string) => setV({ ...v, [k]: value });
  const toggle = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

  return (
    <form className="card space-y-3 p-4 sm:p-5"
          onSubmit={(e) => { e.preventDefault(); create.mutate(undefined, { onSuccess: (s) => { onDone(); navigate(`/training/sessions/${s.id}`); } }); }}>
      <p className="kicker">Plan a session</p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="sm:col-span-2"><span className={label}>Title</span>
          <input className={input} required value={v.title} onChange={(e) => set('title', e.target.value)} /></label>
        <label><span className={label}>Planned date</span>
          <input className={input} type="date" required value={v.planned_date} onChange={(e) => set('planned_date', e.target.value)} /></label>
        <label><span className={label}>Location</span>
          <input className={input} value={v.location} onChange={(e) => set('location', e.target.value)} /></label>
        <label><span className={label}>Method</span>
          <input className={input} placeholder="On-site demonstration, classroom, online…" value={v.method} onChange={(e) => set('method', e.target.value)} /></label>
        <label><span className={label}>Trainer</span>
          <input className={input} value={v.trainer_name} onChange={(e) => set('trainer_name', e.target.value)} /></label>
        <label className="sm:col-span-2"><span className={label}>Trainer competence checked</span>
          <input className={input} placeholder="Credentials or experience relied on" value={v.trainer_competence} onChange={(e) => set('trainer_competence', e.target.value)} /></label>
        <label className="sm:col-span-2"><span className={label}>Intended outcome</span>
          <textarea className={cn(input, 'min-h-[56px]')} value={v.intended_outcome} onChange={(e) => set('intended_outcome', e.target.value)} /></label>
      </div>
      <fieldset>
        <legend className={label}>Requirements it addresses</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {requirements.filter((r) => r.is_active).map((r) => (
            <label key={r.id} className="flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={reqs.includes(r.id)} onChange={() => setReqs(toggle(reqs, r.id))} /> {r.name}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className={label}>Invited ({invitees.length})</legend>
        {note && <p className="mb-1 text-xs text-neutral-600">{note}</p>}
        <div className="flex max-h-40 flex-wrap gap-x-4 gap-y-1 overflow-y-auto">
          {people.map((m) => (
            <label key={m.id} className="flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={invitees.includes(m.id)} onChange={() => setInvitees(toggle(invitees, m.id))} /> {m.full_name}
            </label>
          ))}
          {people.length === 0 && <span className="text-xs text-neutral-600">The team list needs the team directory permission; invitees from gaps are still added.</span>}
        </div>
      </fieldset>
      {create.error && <p role="alert" className="text-sm text-red-700">{apiError(create.error)}</p>}
      <div className="flex gap-2">
        <button type="submit" className={primary} disabled={create.isPending}>Plan session</button>
        <button type="button" className={ghost} onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

/** Training Plan and Tracker: planned, held and evaluated are separate states. */
export default function SessionsPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const creating = params.get('new') === '1';
  const [filter, setFilter] = useState<'planned' | 'held' | ''>('');
  const { data, isLoading } = useSessions({ status: filter || undefined });
  const rows = data?.results ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Training plan &amp; tracker</h1>
          <p className="text-sm text-neutral-600">A calendar slot or attendance is not proof of competence; effectiveness is evaluated at work later.</p>
        </div>
        {can.maintainTraining(user) && !creating && <button type="button" className={primary} onClick={() => setParams({ new: '1' })}>Plan a session</button>}
      </div>
      <TrainingTabs />
      {creating && <NewSession initialRequirement={params.get('requirement')} onDone={() => setParams({})} />}
      <div className="flex gap-1.5">
        {([['', 'All'], ['planned', 'Planned'], ['held', 'Held']] as const).map(([value, text]) => (
          <button key={text} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}
                  className={cn('rounded-sm px-2.5 py-1 text-xs', filter === value ? 'bg-accent-100 text-accent-800' : 'border border-divider text-neutral-700')}>
            {text}
          </button>
        ))}
      </div>
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : rows.length === 0 ? (
        <p className="text-sm text-neutral-600">No sessions.</p>
      ) : (
        <div className="overflow-x-auto rounded border border-divider bg-paper">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="border-b border-divider text-left text-xs text-neutral-600">
              <tr><th className="px-3 py-2.5 font-normal">Session</th><th className="px-3 py-2.5 font-normal">Date</th>
                <th className="px-3 py-2.5 font-normal">Status</th><th className="px-3 py-2.5 font-normal">Attendance</th>
                <th className="px-3 py-2.5 font-normal">Effectiveness</th></tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {rows.map((s) => (
                <tr key={s.id}>
                  <td className="px-3 py-2.5"><Link className="link" to={`/training/sessions/${s.id}`}>{s.reference_number}</Link> {s.title}
                    <span className="block text-xs text-neutral-600">{s.requirements.map((r) => r.name).join(', ')}</span></td>
                  <td className="whitespace-nowrap px-3 py-2.5">{formatDate(s.actual_date ?? s.planned_date)}</td>
                  <td className="px-3 py-2.5">{s.status_display}</td>
                  <td className="px-3 py-2.5">{s.status === 'held' ? `${s.attended} / ${s.invited}` : `${s.invited} invited`}</td>
                  <td className="px-3 py-2.5 text-xs">{s.status === 'held' ? s.effectiveness_display : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

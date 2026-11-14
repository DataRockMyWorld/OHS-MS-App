import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import TrainingTabs from '../components/TrainingTabs';
import { apiError, ghost, input, label, primary, secondary, today } from '../format';
import { useSession, useTrainingMutation } from '../hooks/useTraining';
import type { SessionDetail } from '../types';

function MarkHeld({ session }: { session: SessionDetail }) {
  const [actual, setActual] = useState(session.planned_date <= today() ? session.planned_date : today());
  const [followUp, setFollowUp] = useState('');
  const [attendance, setAttendance] = useState<Record<string, string>>({});
  const held = useTrainingMutation(() => trainingApi.markHeld(session.id, { actual_date: actual, follow_up_date: followUp, attendance }));
  const all = session.attendees.every((a) => attendance[a.user.id]);
  return (
    <section className="card space-y-3 p-4 sm:p-5">
      <p className="kicker">Record that it was held</p>
      <div className="flex flex-wrap gap-3">
        <label><span className={label}>Held on</span>
          <input className={input} type="date" max={today()} value={actual} onChange={(e) => setActual(e.target.value)} /></label>
        <label><span className={label}>Evaluate application at work by</span>
          <input className={input} type="date" min={actual} value={followUp} onChange={(e) => setFollowUp(e.target.value)} /></label>
      </div>
      <ul className="divide-y divide-divider">
        {session.attendees.map((a) => (
          <li key={a.user.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
            <span className="min-w-0 flex-1">{a.user.full_name}</span>
            {(['attended', 'absent'] as const).map((v) => (
              <label key={v} className="flex items-center gap-1.5">
                <input type="radio" name={`att-${a.user.id}`} checked={attendance[a.user.id] === v}
                       onChange={() => setAttendance({ ...attendance, [a.user.id]: v })} /> {v === 'attended' ? 'Attended' : 'Absent'}
              </label>
            ))}
          </li>
        ))}
      </ul>
      <p className="text-xs text-neutral-600">
        Attendees get the training recorded. Where a requirement needs a competence assessment it stays pending until assessed.
        Absentees need a catch-up.
      </p>
      <button type="button" className={primary} disabled={!all || !followUp || held.isPending} onClick={() => held.mutate(undefined)}>
        Mark as held
      </button>
      {held.error && <p role="alert" className="text-sm text-red-700">{apiError(held.error)}</p>}
    </section>
  );
}

function Effectiveness({ session }: { session: SessionDetail }) {
  const [result, setResult] = useState('effective');
  const [note, setNote] = useState('');
  const [on, setOn] = useState(today());
  const save = useTrainingMutation(() => trainingApi.effectiveness(session.id, { result, note, evaluated_on: on }));
  return (
    <section className="card space-y-3 p-4 sm:p-5">
      <p className="kicker">Effectiveness at work</p>
      <p className="text-xs text-neutral-600">Is the training applied on the job? Satisfaction with the trainer isn’t evidence of this.</p>
      <div className="flex flex-wrap gap-3">
        <select className={cn(input, 'w-auto')} aria-label="Result" value={result} onChange={(e) => setResult(e.target.value)}>
          <option value="effective">Effective</option>
          <option value="not_effective">Not effective</option>
        </select>
        <input className={cn(input, 'w-auto')} type="date" aria-label="Evaluated on" max={today()} value={on} onChange={(e) => setOn(e.target.value)} />
      </div>
      <textarea className={cn(input, 'min-h-[64px]')} placeholder="What was observed at work" aria-label="Observation" value={note} onChange={(e) => setNote(e.target.value)} />
      <button type="button" className={secondary} disabled={!note.trim() || save.isPending} onClick={() => save.mutate(undefined)}>Record evaluation</button>
      {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
    </section>
  );
}

export default function SessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { user } = useAuth();
  const keeper = can.maintainTraining(user);
  const { data: s, isLoading } = useSession(id);
  const [reason, setReason] = useState('');
  const cancel = useTrainingMutation(() => trainingApi.cancelSession(id, reason));

  if (isLoading || !s) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  const absent = s.attendees.filter((a) => a.attendance === 'absent');
  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/training/sessions" className="link text-sm">← Plan &amp; tracker</Link>
      <div>
        <p className="font-mono text-[11px] font-semibold text-neutral-600">{s.reference_number}</p>
        <h1 className="font-heading text-[26px] font-medium text-ink">{s.title}</h1>
        <p className="text-sm text-neutral-700">
          {s.status_display} · {s.status === 'held' ? `held ${formatDate(s.actual_date)}` : `planned ${formatDate(s.planned_date)}`}
          {s.location && ` · ${s.location}`}{s.method && ` · ${s.method}`}
        </p>
      </div>
      <TrainingTabs />
      <section className="card space-y-1 p-4 text-sm sm:p-5">
        <p><b>Addresses:</b> {s.requirements.map((r) => r.name).join(', ')}</p>
        {s.intended_outcome && <p><b>Intended outcome:</b> {s.intended_outcome}</p>}
        <p><b>Trainer:</b> {s.trainer_name || '—'}{s.trainer_competence && ` (${s.trainer_competence})`}</p>
        {s.status === 'held' && <p><b>Attendance:</b> {s.attended} of {s.invited}{absent.length > 0 && ` · catch-up needed: ${absent.map((a) => a.user.full_name).join(', ')}`}</p>}
        {s.status === 'held' && <p><b>Effectiveness:</b> {s.effectiveness_display}{s.evaluated_on && ` (${formatDate(s.evaluated_on)})`}{s.effectiveness_note && ` — ${s.effectiveness_note}`}
          {s.effectiveness === 'pending' && s.follow_up_date && ` · due ${formatDate(s.follow_up_date)}`}</p>}
        {s.status === 'cancelled' && <p><b>Cancelled:</b> {s.cancel_reason}</p>}
        {s.status === 'planned' && <p><b>Invited:</b> {s.attendees.map((a) => a.user.full_name).join(', ') || 'nobody yet'}</p>}
      </section>
      {keeper && s.status === 'planned' && <MarkHeld session={s} />}
      {keeper && s.status === 'held' && s.effectiveness === 'pending' && <Effectiveness session={s} />}
      {keeper && s.status === 'planned' && (
        <div className="flex flex-wrap gap-2">
          <input className={cn(input, 'w-auto flex-1')} placeholder="Reason to cancel" aria-label="Cancel reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          <button type="button" className={ghost} disabled={!reason.trim() || cancel.isPending} onClick={() => cancel.mutate(undefined)}>Cancel session</button>
          {cancel.error && <p role="alert" className="w-full text-sm text-red-700">{apiError(cancel.error)}</p>}
        </div>
      )}
    </div>
  );
}

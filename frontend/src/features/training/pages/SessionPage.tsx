import { useState, type ReactNode } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { trainingApi } from '../api/trainingApi';
import SessionForm from '../components/SessionForm';
import { sessionBody, sessionFields, type SessionFields } from '../sessionFields';
import { apiError, ghost, input, label, primary, secondary, sessionDate, today } from '../format';
import { useSession, useTrainingMutation } from '../hooks/useTraining';
import type { SessionDetail } from '../types';

const OPEN = ['not_scheduled', 'planned', 'in_progress', 'deferred'];

function MarkCompleted({ session }: { session: SessionDetail }) {
  const [actual, setActual] = useState(session.planned_date && session.planned_date <= today() && !session.date_is_month ? session.planned_date : today());
  const [followUp, setFollowUp] = useState('');
  const [attendance, setAttendance] = useState<Record<string, string>>({});
  const held = useTrainingMutation(() => trainingApi.markHeld(session.id, { actual_date: actual, follow_up_date: followUp, attendance }));
  const all = session.attendees.length > 0 && session.attendees.every((a) => attendance[a.employee.id]);
  return (
    <section className="card space-y-3 p-4 sm:p-5">
      <p className="kicker">Mark completed</p>
      {session.attendees.length === 0 ? <p className="text-sm text-neutral-700">Add the participants first (Edit).</p> : (
        <>
          <div className="flex flex-wrap gap-3">
            <label><span className={label}>Held on</span>
              <input className={input} type="date" max={today()} value={actual} onChange={(e) => setActual(e.target.value)} /></label>
            <label><span className={label}>Check it is applied at work by</span>
              <input className={input} type="date" min={actual} value={followUp} onChange={(e) => setFollowUp(e.target.value)} /></label>
          </div>
          <ul className="divide-y divide-divider">
            {session.attendees.map((a) => (
              <li key={a.employee.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                <span className="min-w-0 flex-1">{a.employee.name}</span>
                {(['attended', 'absent'] as const).map((v) => (
                  <label key={v} className="flex items-center gap-1.5">
                    <input type="radio" name={`att-${a.employee.id}`} checked={attendance[a.employee.id] === v}
                           onChange={() => setAttendance({ ...attendance, [a.employee.id]: v })} /> {v === 'attended' ? 'Attended' : 'Absent'}
                  </label>
                ))}
              </li>
            ))}
          </ul>
          <p className="text-xs text-neutral-600">Attendees get the training recorded. Their matrix status stays until competence is verified against the criteria; absentees need a catch-up.</p>
          <button type="button" className={primary} disabled={!all || !followUp || held.isPending} onClick={() => held.mutate(undefined)}>Mark completed</button>
        </>
      )}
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

function Cancel({ session }: { session: SessionDetail }) {
  const [reason, setReason] = useState('');
  const cancel = useTrainingMutation(() => trainingApi.cancelSession(session.id, reason));
  return (
    <div className="flex flex-wrap gap-2">
      <input className={cn(input, 'w-auto flex-1')} placeholder="Reason to cancel" aria-label="Cancel reason" value={reason} onChange={(e) => setReason(e.target.value)} />
      <button type="button" className={ghost} disabled={!reason.trim() || cancel.isPending} onClick={() => cancel.mutate(undefined)}>Cancel session</button>
      {cancel.error && <p role="alert" className="w-full text-sm text-red-700">{apiError(cancel.error)}</p>}
    </div>
  );
}

/** Plan a new session: /training/sessions/new[?requirement=]. */
export function NewSessionPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [v, setV] = useState<SessionFields>(() => sessionFields(undefined, params.get('requirement')));
  const create = useTrainingMutation(() => trainingApi.createSession(sessionBody(v)));
  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <h1 className="font-heading text-[26px] font-medium text-ink">Plan a session</h1>
      <SessionForm value={v} onChange={setV} busy={create.isPending} error={create.error} submitLabel="Plan session"
                   onCancel={() => navigate(-1)} onSubmit={() => create.mutate(undefined, { onSuccess: (s) => navigate(`/training/sessions/${s.id}`, { replace: true }) })} />
    </div>
  );
}

/** One item of the plan or delivery record. */
export default function SessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { user } = useAuth();
  const keeper = can.maintainTraining(user);
  const { data: s, isLoading } = useSession(id);
  const [form, setForm] = useState<SessionFields | null>(null);
  const update = useTrainingMutation((v: SessionFields) => trainingApi.updateSession(id, sessionBody(v)));
  const remove = useTrainingMutation(() => trainingApi.removeSession(id));
  const navigate = useNavigate();

  if (isLoading || !s) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  const open = OPEN.includes(s.status);
  const back = `/training?tab=plan${s.programme_year ? `&year=${s.programme_year}` : ''}`;
  const absent = s.attendees.filter((a) => a.attendance === 'absent');
  const row = (t: string, v: ReactNode) => (v ? <p><span className="text-neutral-500">{t}:</span> {v}</p> : null);

  if (form) {
    return (
      <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
        <h1 className="font-heading text-[26px] font-medium text-ink">Edit: {s.title}</h1>
        <SessionForm value={form} onChange={setForm} busy={update.isPending} error={update.error} submitLabel="Save"
                     onCancel={() => setForm(null)} onSubmit={() => update.mutate(form, { onSuccess: () => setForm(null) })} />
      </div>
    );
  }
  return (
    <EntryLayout
      back={[back, 'Plan']}
      eyebrow={s.programme_year ? `${s.programme_year} programme` : 'Training'}
      title={s.title}
      subtitle={`${s.status === 'held' ? 'Held' : 'Planned'} ${sessionDate(s)}${s.location ? ` · ${s.location}` : ''}`}
      chips={(
        <>
          <span className={cn(CHIP, s.status === 'held' && 'border-emerald-600 bg-emerald-50 text-emerald-900', s.status === 'deferred' && 'border-amber-500 bg-amber-50 text-amber-900')}>{s.status_display}</span>
        </>
      )}
      buttons={keeper && open ? (
        <>
          <button type="button" className={secondary} onClick={() => setForm(sessionFields(s))}>Edit</button>
          <button type="button" className={cn(ghost, 'text-red-700 hover:bg-red-50')} disabled={remove.isPending}
                  onClick={() => { if (window.confirm(`Delete "${s.title}" from the plan?`)) remove.mutate(undefined, { onSuccess: () => navigate(back, { replace: true }) }); }}>
            Delete</button>
        </>
      ) : null}
      editing={false}
      errors={[remove.error]}
      main={(
        <>
          <section className="card space-y-1.5 p-4 text-sm sm:p-5">
            {row('Competencies', s.requirements.length ? s.requirements.map((r) => r.name).join(', ') : 'Not linked to a competency')}
            {row('Target group', s.target_group)}
            {row('Intended outcome', s.intended_outcome)}
            {row('Facilitator', s.trainer_name && `${s.trainer_name}${s.trainer_competence ? ` (${s.trainer_competence})` : ''}`)}
            {row('Method', s.method)}
            {row('Budget', s.budget && `GHS ${Number(s.budget).toLocaleString('en-GB')}`)}
            {row('Evidence', s.evidence)}
            {(s.invited !== null || s.attended !== null) && row('Attendance', `${s.attended ?? '—'} of ${s.invited ?? '—'}${s.attendance_by_count ? ' (head count from the workbook)' : ''}${absent.length ? ` · catch-up needed: ${absent.map((a) => a.employee.name).join(', ')}` : ''}`)}
            {s.status === 'held' && row('Effectiveness', `${s.effectiveness_display}${s.evaluated_on ? ` (${formatDate(s.evaluated_on)})` : ''}${s.effectiveness_note ? ` — ${s.effectiveness_note}` : ''}${s.effectiveness === 'pending' && s.follow_up_date ? ` · due ${formatDate(s.follow_up_date)}` : ''}`)}
            {s.status === 'cancelled' && row('Cancelled', s.cancel_reason)}
            {open && row('Participants', s.attendees.map((a) => a.employee.name).join(', ') || 'None yet')}
          </section>
          {keeper && open && <MarkCompleted session={s} />}
          {keeper && s.status === 'held' && s.effectiveness === 'pending' && !s.attendance_by_count && <Effectiveness session={s} />}
          {keeper && open && <Cancel session={s} />}
        </>
      )}
    />
  );
}

import { useState } from 'react';
import { cn } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import { apiError, input, label, primary, secondary } from '../format';
import { useEmployees, useRequirements } from '../hooks/useTraining';
import type { SessionFields } from '../sessionFields';
import { SESSION_STATUS_LABELS, type SessionStatus } from '../types';

const OPEN: SessionStatus[] = ['not_scheduled', 'planned', 'in_progress', 'deferred'];

/** A planned session: what it addresses, when, who runs it and who takes part. */
export default function SessionForm({ value, onChange, onSubmit, onCancel, busy, error, submitLabel }: {
  value: SessionFields; onChange: (v: SessionFields) => void; onSubmit: () => void; onCancel: () => void;
  busy: boolean; error: unknown; submitLabel: string;
}) {
  const { data: reqs } = useRequirements();
  const { data: employees = [] } = useEmployees();
  const [note, setNote] = useState('');
  const [reqQuery, setReqQuery] = useState('');
  const v = value;
  const set = <K extends keyof SessionFields>(k: K, x: SessionFields[K]) => onChange({ ...v, [k]: x });
  const toggle = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  const active = employees.filter((e) => e.roster_status === 'active' || v.invitees.includes(e.id));
  const competencies = (reqs?.requirements ?? []).filter((r) => r.is_active || v.requirements.includes(r.id));
  const shown = competencies.filter((r) => v.requirements.includes(r.id) || !reqQuery
    || `${r.code} ${r.name}`.toLowerCase().includes(reqQuery.toLowerCase()));

  const addGaps = async () => {
    const found = new Set<string>();
    for (const rid of v.requirements) (await trainingApi.gapCandidates(rid)).forEach((e) => found.add(e.id));
    const added = [...found].filter((id) => !v.invitees.includes(id));
    set('invitees', [...v.invitees, ...added]);
    setNote(found.size ? `${added.length} added (gap or not assessed).` : 'Nobody has a gap for these competencies.');
  };

  const text = (k: keyof SessionFields, t: string, opts: { type?: string; placeholder?: string; wide?: boolean } = {}) => (
    <div className={cn(opts.wide && 'sm:col-span-2')}><label className={label} htmlFor={`s-${k}`}>{t}</label>
      <input id={`s-${k}`} type={opts.type ?? 'text'} className={input} placeholder={opts.placeholder} value={v[k] as string}
             onChange={(e) => set(k, e.target.value as never)} /></div>
  );

  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
      <section className="card grid gap-3 p-4 sm:grid-cols-2 sm:p-5">
        {text('title', 'Training topic', { wide: true })}
        {text('planned_date', 'Planned date', { type: 'date' })}
        <div><label className={label} htmlFor="s-status">Status</label>
          <select id="s-status" className={input} value={v.status} onChange={(e) => set('status', e.target.value as SessionStatus)}>
            {OPEN.map((s) => <option key={s} value={s}>{SESSION_STATUS_LABELS[s]}</option>)}
          </select>
          <p className="mt-1 text-xs text-neutral-600">No date: Not scheduled.</p></div>
        {text('target_group', 'Target group', { wide: true })}
        {text('trainer_name', 'Facilitator')}
        {text('trainer_competence', 'Facilitator competence checked', { placeholder: 'Credentials or experience relied on' })}
        {text('location', 'Location')}
        {text('method', 'Method', { placeholder: 'Classroom, on-site demonstration…' })}
        {text('budget', 'Budget (GHS)', { type: 'number' })}
        {text('evidence', 'Evidence to keep', { placeholder: 'Attendance register, certificates…' })}
        <div className="sm:col-span-2"><label className={label} htmlFor="s-outcome">Intended outcome</label>
          <textarea id="s-outcome" rows={2} className={input} value={v.intended_outcome} onChange={(e) => set('intended_outcome', e.target.value)} /></div>
      </section>

      <fieldset className="card space-y-2 p-4 sm:p-5">
        <legend className="kicker px-1">Competencies it addresses ({v.requirements.length})</legend>
        <input type="search" className={cn(input, 'sm:max-w-xs')} placeholder="Find a competency…" aria-label="Find a competency" value={reqQuery} onChange={(e) => setReqQuery(e.target.value)} />
        <div className="grid max-h-56 gap-1 overflow-y-auto sm:grid-cols-2">
          {shown.map((r) => (
            <label key={r.id} className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={v.requirements.includes(r.id)} onChange={() => set('requirements', toggle(v.requirements, r.id))} />
              <span><span className="font-mono text-xs text-neutral-500">{r.code}</span> {r.name}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="card space-y-2 p-4 sm:p-5">
        <legend className="kicker px-1">Participants ({v.invitees.length})</legend>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={secondary} disabled={!v.requirements.length} onClick={() => void addGaps()}>Add employees with gaps</button>
          {note && <span className="text-xs text-neutral-600">{note}</span>}
        </div>
        <div className="grid max-h-56 gap-1 overflow-y-auto sm:grid-cols-2">
          {active.map((e) => (
            <label key={e.id} className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={v.invitees.includes(e.id)} onChange={() => set('invitees', toggle(v.invitees, e.id))} />
              <span>{e.name} <span className="text-xs text-neutral-500">· {e.job_role_name || 'No role'}</span></span>
            </label>
          ))}
        </div>
      </fieldset>

      {!!error && <p role="alert" className="text-sm text-red-700">{apiError(error)}</p>}
      <div className="flex gap-2">
        <button className={primary} disabled={busy || !v.title.trim() || !v.requirements.length}>{submitLabel}</button>
        <button type="button" className={secondary} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

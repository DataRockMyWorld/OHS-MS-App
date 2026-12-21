import { useState } from 'react';
import { Link } from 'react-router-dom';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary } from '@/features/context/format';
import { useRemovePart, useSavePart } from '../hooks';
import { STEP_LABELS, type ObjectiveDetail, type Step } from '../types';
import { STEP_FILL, raiseAction } from '../format';
import { Badge, Reason } from './parts';

function Edit({ s, o, onDone }: { s?: Step; o: ObjectiveDetail; onDone: () => void }) {
  const save = useSavePart('steps', o.id);
  const remove = useRemovePart('steps');
  const [reason, setReason] = useState('');
  const [f, setF] = useState({
    action: s?.action ?? '', status: s?.status ?? 'not_started', due_date: s?.due_date ?? '', timing: s?.timing ?? '',
    responsible: s?.responsible ?? '', progress: s?.progress ?? '', evidence: s?.evidence ?? '',
  });
  const id = (k: string) => `st-${s?.id ?? 'new'}-${k}`;
  const area = (k: 'action' | 'progress' | 'evidence', t: string) => (
    <div className="sm:col-span-2"><label className={label} htmlFor={id(k)}>{t}</label>
      <textarea id={id(k)} rows={2} className={input} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>
  );
  return (
    <form className="grid gap-3 rounded border border-divider bg-canvas/50 p-3 sm:grid-cols-2" onSubmit={(e) => {
      e.preventDefault();
      save.mutate({ id: s?.id, data: { ...f, due_date: f.due_date || null, reason } }, { onSuccess: onDone });
    }}>
      {area('action', 'Action')}
      <div><label className={label} htmlFor={id('status')}>Status</label>
        <select id={id('status')} className={input} value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as Step['status'] })}>
          {Object.entries(STEP_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select></div>
      <div><label className={label} htmlFor={id('due')}>Due date</label>
        <input id={id('due')} type="date" className={input} value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></div>
      <div><label className={label} htmlFor={id('timing')}>Timing</label>
        <input id={id('timing')} className={input} placeholder="e.g. Monthly" value={f.timing} onChange={(e) => setF({ ...f, timing: e.target.value })} /></div>
      <div><label className={label} htmlFor={id('resp')}>Responsible</label>
        <input id={id('resp')} className={input} value={f.responsible} onChange={(e) => setF({ ...f, responsible: e.target.value })} /></div>
      {area('progress', 'Progress')}
      {area('evidence', 'Evidence')}
      {o.year_status === 'approved' && <Reason id={id('reason')} value={reason} onChange={setReason} />}
      {(save.error || remove.error) && <p role="alert" className="text-red-700 sm:col-span-2">{apiError(save.error ?? remove.error)}</p>}
      <div className="flex flex-wrap gap-2 sm:col-span-2"><button className={primary} disabled={save.isPending}>Save step</button>
        <button type="button" className={secondary} onClick={onDone}>Cancel</button>
        {s && <button type="button" className="link ml-auto text-sm" onClick={() => {
          if (window.confirm('Remove this step from the programme? The history is kept.')) remove.mutate({ id: s.id, reason }, { onSuccess: onDone });
        }}>Remove</button>}</div>
    </form>
  );
}

export default function Steps({ o, editable, canRaise }: { o: ObjectiveDetail; editable: boolean; canRaise: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const done = () => setOpen(null);
  return (
    <section className="card space-y-3 p-4 text-sm sm:p-5">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Programme — planned actions</p>
        {editable && open !== 'new' && <button type="button" className="link" onClick={() => setOpen('new')}>Add a step</button>}
      </div>
      <p className="text-xs text-neutral-600">Completing a step is separate from whether it was effective, which the quarterly score records.</p>
      {open === 'new' && <Edit o={o} onDone={done} />}
      {o.steps.length === 0 && <p className="text-neutral-600">No steps listed.</p>}
      <ol className="divide-y divide-divider">
        {o.steps.map((s) => (
          <li key={s.id} className="space-y-1.5 py-3 first:pt-0">
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
              <p className="min-w-0 flex-1 whitespace-pre-line text-ink"><b className="tabular-nums">{s.number}.</b> {s.action}</p>
              <Badge fill={STEP_FILL[s.status]}>{s.status_display}</Badge>
            </div>
            <p className="text-neutral-700">
              {[s.timing, s.responsible].filter(Boolean).join(' · ')}
              {s.due_date && <span className={cn(s.overdue && 'font-semibold text-red-700')}>{(s.timing || s.responsible) && ' · '}due {formatDate(s.due_date)}{s.overdue && ' (overdue)'}</span>}
            </p>
            {s.progress && <p className="text-neutral-700"><span className="text-neutral-500">Progress:</span> {s.progress}</p>}
            {s.evidence && <p className="text-neutral-700"><span className="text-neutral-500">Evidence:</span> {s.evidence}</p>}
            {open === s.id ? <Edit s={s} o={o} onDone={done} /> : (
              <p className="flex gap-4">
                {editable && <button type="button" className="link" onClick={() => setOpen(s.id)}>Update</button>}
                {canRaise && <Link className="link" to={raiseAction(o.id, s.action)}>Raise action</Link>}
              </p>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

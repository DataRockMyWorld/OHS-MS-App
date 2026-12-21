import { useState } from 'react';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '@/features/context/format';
import { useMeasure, usePiFigure, useRemovePart, useSavePart } from '../hooks';
import {
  PERIODS, RESULT_LABELS, RULE_LABELS, SOURCE_LABELS, UNIT_LABELS, figure, periodLabel, started, type Indicator, type ObjectiveDetail,
} from '../types';
import { RESULT_FILL } from '../format';
import { Badge, Reason } from './parts';

/** Record an actual. PI indicators start from the tracker's figure, which HSE confirms. */
function Figure({ i, o, onDone }: { i: Indicator; o: ObjectiveDetail; onDone: () => void }) {
  const measure = useMeasure(i.id);
  const open = PERIODS.filter(([, , month]) => started(o.year, month));
  const quarters = open.filter(([c]) => c.startsWith('Q'));
  const [period, setPeriod] = useState(o.scored_quarterly ? quarters[quarters.length - 1]?.[0] ?? 'YTD' : 'YTD');
  const [form, setForm] = useState({ value: '', as_of: '', evidence: '', note: '' });
  const tracked = i.source === 'pi_accepted';
  const { data: pi, isFetching } = usePiFigure(i.id, period, tracked && open.length > 0);
  if (!open.length) {
    return <p className="rounded border border-divider bg-canvas/50 p-3 text-neutral-700">{o.year} has not started, so there are no figures to record yet.{' '}
      <button type="button" className="link" onClick={onDone}>OK</button></p>;
  }
  const value = form.value || (tracked && pi ? String(pi.value) : '');
  return (
    <form className="grid gap-3 rounded border border-divider bg-canvas/50 p-3 sm:grid-cols-3" onSubmit={(e) => {
      e.preventDefault();
      measure.mutate({ period, value, as_of: form.as_of || null, evidence: form.evidence, note: form.note }, { onSuccess: onDone });
    }}>
      <div><label className={label} htmlFor={`fp-${i.id}`}>For</label>
        <select id={`fp-${i.id}`} className={input} value={period} onChange={(e) => { setPeriod(e.target.value); setForm({ ...form, value: '' }); }}>
          {open.map(([c, t]) => <option key={c} value={c}>{t}</option>)}
        </select></div>
      <div><label className={label} htmlFor={`fv-${i.id}`}>Actual{i.unit === 'percent' ? ' (%)' : ` (${i.unit_display.toLowerCase()})`}</label>
        <input id={`fv-${i.id}`} type="number" step="any" className={input} value={value} onChange={(e) => setForm({ ...form, value: e.target.value })} /></div>
      <div><label className={label} htmlFor={`fa-${i.id}`}>As of</label>
        <input id={`fa-${i.id}`} type="date" max={today()} className={input} value={form.as_of} onChange={(e) => setForm({ ...form, as_of: e.target.value })} />
        <p className="mt-1 text-xs text-neutral-600">Blank: the period’s end, or today.</p></div>
      {tracked && (
        <p className="text-neutral-700 sm:col-span-3">
          {isFetching ? 'Reading the PI tracker…' : pi
            ? <>PI tracker: <b>{pi.value}%</b>, {pi.credited} accepted of {pi.target} targeted{pi.to_date && ' so far'}. Each member counts up to their own target. Saving another figure needs a note.</>
            : 'The PI tracker has no targets for this period, so it gives no figure. Set PI targets, or enter a figure and explain its source.'}
        </p>
      )}
      <div className="sm:col-span-3"><label className={label} htmlFor={`fe-${i.id}`}>Evidence</label>
        <input id={`fe-${i.id}`} className={input} value={form.evidence} placeholder={tracked ? 'Blank: the PI tracker' : i.evidence_source || 'Report, record or file reference'}
               onChange={(e) => setForm({ ...form, evidence: e.target.value })} /></div>
      <div className="sm:col-span-3"><label className={label} htmlFor={`fn-${i.id}`}>Note</label>
        <input id={`fn-${i.id}`} className={input} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></div>
      {measure.error && <p role="alert" className="text-red-700 sm:col-span-3">{apiError(measure.error)}</p>}
      <div className="flex gap-2 sm:col-span-3"><button className={primary} disabled={measure.isPending || !value}>{tracked && pi && Number(value) === pi.value ? 'Confirm figure' : 'Save figure'}</button>
        <button type="button" className={secondary} onClick={onDone}>Cancel</button></div>
    </form>
  );
}

function Edit({ i, o, onDone }: { i?: Indicator; o: ObjectiveDetail; onDone: () => void }) {
  const save = useSavePart('indicators', o.id);
  const remove = useRemovePart('indicators');
  const [reason, setReason] = useState('');
  const [f, setF] = useState({
    name: i?.name ?? '', target: i?.target?.toString() ?? '', unit: i?.unit ?? 'percent', rule: i?.rule ?? '>=', source: i?.source ?? 'manual',
    period_note: i?.period_note ?? '', evidence_source: i?.evidence_source ?? '', notes: i?.notes ?? '', reference_label: i?.reference_label ?? '',
    override: i?.override ?? '', override_reason: i?.override_reason ?? '',
  });
  const id = (k: string) => `in-${i?.id ?? 'new'}-${k}`;
  const text = (k: keyof typeof f, t: string, wide = false, help = '') => (
    <div className={cn(wide && 'sm:col-span-2')}><label className={label} htmlFor={id(k)}>{t}</label>
      <input id={id(k)} className={input} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
      {help && <p className="mt-1 text-xs text-neutral-600">{help}</p>}</div>
  );
  const pick = (k: keyof typeof f, t: string, options: Record<string, string>, blank?: string) => (
    <div><label className={label} htmlFor={id(k)}>{t}</label>
      <select id={id(k)} className={input} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}>
        {blank && <option value="">{blank}</option>}
        {Object.entries(options).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select></div>
  );
  return (
    <form className="grid gap-3 rounded border border-divider bg-canvas/50 p-3 sm:grid-cols-2" onSubmit={(e) => {
      e.preventDefault();
      save.mutate({ id: i?.id, data: { ...f, target: f.target || null, reason } }, { onSuccess: onDone });
    }}>
      {text('name', 'Indicator', true)}
      {pick('rule', 'Rule', RULE_LABELS)}
      {text('target', 'Target', false, 'A percentage as 95, not 0.95. Blank: not scored.')}
      {pick('unit', 'Unit', UNIT_LABELS)}
      {pick('source', 'Figure from', SOURCE_LABELS)}
      {text('period_note', 'Period')}
      {text('evidence_source', 'Evidence source')}
      {text('notes', 'Notes', true)}
      {text('reference_label', 'Context figure label', true, 'Only for a figure shown for context and not assessed, e.g. last year’s count.')}
      {pick('override', 'Assessment', RESULT_LABELS, 'Calculated from target and actual')}
      {f.override && text('override_reason', 'Reason for setting the assessment')}
      {o.year_status === 'approved' && <Reason id={id('reason')} value={reason} onChange={setReason} />}
      {(save.error || remove.error) && <p role="alert" className="text-red-700 sm:col-span-2">{apiError(save.error ?? remove.error)}</p>}
      <div className="flex flex-wrap gap-2 sm:col-span-2"><button className={primary} disabled={save.isPending}>Save indicator</button>
        <button type="button" className={secondary} onClick={onDone}>Cancel</button>
        {i && <button type="button" className="link ml-auto text-sm" onClick={() => {
          if (window.confirm(`Remove “${i.name}” and its figures from the objective? The history is kept.`)) remove.mutate({ id: i.id, reason }, { onSuccess: onDone });
        }}>Remove</button>}</div>
    </form>
  );
}

export default function Indicators({ o, editable }: { o: ObjectiveDetail; editable: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const done = () => setOpen(null);
  return (
    <section className="card space-y-3 p-4 text-sm sm:p-5">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Indicators — target versus actual</p>
        {editable && open !== 'new' && <button type="button" className="link" onClick={() => setOpen('new')}>Add an indicator</button>}
      </div>
      {open === 'new' && <Edit o={o} onDone={done} />}
      {o.indicators.length === 0 && <p className="text-neutral-600">No indicator yet. Add how the target is measured.</p>}
      <ul className="divide-y divide-divider">
        {o.indicators.map((i) => (
          <li key={i.id} className="space-y-2 py-3 first:pt-0">
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
              <p className="min-w-0 flex-1 font-medium text-ink">{i.name}</p>
              <Badge fill={RESULT_FILL[i.result]}>{i.result_display}</Badge>
            </div>
            <p className="tabular-nums text-neutral-700">
              Target {i.target === null ? 'not set' : `${i.rule === '>=' ? '≥' : i.rule === '<=' ? '≤' : '<'} ${figure(i.target, i.unit)}`}
              {' · '}Actual {i.actual ? <><b>{figure(i.actual.value, i.unit)}</b> ({periodLabel(i.actual.period)}, {formatDate(i.actual.as_of)})</> : 'not recorded'}
              {i.period_note && ` · ${i.period_note}`}{i.source === 'pi_accepted' && ' · from the PI tracker'}
            </p>
            {i.override && <p className="text-neutral-700">Set by HSE; the calculation gives “{i.calculated_display}”. Reason: {i.override_reason}</p>}
            {i.notes && <p className="text-xs text-neutral-600">{i.notes}</p>}
            {i.measurements.length > 0 && (
              <details>
                <summary className="cursor-pointer text-xs text-accent-700">{i.measurements.length === 1 ? '1 recorded figure' : `${i.measurements.length} recorded figures`}</summary>
                <ul className="mt-1 space-y-1 text-xs text-neutral-700">
                  {i.measurements.map((m) => (
                    <li key={m.id}>
                      <b>{periodLabel(m.period)}</b>: {figure(m.value, i.unit)}{!i.reference_label && i.target !== null && `, ${m.result_display.toLowerCase()}`} · as of {formatDate(m.as_of)} · {m.evidence}
                      {m.note && ` · ${m.note}`} · {m.recorded_by}
                      {m.tracker_now !== undefined && m.tracker_now !== m.value && (
                        <span className="text-amber-800"> · the PI tracker now gives {m.tracker_now === null ? 'no figure' : `${m.tracker_now}%`}</span>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {editable && open !== `f${i.id}` && open !== `e${i.id}` && (
              <p className="flex gap-4"><button type="button" className="link" onClick={() => setOpen(`f${i.id}`)}>Record a figure</button>
                <button type="button" className="link" onClick={() => setOpen(`e${i.id}`)}>Edit</button></p>
            )}
            {open === `f${i.id}` && <Figure i={i} o={o} onDone={done} />}
            {open === `e${i.id}` && <Edit i={i} o={o} onDone={done} />}
          </li>
        ))}
      </ul>
    </section>
  );
}

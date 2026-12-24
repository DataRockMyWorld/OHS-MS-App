import { useState, type ReactNode } from 'react';
import Modal from '@/components/ui/Modal';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import { apiError, CELL, cellNotes, ghost, input, label, openBlob, primary, secondary, today } from '../format';
import { useRecord, useTrainingMutation } from '../hooks/useTraining';
import { COMPETENCE_LABELS, LEVEL_LABELS, METHOD_LABELS, type CompetenceState, type RecordDetail } from '../types';

type Step = (step: string, fields: Record<string, string | null>, file?: File | null) => void;

function Box({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2 border-t border-divider pt-3">
      <p className="kicker">{title}</p>
      {children}
    </section>
  );
}

function FileInput({ onChange }: { onChange: (f: File | null) => void }) {
  return <input type="file" accept="application/pdf,image/*" aria-label="Evidence file" className="block text-sm"
                onChange={(e) => onChange(e.target.files?.[0] ?? null)} />;
}

function Completion({ detail, run, busy }: { detail: RecordDetail; run: Step; busy: boolean }) {
  const [v, setV] = useState({ completed_on: today(), evidence_reference: '', valid_until: '' });
  const [file, setFile] = useState<File | null>(null);
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      <label><span className={label}>Completed on</span>
        <input className={input} type="date" max={today()} value={v.completed_on} onChange={(e) => setV({ ...v, completed_on: e.target.value })} /></label>
      <label><span className={label}>Certificate / evidence</span>
        <input className={input} placeholder="Certificate no., attendance register…" value={v.evidence_reference}
               onChange={(e) => setV({ ...v, evidence_reference: e.target.value })} /></label>
      <label><span className={label}>Expiry (optional)</span>
        <input className={input} type="date" value={v.valid_until} onChange={(e) => setV({ ...v, valid_until: e.target.value })} />
        {!!detail.requirement.validity_months && (
          <span className="mt-1 block text-xs text-neutral-600">Blank: refresher {detail.requirement.validity_months} months after the evidence</span>
        )}</label>
      <label><span className={label}>File (optional)</span><FileInput onChange={setFile} /></label>
      <button type="button" className={cn(secondary, 'sm:col-span-2 sm:justify-self-start')} disabled={busy}
              onClick={() => run('completion', { ...v, valid_until: v.valid_until || null }, file)}>Record training</button>
      <p className="text-xs text-neutral-600 sm:col-span-2">Attendance does not close a gap: competence is verified against the criteria.</p>
    </div>
  );
}

function Assessment({ detail, run, busy }: { detail: RecordDetail; run: Step; busy: boolean }) {
  const r = detail.record;
  const [state, setState] = useState<CompetenceState>('verified');
  const [v, setV] = useState({
    assessed_on: today(), assessor_name: '', method: 'practical',
    assessment_notes: '', gap_action: '', action_owner: '', action_due: '', restrictions: r?.restrictions ?? '',
  });
  const [file, setFile] = useState<File | null>(null);
  const set = (k: keyof typeof v, value: string) => setV({ ...v, [k]: value });
  return (
    <div className="space-y-2">
      <label className="block"><span className={label}>Result</span>
        <select className={input} value={state} onChange={(e) => setState(e.target.value as CompetenceState)}>
          {(['verified', 'gap', 'supervised'] as CompetenceState[]).map((s) => <option key={s} value={s}>{COMPETENCE_LABELS[s]}</option>)}
        </select></label>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <input className={input} type="date" max={today()} aria-label="Assessed on" value={v.assessed_on} onChange={(e) => set('assessed_on', e.target.value)} />
        <input className={input} placeholder="Assessor" aria-label="Assessor" value={v.assessor_name} onChange={(e) => set('assessor_name', e.target.value)} />
        <select className={input} aria-label="Method" value={v.method} onChange={(e) => set('method', e.target.value)}>
          {Object.entries(METHOD_LABELS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </div>
      <textarea className={cn(input, 'min-h-[56px]')} placeholder="Observed performance against the criteria"
                aria-label="Assessment notes" value={v.assessment_notes} onChange={(e) => set('assessment_notes', e.target.value)} />
      {state === 'gap' && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <input className={cn(input, 'sm:col-span-3')} placeholder="Development action (training, coaching, supervised practice…)"
                 aria-label="Development action" value={v.gap_action} onChange={(e) => set('gap_action', e.target.value)} />
          <input className={input} placeholder="Owner" aria-label="Action owner" value={v.action_owner} onChange={(e) => set('action_owner', e.target.value)} />
          <input className={input} type="date" aria-label="Reassess by" value={v.action_due} onChange={(e) => set('action_due', e.target.value)} />
        </div>
      )}
      {(state === 'supervised' || state === 'gap') && (
        <input className={input} placeholder="Supervisor and limits, e.g. only with a senior technician present"
               aria-label="Restrictions" value={v.restrictions} onChange={(e) => set('restrictions', e.target.value)} />
      )}
      <FileInput onChange={setFile} />
      <button type="button" className={secondary} disabled={busy} onClick={() => run('assessment', {
        state, ...v, assessed_on: v.assessed_on || null, action_due: v.action_due || null,
      }, file)}>Record assessment</button>
    </div>
  );
}

function Applicability({ detail, run, busy }: { detail: RecordDetail; run: Step; busy: boolean }) {
  const [reason, setReason] = useState('');
  const conditional = detail.cell.level === 'C';
  const outside = detail.cell.status === 'not_required';
  if (detail.override) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="min-w-0 flex-1">{detail.override.applies === 'not_applicable' ? 'N/A' : 'Required (assigned)'}: {detail.override.reason}</span>
        <button type="button" className={ghost} disabled={busy} onClick={() => run('applicability', { applies: null, reason: '' })}>Back to role matrix</button>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap gap-2">
      <input className={cn(input, 'w-auto flex-1')} aria-label="Reason"
             placeholder={outside ? 'Why it is assigned, e.g. activity or customer requirement' : conditional ? 'Assigned activity, or why it does not apply' : 'Why it does not apply to this employee'}
             value={reason} onChange={(e) => setReason(e.target.value)} />
      {(conditional || outside) && (
        <button type="button" className={secondary} disabled={busy || !reason.trim()}
                onClick={() => run('applicability', { applies: 'applies', reason })}>Assign</button>
      )}
      {!outside && (
        <button type="button" className={ghost} disabled={busy || !reason.trim()}
                onClick={() => run('applicability', { applies: 'not_applicable', reason })}>Mark N/A</button>
      )}
    </div>
  );
}

/** One employee × one competency: training evidence and verified competence kept apart. */
export default function RecordPanel({ employeeId, requirementId, onClose }: { employeeId: string; requirementId: string; onClose: () => void }) {
  const { user } = useAuth();
  const keeper = can.maintainTraining(user);
  const { data: detail, isLoading } = useRecord(employeeId, requirementId);
  const step = useTrainingMutation(({ name, fields, file }: { name: string; fields: Record<string, string | null>; file?: File | null }) =>
    trainingApi.step(employeeId, requirementId, name, fields, file));
  const run: Step = (name, fields, file) => step.mutate({ name, fields, file });

  const title = detail ? `${detail.employee.name} · ${detail.requirement.name}` : 'Loading…';
  const r = detail?.record;
  return (
    <Modal isOpen onClose={onClose} title={title} size="lg">
      {isLoading || !detail ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <div className="space-y-3 text-sm">
          <p className="text-xs text-neutral-600">
            {detail.requirement.category_display}{detail.requirement.critical && ' · critical'}
            {detail.cell.level ? ` · ${LEVEL_LABELS[detail.cell.level]} for ${detail.employee.job_role_name}` : ' · not in the role matrix for this role'}
            {detail.requirement.validity_months ? ` · refresher ${detail.requirement.validity_months} months` : ''}
          </p>
          {detail.requirement.criteria && <p className="text-neutral-700"><span className="text-neutral-500">Verification criteria:</span> {detail.requirement.criteria}</p>}
          <p className={cn('font-medium', CELL[detail.cell.status].tone)}>
            {CELL[detail.cell.status].symbol} {CELL[detail.cell.status].word || 'Not required'}
            {cellNotes(detail.cell).length > 0 && <span className="font-normal"> · {cellNotes(detail.cell).join(' · ')}</span>}
          </p>
          {r && (
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs text-neutral-700">
              {r.completed_on && <><dt className="text-neutral-500">Training</dt><dd>{formatDate(r.completed_on)}{r.provider && ` · ${r.provider}`}{r.evidence_reference && ` · ${r.evidence_reference}`}</dd></>}
              {r.assessed_on && <><dt className="text-neutral-500">Assessed</dt><dd>{formatDate(r.assessed_on)}{r.assessor_name && ` by ${r.assessor_name}`}{r.assessment_method_display && ` · ${r.assessment_method_display}`}</dd></>}
              {r.valid_until && <><dt className="text-neutral-500">Refresher due</dt><dd>{formatDate(r.valid_until)}</dd></>}
              {r.source && <><dt className="text-neutral-500">Source</dt><dd>{r.source}</dd></>}
            </dl>
          )}
          {r?.restrictions && <p className="rounded border border-amber-400 bg-amber-50 px-2 py-1.5 text-amber-900">Restrictions: {r.restrictions}</p>}
          {r?.gap_action && r.competence_state === 'gap' && (
            <p>Development: {r.gap_action}{r.action_owner && ` · ${r.action_owner}`}{r.action_due && ` · due ${formatDate(r.action_due)}`}</p>
          )}
          {step.error && <p role="alert" className="text-red-700">{apiError(step.error)}</p>}

          {keeper && (
            <>
              {!['not_applicable', 'not_required', 'conditional'].includes(detail.cell.status) && (
                <>
                  <Box title="Training or evidence"><Completion detail={detail} run={run} busy={step.isPending} /></Box>
                  <Box title="Competence assessment"><Assessment key={r?.updated_at} detail={detail} run={run} busy={step.isPending} /></Box>
                </>
              )}
              {(detail.cell.status !== 'not_required' || !detail.record) && (
                <Box title={detail.cell.status === 'not_required' ? 'Assign to this employee' : detail.cell.level === 'C' ? 'Assigned to this employee?' : 'Applies to this employee?'}>
                  <Applicability detail={detail} run={run} busy={step.isPending} />
                </Box>
              )}
            </>
          )}

          <Box title={`History (${r?.events.length ?? 0})`}>
            <ol className="space-y-1.5">
              {(r?.events ?? []).map((e) => (
                <li key={e.id} className="text-xs text-neutral-700">
                  <b className="text-ink">{e.kind_display}</b> · {e.actor} · {formatDateTime(e.created_at)} — {e.summary}
                  {e.has_file && (
                    <> · <button type="button" className="link" onClick={async () => openBlob(await trainingApi.evidence(e.id), e.file_name)}>{e.file_name}</button></>
                  )}
                </li>
              ))}
            </ol>
          </Box>
          {!keeper && <button type="button" className={primary} onClick={onClose}>Close</button>}
        </div>
      )}
    </Modal>
  );
}

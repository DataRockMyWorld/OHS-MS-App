import { useState } from 'react';
import Modal from '@/components/ui/Modal';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import { apiError, cellText, cellTone, ghost, input, label, openBlob, primary, secondary, today } from '../format';
import { useRecord, useTrainingMutation } from '../hooks/useTraining';
import { COMPETENCE_LABELS, METHOD_LABELS, type CompetenceState, type RecordDetail } from '../types';

type Step = (step: string, fields: Record<string, string | null>, file?: File | null) => void;

function Box({ title, children }: { title: string; children: React.ReactNode }) {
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
  const licence = detail.requirement.kind === 'licence';
  const [v, setV] = useState({ completed_on: today(), evidence_reference: '', valid_until: '' });
  const [file, setFile] = useState<File | null>(null);
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      <label><span className={label}>{licence ? 'Checked on' : 'Completed on'}</span>
        <input className={input} type="date" max={today()} value={v.completed_on} onChange={(e) => setV({ ...v, completed_on: e.target.value })} /></label>
      <label><span className={label}>Evidence reference</span>
        <input className={input} placeholder="Certificate no., register page…" value={v.evidence_reference}
               onChange={(e) => setV({ ...v, evidence_reference: e.target.value })} /></label>
      <label><span className={label}>{licence ? 'Expires on' : 'Valid until (optional)'}</span>
        <input className={input} type="date" value={v.valid_until} onChange={(e) => setV({ ...v, valid_until: e.target.value })} />
        {!licence && detail.requirement.validity_months && (
          <span className="mt-1 block text-xs text-neutral-600">Default: {detail.requirement.validity_months} months from completion</span>
        )}</label>
      <label><span className={label}>File (optional)</span><FileInput onChange={setFile} /></label>
      <button type="button" className={cn(secondary, 'sm:col-span-2 sm:justify-self-start')} disabled={busy}
              onClick={() => run('completion', { ...v, valid_until: v.valid_until || null }, file)}>
        Record {licence ? 'evidence' : 'completion'}
      </button>
      {detail.requirement.requires_assessment && (
        <p className="text-xs text-neutral-600 sm:col-span-2">Completion is not competence: this requirement also needs an assessment.</p>
      )}
    </div>
  );
}

function Assessment({ detail, run, busy }: { detail: RecordDetail; run: Step; busy: boolean }) {
  const r = detail.record;
  const [state, setState] = useState<CompetenceState>('verified');
  const [v, setV] = useState({
    assessed_on: today(), assessor_name: '', method: detail.requirement.kind === 'practical' ? 'practical' : 'written',
    assessment_notes: '', gap_action: '', action_owner: '', action_due: '', restrictions: r?.restrictions ?? '',
  });
  const [file, setFile] = useState<File | null>(null);
  const set = (k: keyof typeof v, value: string) => setV({ ...v, [k]: value });
  return (
    <div className="space-y-2">
      <label className="block"><span className={label}>Result</span>
        <select className={input} value={state} onChange={(e) => setState(e.target.value as CompetenceState)}>
          {(['verified', 'gap', 'supervised', 'not_assessed'] as CompetenceState[]).map((s) => <option key={s} value={s}>{COMPETENCE_LABELS[s]}</option>)}
        </select></label>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <input className={input} type="date" max={today()} aria-label="Assessed on" value={v.assessed_on} onChange={(e) => set('assessed_on', e.target.value)} />
        <input className={input} placeholder="Assessor" aria-label="Assessor" value={v.assessor_name} onChange={(e) => set('assessor_name', e.target.value)} />
        <select className={input} aria-label="Method" value={v.method} onChange={(e) => set('method', e.target.value)}>
          {Object.entries(METHOD_LABELS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </div>
      <textarea className={cn(input, 'min-h-[56px]')} placeholder="Observed performance, conditions, critical steps checked"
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
      <p className="text-xs text-neutral-600">
        Every safety-critical step must be met; an overall score can’t offset a failed critical step (HSP-720 §8).
      </p>
      <button type="button" className={secondary} disabled={busy} onClick={() => run('assessment', {
        state, ...v, assessed_on: v.assessed_on || null, action_due: v.action_due || null,
      }, file)}>Record assessment</button>
    </div>
  );
}

function Authorization({ detail, run, busy }: { detail: RecordDetail; run: Step; busy: boolean }) {
  const r = detail.record;
  const [v, setV] = useState({ authorized_by_name: '', authorized_on: today(), scope: '' });
  const [reason, setReason] = useState('');
  const [file, setFile] = useState<File | null>(null);
  if (r?.authorized_on) {
    return (
      <div className="space-y-2 text-sm">
        <p>Authorized by {r.authorized_by_name} on {formatDate(r.authorized_on)}: {r.authorization_scope}</p>
        <div className="flex flex-wrap gap-2">
          <input className={cn(input, 'w-auto flex-1')} placeholder="Reason to withdraw" aria-label="Withdrawal reason"
                 value={reason} onChange={(e) => setReason(e.target.value)} />
          <button type="button" className={ghost} disabled={busy || !reason.trim()} onClick={() => run('revoke', { reason })}>Withdraw</button>
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <input className={input} placeholder="Authorized by (Operations)" aria-label="Authorized by" value={v.authorized_by_name}
               onChange={(e) => setV({ ...v, authorized_by_name: e.target.value })} />
        <input className={input} type="date" max={today()} aria-label="Authorized on" value={v.authorized_on}
               onChange={(e) => setV({ ...v, authorized_on: e.target.value })} />
      </div>
      <input className={input} placeholder="Tasks and limits covered" aria-label="Authorization scope" value={v.scope}
             onChange={(e) => setV({ ...v, scope: e.target.value })} />
      <FileInput onChange={setFile} />
      <button type="button" className={secondary} disabled={busy} onClick={() => run('authorize', v, file)}>Record authorization</button>
      {detail.requirement.requires_assessment && detail.record?.competence_state !== 'verified' && (
        <p className="text-xs text-neutral-600">Needs verified competence first.</p>
      )}
    </div>
  );
}

function Applicability({ detail, run, busy }: { detail: RecordDetail; run: Step; busy: boolean }) {
  const [reason, setReason] = useState('');
  if (detail.override) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="min-w-0 flex-1">{detail.override.applies === 'not_applicable' ? 'Not applicable' : 'Added for this worker'}: {detail.override.reason}</span>
        <button type="button" className={ghost} disabled={busy} onClick={() => run('applicability', { applies: null, reason: '' })}>Back to role default</button>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap gap-2">
      <input className={cn(input, 'w-auto flex-1')} placeholder="Why it doesn't apply to this worker" aria-label="Not applicable reason"
             value={reason} onChange={(e) => setReason(e.target.value)} />
      <button type="button" className={ghost} disabled={busy || !reason.trim()}
              onClick={() => run('applicability', { applies: 'not_applicable', reason })}>Mark not applicable</button>
    </div>
  );
}

/** One worker × one requirement: training, competence and authorization kept apart. */
export default function RecordPanel({ userId, requirementId, onClose }: { userId: string; requirementId: string; onClose: () => void }) {
  const { user } = useAuth();
  const keeper = can.maintainTraining(user);
  const { data: detail, isLoading } = useRecord(userId, requirementId);
  const step = useTrainingMutation(({ name, fields, file }: { name: string; fields: Record<string, string | null>; file?: File | null }) =>
    trainingApi.step(userId, requirementId, name, fields, file));
  const run: Step = (name, fields, file) => step.mutate({ name, fields, file });

  const title = detail ? `${detail.worker.full_name} · ${detail.requirement.name}` : 'Loading…';
  return (
    <Modal isOpen onClose={onClose} title={title} size="lg">
      {isLoading || !detail ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <div className="space-y-3 text-sm">
          <p className="text-xs text-neutral-600">
            {detail.requirement.kind_display}{detail.requirement.critical && ' · critical'}
            {detail.requirement.source && ` · ${detail.requirement.source}`}
          </p>
          {detail.requirement.criteria && <p className="whitespace-pre-wrap text-neutral-700">{detail.requirement.criteria}</p>}
          {(() => {
            const t = cellText(detail.cell);
            return (
              <p className={cn('font-medium', cellTone(detail.cell))}>
                {t.symbol} {t.text}{t.detail.length > 0 && ` · ${t.detail.join(' · ')}`}
              </p>
            );
          })()}
          {detail.record?.restrictions && <p className="rounded border border-amber-400 bg-amber-50 px-2 py-1.5 text-amber-900">Restrictions: {detail.record.restrictions}</p>}
          {detail.record?.gap_action && detail.record.competence_state === 'gap' && (
            <p>Development: {detail.record.gap_action}{detail.record.action_owner && ` · ${detail.record.action_owner}`} · due {formatDate(detail.record.action_due)}</p>
          )}
          {step.error && <p role="alert" className="text-red-700">{apiError(step.error)}</p>}

          {keeper && detail.cell.status !== 'not_required' && (
            <>
              {detail.cell.status !== 'not_applicable' && (
                <>
                  <Box title={detail.requirement.kind === 'licence' ? 'Evidence' : 'Training completed'}><Completion detail={detail} run={run} busy={step.isPending} /></Box>
                  {detail.requirement.requires_assessment && <Box title="Competence assessment"><Assessment key={detail.record?.updated_at} detail={detail} run={run} busy={step.isPending} /></Box>}
                  {detail.requirement.requires_authorization && <Box title="Authorization for independent work"><Authorization detail={detail} run={run} busy={step.isPending} /></Box>}
                </>
              )}
              <Box title="Applies to this worker?"><Applicability detail={detail} run={run} busy={step.isPending} /></Box>
            </>
          )}

          <Box title={`History (${detail.record?.events.length ?? 0})`}>
            <ol className="space-y-1.5">
              {(detail.record?.events ?? []).map((e) => (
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

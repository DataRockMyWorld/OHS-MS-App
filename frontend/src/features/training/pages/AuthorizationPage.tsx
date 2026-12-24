import { useState, type ReactNode } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { trainingApi } from '../api/trainingApi';
import { AUTH_STATUS_TONE, input, label, openBlob, primary, secondary, today } from '../format';
import { useAuthorization, useAuthorizations, useEmployees, useTrainingMutation } from '../hooks/useTraining';
import type { Authorization } from '../types';

const FIELDS = [
  'employee', 'task', 'scope', 'assessment_ref', 'assessment_date', 'assessor', 'rating', 'critical_result', 'hse_verification',
  'hse_reviewer', 'hse_date', 'decision', 'approver', 'authorization_date', 'authorization_ref', 'reassessment_due',
  'annual_review_due', 'credential_expiry', 'evidence_ref', 'restrictions',
] as const;
type Form = Record<(typeof FIELDS)[number], string>;
const DATES = new Set(['assessment_date', 'hse_date', 'authorization_date', 'reassessment_due', 'annual_review_due', 'credential_expiry']);

function toForm(a?: Authorization, copy = false): Form {
  const f = Object.fromEntries(FIELDS.map((k) => [k, ''])) as Form;
  f.decision = 'Pending';
  if (!a) return f;
  f.employee = a.employee.id;
  f.task = a.task.id;
  f.scope = a.scope;
  // A new decision keeps the assessment and HSE verification it rests on; the decision itself starts blank.
  const fresh = copy ? ['decision', 'approver', 'authorization_date', 'authorization_ref'] : [];
  for (const k of FIELDS) {
    if (k === 'employee' || k === 'task' || k === 'scope' || fresh.includes(k)) continue;
    f[k] = (a[k as keyof Authorization] as string | null) ?? '';
  }
  return f;
}

function Group({ title, children, note }: { title: string; children: ReactNode; note?: string }) {
  return (
    <section className="card grid gap-3 p-4 sm:grid-cols-3 sm:p-5">
      <p className="kicker sm:col-span-3">{title}</p>
      {children}
      {note && <p className="text-xs text-neutral-600 sm:col-span-3">{note}</p>}
    </section>
  );
}

function View({ a }: { a: Authorization }) {
  const row = (t: string, v: ReactNode) => <div><dt className="text-xs text-neutral-500">{t}</dt><dd>{v || '—'}</dd></div>;
  const d = (v: string | null) => (v ? formatDate(v) : '');
  return (
    <>
      <section className="card grid gap-3 p-4 text-sm sm:grid-cols-3 sm:p-5">
        <p className="kicker sm:col-span-3">Assessment (GPS-HRF-720-007)</p>
        {row('Assessment ref', a.assessment_ref)}{row('Assessed on', d(a.assessment_date))}{row('Assessor', a.assessor)}
        {row('Overall rating', a.rating)}{row('Critical criteria', a.critical_result)}{row('Evidence', a.evidence_ref)}
      </section>
      <section className="card grid gap-3 p-4 text-sm sm:grid-cols-3 sm:p-5">
        <p className="kicker sm:col-span-3">HSE verification and Operations decision</p>
        {row('HSE verification', a.hse_verification)}{row('HSE reviewer', a.hse_reviewer)}{row('Verified on', d(a.hse_date))}
        {row('Decision', a.decision)}{row('Approver', a.approver)}{row('Decision date', d(a.authorization_date))}
        {row('Authorization ref', a.authorization_ref)}
      </section>
      <section className="card grid gap-3 p-4 text-sm sm:grid-cols-3 sm:p-5">
        <p className="kicker sm:col-span-3">Reviews</p>
        {row('Risk reassessment due', d(a.reassessment_due))}{row('Annual review due', d(a.annual_review_due))}{row('Credential expiry', d(a.credential_expiry))}
        <div className="sm:col-span-3">{row('Restrictions / supervision', a.restrictions)}</div>
        {a.has_file && (
          <div className="sm:col-span-3">
            <button type="button" className="link text-sm" onClick={async () => openBlob(await trainingApi.authorizationFile(a.id), a.file_name)}>{a.file_name}</button>
          </div>
        )}
      </section>
    </>
  );
}

/** One row of the Authorization Register (GPS-HRF-720-009): assessed, verified by HSE, decided by Operations. */
export default function AuthorizationPage() {
  const { id = '' } = useParams<{ id: string }>();
  const isNew = id === 'new';
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const keeper = can.maintainTraining(user);
  const { data: a, isLoading } = useAuthorization(isNew ? '' : id);
  const { data: from } = useAuthorization(isNew ? params.get('from') ?? '' : '');
  const { data: list } = useAuthorizations();
  const { data: employees = [] } = useEmployees();
  const [form, setForm] = useState<Form | null>(isNew ? toForm() : null);
  const [seeded, setSeeded] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const save = useTrainingMutation((f: Form) => {
    const body: Record<string, string | null> = {};
    for (const k of FIELDS) {
      if (!isNew && (k === 'employee' || k === 'task')) continue;
      body[k] = DATES.has(k) ? f[k] || null : f[k];
    }
    if (file) for (const k of Object.keys(body)) if (body[k] === null) delete body[k];
    return trainingApi.saveAuthorization(body, file, isNew ? undefined : id);
  });

  if (isNew && from && !seeded) { setSeeded(true); setForm(toForm(from, true)); }
  if (!isNew && (isLoading || !a)) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  const editing = form !== null;
  const tasks = list?.tasks ?? [];
  const task = tasks.find((t) => t.id === (form?.task || a?.task.id));
  const set = (k: keyof Form, v: string) => setForm({ ...form!, [k]: v });
  const text = (k: keyof Form, t: string, type = 'text') => (
    <div><label className={label} htmlFor={`a-${k}`}>{t}</label>
      <input id={`a-${k}`} type={type} className={input} value={form![k]} max={type === 'date' && !['reassessment_due', 'annual_review_due', 'credential_expiry'].includes(k) ? today() : undefined}
             onChange={(e) => set(k, e.target.value)} /></div>
  );
  const pick = (k: keyof Form, t: string, options: string[]) => (
    <div><label className={label} htmlFor={`a-${k}`}>{t}</label>
      <select id={`a-${k}`} className={input} value={form![k]} onChange={(e) => set(k, e.target.value)}>
        {k !== 'decision' && <option value="">—</option>}
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select></div>
  );

  const buttons = editing ? (
    <>
      <button type="button" className={primary} disabled={save.isPending || !form.employee || !form.task}
              onClick={() => save.mutate(form, { onSuccess: (r) => { setForm(null); setFile(null); if (isNew) navigate(`/training/authorizations/${r.id}`, { replace: true }); } })}>
        Save</button>
      <button type="button" className={secondary} onClick={() => (isNew ? navigate(-1) : setForm(null))}>Cancel</button>
    </>
  ) : keeper && a ? (
    a.editable ? <button type="button" className={secondary} onClick={() => setForm(toForm(a))}>Edit</button>
      : !a.is_superseded && <Link className={secondary} to={`/training/authorizations/new?from=${a.id}`}>Record a new decision</Link>
  ) : null;

  return (
    <EntryLayout
      back={['/training?tab=authorizations', 'Authorizations']}
      eyebrow={isNew ? 'GPS-HRF-720-009 · new entry' : `GPS-HRF-720-009 · ${a!.task.code}`}
      title={isNew ? 'Record a task authorization' : `${a!.employee.name} · ${a!.task.task}`}
      subtitle={a && [a.scope && `Scope: ${a.scope}`, a.employee.job_role_name].filter(Boolean).join(' · ')}
      chips={a && <span className={cn(CHIP, AUTH_STATUS_TONE[a.status])}>{a.status}</span>}
      missing={!editing && a && a.missing.length && a.decision === 'Authorized' ? a.missing : undefined}
      buttons={buttons}
      editing={editing}
      hint={editing ? 'A decided entry is never edited: a new decision supersedes it and the old one is kept.' : undefined}
      errors={[save.error]}
      main={editing ? (
        <>
          <Group title="Employee and task">
            <div><label className={label} htmlFor="a-employee">Employee</label>
              <select id="a-employee" className={input} disabled={!isNew} value={form.employee} onChange={(e) => set('employee', e.target.value)}>
                <option value="">Choose…</option>
                {employees.filter((x) => x.roster_status === 'active' || x.id === form.employee).map((x) => <option key={x.id} value={x.id}>{x.employee_id} {x.name}</option>)}
              </select></div>
            <div><label className={label} htmlFor="a-task">Task</label>
              <select id="a-task" className={input} disabled={!isNew} value={form.task} onChange={(e) => set('task', e.target.value)}>
                <option value="">Choose…</option>
                {tasks.map((t) => <option key={t.id} value={t.id}>{t.code} {t.task}</option>)}
              </select></div>
            {text('scope', 'Scope / equipment model')}
            {task && (
              <p className="text-xs text-neutral-700 sm:col-span-3">
                <span className="text-neutral-500">Critical criteria (720-008):</span> {task.critical_criteria || '—'}
              </p>
            )}
          </Group>
          <Group title="Assessment (GPS-HRF-720-007)" note="Ratings: 0 not competent · 1 supervised · 2 independent · 3 advanced · NA not applicable · NE not evaluated. The assessor can't assess themselves.">
            {text('assessment_ref', 'Assessment ref')}{text('assessment_date', 'Assessed on', 'date')}{text('assessor', 'Assessor')}
            {pick('rating', 'Overall rating', ['0', '1', '2', '3', 'NA', 'NE'])}
            {pick('critical_result', 'Critical criteria', ['Passed', 'Failed', 'Pending', 'N/A'])}
            {text('evidence_ref', 'Evidence ref')}
            <div className="sm:col-span-3"><label className={label} htmlFor="a-file">Signed assessment (optional)</label>
              <input id="a-file" type="file" accept="application/pdf,image/*" className="block text-sm" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></div>
          </Group>
          <Group title="HSE verification and Operations decision"
                 note="Authorized needs a rating of 2 or 3, critical criteria passed, HSE verification passed with reviewer and date, the approver, date and reference, both review dates and evidence. Otherwise: Supervised only, Restricted or Pending.">
            {pick('hse_verification', 'HSE verification', ['Passed', 'Failed', 'Pending'])}{text('hse_reviewer', 'HSE reviewer')}{text('hse_date', 'Verified on', 'date')}
            {pick('decision', 'Operations decision', ['Pending', 'Authorized', 'Supervised only', 'Restricted'])}
            {text('approver', 'Approver (Operations)')}{text('authorization_date', 'Decision date', 'date')}
            {text('authorization_ref', 'Authorization ref')}
          </Group>
          <Group title="Reviews and limits">
            {text('reassessment_due', 'Risk reassessment due', 'date')}{text('annual_review_due', 'Annual review due', 'date')}{text('credential_expiry', 'Credential expiry', 'date')}
            <div className="sm:col-span-3"><label className={label} htmlFor="a-restrictions">Restrictions / supervision</label>
              <textarea id="a-restrictions" rows={2} className={input} value={form.restrictions} onChange={(e) => set('restrictions', e.target.value)} /></div>
          </Group>
        </>
      ) : <View a={a!} />}
      history={a?.events?.length ? (
        <section className="card space-y-2 p-4 text-sm sm:p-5">
          <p className="kicker">History</p>
          <ol className="space-y-2">
            {a.events.map((e) => (
              <li key={e.id} className="border-l-2 border-divider pl-3 text-xs text-neutral-700">
                <b className="text-ink">{e.summary}</b> · {e.actor} · {formatDateTime(e.created_at)}
              </li>
            ))}
          </ol>
        </section>
      ) : undefined}
    />
  );
}

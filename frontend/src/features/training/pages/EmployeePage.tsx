import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Modal from '@/components/ui/Modal';
import { useAuth } from '@/contexts/AuthContext';
import { useJobRoles } from '@/features/accounts/hooks/useTeam';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { trainingApi } from '../api/trainingApi';
import RecordPanel from '../components/RecordPanel';
import { apiError, AUTH_STATUS_TONE, CELL, cellNotes, ghost, input, label, openBlob, primary, secondary, today } from '../format';
import { useLogins, useMyTraining, useProfile, useRequirements, useTrainingMutation } from '../hooks/useTraining';
import { LEVEL_LABELS, LOGIN_LABELS, type Authorization, type Decision, type Employee, type InviteResult, type Profile } from '../types';

type Form = { employee_id: string; name: string; job_role: string; previous_role: string; roster_status: string; duties_location: string };
const blank: Form = { employee_id: '', name: '', job_role: '', previous_role: '', roster_status: 'active', duties_location: '' };
const toForm = (e: Employee): Form => ({
  employee_id: e.employee_id, name: e.name, job_role: e.job_role ?? '', previous_role: e.previous_role,
  roster_status: e.roster_status, duties_location: e.duties_location,
});

function Details({ form, setForm, isNew }: { form: Form; setForm: (f: Form) => void; isNew: boolean }) {
  const { data: roles = [] } = useJobRoles();
  const field = (k: keyof Form, t: string, hint?: string) => (
    <div><label className={label} htmlFor={`emp-${k}`}>{t}</label>
      <input id={`emp-${k}`} className={input} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
      {hint && <p className="mt-1 text-xs text-neutral-600">{hint}</p>}</div>
  );
  return (
    <section className="card grid gap-3 p-4 sm:grid-cols-2 sm:p-5">
      {isNew && field('employee_id', 'Employee ID', 'Blank: the next free number. IDs are permanent and never reused.')}
      {field('name', 'Employee name')}
      <div><label className={label} htmlFor="emp-role">Job role</label>
        <select id="emp-role" className={input} value={form.job_role} onChange={(e) => setForm({ ...form, job_role: e.target.value })}>
          <option value="">No role</option>
          {roles.filter((r) => r.is_active || r.id === form.job_role).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <p className="mt-1 text-xs text-neutral-600">The role sets the competencies required (role matrix).</p></div>
      {field('previous_role', 'Previous role')}
      {field('duties_location', 'Duties / location')}
      <div><label className={label} htmlFor="emp-roster">Roster status</label>
        <select id="emp-roster" className={input} value={form.roster_status} onChange={(e) => setForm({ ...form, roster_status: e.target.value })}>
          <option value="active">Active</option><option value="inactive">Retired (left the roster)</option>
        </select></div>
    </section>
  );
}

/** App access: invite by email; the employee sets their own password from the link. */
function Access({ employee }: { employee: Employee }) {
  const [email, setEmail] = useState(employee.email);
  const [result, setResult] = useState<InviteResult | null>(null);
  const [mode, setMode] = useState<'invite' | 'link'>('invite');
  const [login, setLogin] = useState('');
  const { data: logins = [] } = useLogins(employee.login === 'none');
  const invite = useTrainingMutation(() => trainingApi.invite(employee.id, email.trim()));
  const resend = useTrainingMutation(() => trainingApi.resend(employee.id));
  const link = useTrainingMutation(() => trainingApi.saveEmployee({ user: login }, employee.id));
  const error = invite.error || resend.error || link.error;
  return (
    <section className="card space-y-3 p-4 text-sm sm:p-5">
      <p className="kicker">App access</p>
      {employee.login === 'none' && mode === 'link' ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); link.mutate(undefined); }}>
          <p className="text-neutral-700">Link a member who already signs in, so their training shows under My training.</p>
          <label className={label} htmlFor="link-login">Existing login</label>
          <select id="link-login" className={input} required value={login} onChange={(e) => setLogin(e.target.value)}>
            <option value="">Choose…</option>
            {logins.map((u) => <option key={u.id} value={u.id}>{u.name} · {u.email}</option>)}
          </select>
          <div className="flex flex-wrap gap-2">
            <button className={primary} disabled={link.isPending || !login}>Link login</button>
            <button type="button" className={ghost} onClick={() => setMode('invite')}>Invite instead</button>
          </div>
        </form>
      ) : employee.login === 'none' ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); invite.mutate(undefined, { onSuccess: setResult }); }}>
          <p className="text-neutral-700">Use of the app is by invitation. {employee.name.split(' ')[0]} gets an email to set a password, then signs in with that email.</p>
          <label className={label} htmlFor="inv-email">Work email</label>
          <input id="inv-email" type="email" required className={input} value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className={primary} disabled={invite.isPending || !email.trim()}>Send invitation</button>
          <p className="text-xs text-neutral-600">They join with Staff access and their job role.
            {logins.length > 0 && <> Already a member? <button type="button" className="link" onClick={() => setMode('link')}>Link their login</button>.</>}</p>
        </form>
      ) : (
        <div className="space-y-2">
          <p>
            <span className={cn('font-medium', employee.login === 'active' ? 'text-emerald-800' : 'text-amber-800')}>{LOGIN_LABELS[employee.login]}</span>
            {' '}· {employee.email}
          </p>
          {employee.invited_at && <p className="text-xs text-neutral-600">Invited {formatDateTime(employee.invited_at)}{employee.invited_by && ` by ${employee.invited_by}`}</p>}
          {employee.login === 'invited' && (
            <button type="button" className={secondary} disabled={resend.isPending} onClick={() => resend.mutate(undefined, { onSuccess: setResult })}>Send the link again</button>
          )}
          {employee.login === 'active' && <p className="text-xs text-neutral-600">A forgotten password is reset from the sign-in page.</p>}
        </div>
      )}
      {error && <p role="alert" className="text-red-700">{apiError(error)}</p>}
      {result && (
        <div className="space-y-1 rounded border border-divider bg-neutral-50 p-3 text-xs">
          <p className="text-neutral-700">{result.email_sent ? 'Email sent. ' : 'The email could not be sent. '}If it doesn’t arrive, share this one-time link (valid 3 days):</p>
          <input readOnly aria-label="Set-password link" className={cn(input, 'font-mono text-xs')} value={result.invite_link} onFocus={(e) => e.target.select()} />
        </div>
      )}
    </section>
  );
}

/** Assign any competency to one employee, beyond their role matrix; the record panel then takes the evidence. */
function AssignTraining({ profile, onPick, onClose }: { profile: Profile; onPick: (rid: string) => void; onClose: () => void }) {
  const { data } = useRequirements();
  const [q, setQ] = useState('');
  const shown = new Set(profile.requirements.filter((r) => r.cell.status !== 'not_required').map((r) => r.requirement.id));
  const options = (data?.requirements ?? []).filter((r) => r.is_active && !shown.has(r.id) && r.name.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <Modal isOpen onClose={onClose} title={`Assign training · ${profile.employee?.name ?? ''}`} size="md">
      <div className="space-y-3 text-sm">
        <p className="text-neutral-700">Competencies their role does not already require. Pick one, give the reason it is assigned, then record the training and evidence.</p>
        <input className={input} placeholder="Search competencies…" aria-label="Search competencies" value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
        <ul className="max-h-80 divide-y divide-divider overflow-y-auto rounded border border-divider">
          {options.map((r) => (
            <li key={r.id}>
              <button type="button" className="flex w-full items-baseline justify-between gap-2 px-3 py-2 text-left hover:bg-accent-100" onClick={() => onPick(r.id)}>
                <span>{r.name}{r.critical && <span className="ml-1.5 text-xs text-red-800">critical</span>}</span>
                <span className="text-xs text-neutral-500">{r.category_display}</span>
              </button>
            </li>
          ))}
          {data && !options.length && <li className="px-3 py-2 text-neutral-600">Nothing else to assign.</li>}
        </ul>
      </div>
    </Modal>
  );
}

/** Settled groups start folded so open work comes first. */
const FOLDED = ['Closed', 'Not applicable'];

function Requirements({ profile, onOpen, onAssign }: { profile: Profile; onOpen: (rid: string) => void; onAssign?: () => void }) {
  const rows = profile.requirements.filter((r) => r.cell.status !== 'not_required');
  const groups: [string, typeof rows][] = [
    ['Gaps and expired', rows.filter((r) => r.cell.status === 'gap' || r.cell.status === 'expired')],
    ['Not assessed', rows.filter((r) => r.cell.status === 'not_assessed')],
    ['To assign or mark N/A', rows.filter((r) => r.cell.status === 'conditional')],
    ['Closed', rows.filter((r) => r.cell.status === 'closed')],
    ['Not applicable', rows.filter((r) => r.cell.status === 'not_applicable')],
  ];
  return (
    <section className="card space-y-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="kicker">Competencies · {rows.length}</p>
        {onAssign && <button type="button" className={secondary} onClick={onAssign}>Assign training</button>}
      </div>
      {rows.length === 0 && <p className="text-sm text-neutral-600">No competency is required for this role yet.</p>}
      {groups.filter(([, g]) => g.length).map(([title, g]) => (
        <details key={title} open={!FOLDED.includes(title)} className="group/g space-y-1">
          <summary className="cursor-pointer list-none text-xs font-semibold text-neutral-600 hover:text-ink"><span className="inline-block w-3 group-open/g:rotate-90">›</span> {title} · {g.length}</summary>
          <ul className="divide-y divide-divider rounded border border-divider">
            {g.map(({ requirement: r, cell, gap_action, action_due }) => (
              <li key={r.id}>
                <button type="button" onClick={() => onOpen(r.id)} className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-0.5 px-3 py-2 text-left text-sm hover:bg-accent-100">
                  <span className={cn('w-5 font-semibold', CELL[cell.status].tone)} aria-hidden>{CELL[cell.status].symbol}</span>
                  <span className="min-w-0 flex-1">
                    {r.name}
                    {r.critical && <span className="ml-1.5 text-xs text-red-800">critical</span>}
                    {(cellNotes(cell).length > 0 || cell.reason || gap_action) && (
                      <span className="block text-xs text-neutral-600">
                        {[...cellNotes(cell), cell.reason, gap_action && `action: ${gap_action}${action_due ? `, due ${formatDate(action_due)}` : ''}`].filter(Boolean).join(' · ')}
                      </span>
                    )}
                  </span>
                  <span className="text-xs text-neutral-600">{CELL[cell.status].word}{cell.level && ` · ${LEVEL_LABELS[cell.level]}`}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </section>
  );
}

const DECISIONS: [Decision, string][] = [
  ['Authorized', 'Authorized for independent work'],
  ['Supervised only', 'Supervised only'],
  ['Restricted', 'Restricted'],
];

/** Operations authorizes independent work (HSP-720 §8); a new decision for the same scope supersedes the last. */
function AuthorizeForm({ profile, onClose }: { profile: Profile; onClose: () => void }) {
  const e = profile.employee!;
  const verified = profile.requirements.filter((r) => r.cell.status === 'closed');
  const choices = profile.requirements.filter((r) => !['not_required', 'not_applicable'].includes(r.cell.status));
  const [v, setV] = useState({ requirement: '', scope: '', decision: 'Authorized' as Decision, approver: '', authorized_on: today(), review_due: '', restrictions: '' });
  const [file, setFile] = useState<File | null>(null);
  const set = (k: keyof typeof v, value: string) => setV({ ...v, [k]: value });
  const save = useTrainingMutation(() => trainingApi.authorize({ ...v, employee: e.id }, file));
  const isVerified = verified.some((r) => r.requirement.id === v.requirement);
  return (
    <Modal isOpen onClose={onClose} title={`Authorize work · ${e.name}`} size="md">
      <form className="grid gap-3 text-sm sm:grid-cols-2" onSubmit={(ev) => { ev.preventDefault(); save.mutate(undefined, { onSuccess: onClose }); }}>
        <label className="sm:col-span-2"><span className={label}>Competency</span>
          <select className={input} required value={v.requirement} onChange={(ev) => set('requirement', ev.target.value)}>
            <option value="">Choose…</option>
            {choices.map((r) => <option key={r.requirement.id} value={r.requirement.id}>{r.requirement.name}{r.cell.status === 'closed' ? ' · verified' : ''}</option>)}
          </select></label>
        <label className="sm:col-span-2"><span className={label}>Scope</span>
          <input className={input} required placeholder="Tasks, equipment or sites covered" value={v.scope} onChange={(ev) => set('scope', ev.target.value)} /></label>
        <label className="sm:col-span-2"><span className={label}>Decision</span>
          <select className={input} value={v.decision} onChange={(ev) => set('decision', ev.target.value)}>
            {DECISIONS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
          {v.decision === 'Authorized' && v.requirement && !isVerified && (
            <span className="mt-1 block text-xs text-amber-900">Independent work needs this competence verified first; authorize supervised work until then.</span>
          )}</label>
        <label><span className={label}>Approved by (Operations)</span>
          <input className={input} required value={v.approver} onChange={(ev) => set('approver', ev.target.value)} /></label>
        <label><span className={label}>Date</span>
          <input className={input} type="date" required max={today()} value={v.authorized_on} onChange={(ev) => set('authorized_on', ev.target.value)} /></label>
        <label><span className={label}>Review due{v.decision !== 'Authorized' && ' (optional)'}</span>
          <input className={input} type="date" required={v.decision === 'Authorized'} value={v.review_due} onChange={(ev) => set('review_due', ev.target.value)} /></label>
        <label><span className={label}>Evidence (optional)</span>
          <input type="file" accept="application/pdf,image/*" className="block text-sm" onChange={(ev) => setFile(ev.target.files?.[0] ?? null)} /></label>
        <label className="sm:col-span-2"><span className={label}>Supervision / restrictions{v.decision === 'Authorized' && ' (optional)'}</span>
          <textarea className={input} rows={2} required={v.decision !== 'Authorized'} value={v.restrictions} onChange={(ev) => set('restrictions', ev.target.value)} /></label>
        {save.error && <p role="alert" className="text-red-700 sm:col-span-2">{apiError(save.error)}</p>}
        <div className="flex gap-2 sm:col-span-2">
          <button className={primary} disabled={save.isPending}>Record decision</button>
          <button type="button" className={secondary} onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

function AuthorizationRow({ a }: { a: Authorization }) {
  return (
    <li className="space-y-0.5 py-2">
      <p className="flex flex-wrap items-baseline justify-between gap-2">
        <span><b className="font-medium">{a.requirement.name}</b> · {a.scope}</span>
        <span className={cn('rounded-sm px-1.5 py-0.5 text-xs', AUTH_STATUS_TONE[a.status])}>{a.status}</span>
      </p>
      <p className="text-xs text-neutral-600">
        {a.approver}, {formatDate(a.authorized_on)}{a.review_due && ` · review ${formatDate(a.review_due)}`}
        {a.has_file && <> · <button type="button" className="link" onClick={async () => openBlob(await trainingApi.authorizationFile(a.id), a.file_name)}>{a.file_name}</button></>}
      </p>
      {a.restrictions && <p className="text-xs text-amber-900">Restrictions: {a.restrictions}</p>}
    </li>
  );
}

function Authorizations({ profile, onAdd }: { profile: Profile; onAdd?: () => void }) {
  const current = profile.authorizations.filter((a) => !a.is_superseded);
  const past = profile.authorizations.filter((a) => a.is_superseded);
  if (!current.length && !past.length && !onAdd) return null;
  return (
    <section className="card space-y-2 p-4 text-sm sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="kicker">Authorized work</p>
        {onAdd && <button type="button" className={secondary} onClick={onAdd}>Authorize work</button>}
      </div>
      {!current.length && <p className="text-neutral-600">None recorded. Specialist work (confined space, electrical switching…) needs an authorized scope; training alone does not authorize it.</p>}
      <ul className="divide-y divide-divider">{current.map((a) => <AuthorizationRow key={a.id} a={a} />)}</ul>
      {past.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs text-neutral-600">Earlier decisions · {past.length}</summary>
          <ul className="divide-y divide-divider">{past.map((a) => <AuthorizationRow key={a.id} a={a} />)}</ul>
        </details>
      )}
    </section>
  );
}

/** The Individual Profile: one employee's requirements, status and authorized tasks. Also "My training". */
export default function EmployeePage({ mine = false }: { mine?: boolean }) {
  const { id } = useParams<{ id: string }>();
  const isNew = !mine && id === 'new';
  const navigate = useNavigate();
  const { user } = useAuth();
  const keeper = can.maintainTraining(user);
  const viewer = can.viewTrainingMatrix(user);
  const manager = hasCapability(user, 'ohs.manage');
  const own = useMyTraining(mine);
  const other = useProfile(mine || isNew ? undefined : id);
  const { data: profile, isLoading } = mine ? own : other;
  const [form, setForm] = useState<Form | null>(isNew ? blank : null);
  const [open, setOpen] = useState<string | null>(null);
  const [dialog, setDialog] = useState<'assign' | 'authorize' | null>(null);
  const remove = useTrainingMutation((eid: string) => trainingApi.removeEmployee(eid));
  const save = useTrainingMutation((f: Form) => trainingApi.saveEmployee({ ...f, job_role: f.job_role || null }, isNew ? undefined : profile?.employee?.id));

  if (!isNew && (isLoading || !profile)) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  const back: [string, string] = viewer ? ['/training?tab=employees', 'Employees'] : ['/', 'Overview'];
  if (!isNew && !profile?.employee) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-8 lg:px-8">
        <h1 className="font-heading text-[26px] font-medium text-ink">My training</h1>
        <p className="mt-3 text-sm text-neutral-700">Your login isn’t linked to an employee record yet. Ask the HSE Manager to link it.</p>
      </div>
    );
  }
  const e = profile?.employee ?? null;
  const editing = form !== null;
  const submit = () => form && save.mutate(form, {
    onSuccess: (data) => {
      setForm(null);
      const created = data as { id?: string; employee?: { id: string } };
      if (isNew && created.id) navigate(`/training/employees/${created.id}`, { replace: true });
    },
  });
  const buttons = editing ? (
    <>
      <button type="button" className={primary} disabled={save.isPending || !form.name.trim()} onClick={submit}>{isNew ? 'Add employee' : 'Save'}</button>
      <button type="button" className={secondary} onClick={() => (isNew ? navigate(-1) : setForm(null))}>Cancel</button>
    </>
  ) : keeper && e && !mine ? (
    <>
      <button type="button" className={secondary} onClick={() => setForm(toForm(e))}>Edit</button>
      <button type="button" className={cn(ghost, 'text-red-700 hover:bg-red-50')} disabled={remove.isPending}
              onClick={() => {
                if (window.confirm(`Remove ${e.name}? With no training history they are deleted; otherwise they are retired from the roster and their records are kept.`)) {
                  remove.mutate(e.id, { onSuccess: () => navigate('/training?tab=employees') });
                }
              }}>Remove</button>
    </>
  ) : null;

  return (
    <>
      <EntryLayout
        back={back}
        eyebrow={isNew ? 'New employee' : `${e!.employee_id}${mine ? ' · My training' : ''}`}
        title={isNew ? 'Add employee' : e!.name}
        subtitle={e && [e.job_role_name || 'No job role', e.duties_location].filter(Boolean).join(' · ')}
        chips={e && (
          <>
            {e.roster_status !== 'active' && <span className={CHIP}>Retired</span>}
            {!!e.gaps && <span className={cn(CHIP, 'border-red-300 bg-red-50 text-red-900')}>{e.gaps} gap{e.gaps === 1 ? '' : 's'}</span>}
            {e.login !== 'none' && <span className={CHIP}>App access: {LOGIN_LABELS[e.login]}</span>}
          </>
        )}
        buttons={buttons}
        editing={editing}
        errors={[save.error, remove.error]}
        main={(
          <>
            {editing && <Details form={form} setForm={setForm} isNew={isNew} />}
            {profile && !isNew && <Requirements profile={profile} onOpen={setOpen} onAssign={keeper && !mine ? () => setDialog('assign') : undefined} />}
            {profile && !isNew && <Authorizations profile={profile} onAdd={keeper && !mine ? () => setDialog('authorize') : undefined} />}
          </>
        )}
        side={e && !editing && (
          <>
            <section className="card space-y-1 p-4 text-sm sm:p-5">
              <p className="kicker">Details</p>
              <p><span className="text-neutral-500">Job role:</span> {e.job_role_name || '—'}</p>
              {e.previous_role && <p><span className="text-neutral-500">Previous role:</span> {e.previous_role}</p>}
              {e.duties_location && <p><span className="text-neutral-500">Duties / location:</span> {e.duties_location}</p>}
            </section>
            {manager && !mine && <Access employee={e} />}
          </>
        )}
      />
      {open && e && <RecordPanel employeeId={e.id} requirementId={open} onClose={() => setOpen(null)} />}
      {dialog === 'assign' && profile && <AssignTraining profile={profile} onClose={() => setDialog(null)} onPick={(rid) => { setDialog(null); setOpen(rid); }} />}
      {dialog === 'authorize' && profile && <AuthorizeForm profile={profile} onClose={() => setDialog(null)} />}
    </>
  );
}

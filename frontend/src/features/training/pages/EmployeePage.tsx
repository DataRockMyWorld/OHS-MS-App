import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useJobRoles } from '@/features/accounts/hooks/useTeam';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { trainingApi } from '../api/trainingApi';
import RecordPanel from '../components/RecordPanel';
import { apiError, AUTH_STATUS_TONE, CELL, cellNotes, input, label, primary, secondary } from '../format';
import { useMyTraining, useProfile, useTrainingMutation } from '../hooks/useTraining';
import { LEVEL_LABELS, LOGIN_LABELS, type Employee, type InviteResult, type Profile } from '../types';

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
          <option value="active">Active</option><option value="inactive">Inactive</option>
        </select></div>
    </section>
  );
}

/** App access: invite by email; the employee sets their own password from the link. */
function Access({ employee }: { employee: Employee }) {
  const [email, setEmail] = useState(employee.email);
  const [result, setResult] = useState<InviteResult | null>(null);
  const invite = useTrainingMutation(() => trainingApi.invite(employee.id, email.trim()));
  const resend = useTrainingMutation(() => trainingApi.resend(employee.id));
  const error = invite.error || resend.error;
  return (
    <section className="card space-y-3 p-4 text-sm sm:p-5">
      <p className="kicker">App access</p>
      {employee.login === 'none' ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); invite.mutate(undefined, { onSuccess: setResult }); }}>
          <p className="text-neutral-700">Use of the app is by invitation. {employee.name.split(' ')[0]} gets an email to set a password, then signs in with that email.</p>
          <label className={label} htmlFor="inv-email">Work email</label>
          <input id="inv-email" type="email" required className={input} value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className={primary} disabled={invite.isPending || !email.trim()}>Send invitation</button>
          <p className="text-xs text-neutral-600">They join with Staff access and their job role.</p>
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

function Requirements({ profile, onOpen }: { profile: Profile; onOpen: (rid: string) => void }) {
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
      <p className="kicker">Individual profile · {rows.length} competencies</p>
      {rows.length === 0 && <p className="text-sm text-neutral-600">No competency is required for this role yet.</p>}
      {groups.filter(([, g]) => g.length).map(([title, g]) => (
        <div key={title} className="space-y-1">
          <p className="text-xs font-semibold text-neutral-600">{title} · {g.length}</p>
          <ul className="divide-y divide-divider rounded border border-divider">
            {g.map(({ requirement: r, cell, gap_action, action_due }) => (
              <li key={r.id}>
                <button type="button" onClick={() => onOpen(r.id)} className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-0.5 px-3 py-2 text-left text-sm hover:bg-accent-100">
                  <span className={cn('w-5 font-semibold', CELL[cell.status].tone)} aria-hidden>{CELL[cell.status].symbol}</span>
                  <span className="min-w-0 flex-1">
                    <span className="font-mono text-xs text-neutral-500">{r.code}</span> {r.name}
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
        </div>
      ))}
    </section>
  );
}

function Authorizations({ profile }: { profile: Profile }) {
  const rows = profile.authorizations.filter((a) => !a.is_superseded);
  if (!rows.length) return null;
  return (
    <section className="card space-y-2 p-4 text-sm sm:p-5">
      <p className="kicker">Task authorizations (GPS-HRF-720-009)</p>
      <ul className="divide-y divide-divider">
        {rows.map((a) => (
          <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
            <Link to={`/training/authorizations/${a.id}`} className="hover:underline"><b className="font-mono font-medium">{a.task.code}</b> {a.task.task}{a.scope && ` · ${a.scope}`}</Link>
            <span className={cn('rounded-sm px-1.5 py-0.5 text-xs', AUTH_STATUS_TONE[a.status])}>{a.status}</span>
            {a.restrictions && <p className="w-full text-xs text-amber-900">Restrictions: {a.restrictions}</p>}
          </li>
        ))}
      </ul>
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
  ) : keeper && e && !mine ? <button type="button" className={secondary} onClick={() => setForm(toForm(e))}>Edit</button> : null;

  return (
    <>
      <EntryLayout
        back={back}
        eyebrow={isNew ? 'New employee' : `${e!.employee_id}${mine ? ' · My training' : ''}`}
        title={isNew ? 'Add employee' : e!.name}
        subtitle={e && [e.job_role_name || 'No job role', e.duties_location].filter(Boolean).join(' · ')}
        chips={e && (
          <>
            <span className={CHIP}>{e.roster_status_display}</span>
            {!!e.gaps && <span className={cn(CHIP, 'border-red-300 bg-red-50 text-red-900')}>{e.gaps} gap{e.gaps === 1 ? '' : 's'}</span>}
            {e.login !== 'none' && <span className={CHIP}>App access: {LOGIN_LABELS[e.login]}</span>}
          </>
        )}
        buttons={buttons}
        editing={editing}
        errors={[save.error]}
        main={(
          <>
            {editing && <Details form={form} setForm={setForm} isNew={isNew} />}
            {profile && !isNew && <Requirements profile={profile} onOpen={setOpen} />}
            {profile && !isNew && <Authorizations profile={profile} />}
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
    </>
  );
}

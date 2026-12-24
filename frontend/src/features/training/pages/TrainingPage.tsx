import { useMemo, useState } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import RegisterTable, { type Column } from '@/features/context/components/RegisterTable';
import { RegisterTabs, RegisterToolbar } from '@/features/context/components/RegisterPage';
import { DocumentControl } from '@/features/context/components/Header';
import { Cards } from '@/features/context/pages/ContextPage';
import { matches } from '@/features/context/format';
import MatrixGrid, { MatrixKey } from '../components/MatrixGrid';
import RecordPanel from '../components/RecordPanel';
import { AUTH_STATUS_TONE, input, primary, secondary, sessionDate } from '../format';
import { useAuthorizations, useEmployees, useMatrix, useOverview, useRequirements, useSessions } from '../hooks/useTraining';
import {
  CATEGORY_LABELS, LOGIN_LABELS, SESSION_STATUS_LABELS, type Authorization, type CompactCell, type Employee, type EmployeeStub,
  type Requirement, type RequirementStub, type SessionSummary,
} from '../types';

const dash = <span className="text-neutral-400">—</span>;
const text = (v: string | null | undefined) => v || dash;
const date = (v: string | null) => (v ? formatDate(v) : dash);

const TABS = [
  ['matrix', 'Matrix'], ['employees', 'Employees'], ['competencies', 'Competencies'], ['plan', 'Plan'], ['authorizations', 'Authorizations'],
] as const;
type Tab = (typeof TABS)[number][0];

/** ?status= values from the status line and the Overview. */
const STATUS_FILTERS: Record<string, [string, (c: CompactCell) => boolean]> = {
  gap: ['Gaps', (c) => c.s === 'gap' || c.s === 'expired'],
  not_assessed: ['Not assessed', (c) => c.s === 'not_assessed'],
  conditional: ['To assign or N/A', (c) => c.s === 'conditional'],
  evidence: ['Evidence date needed', (c) => c.n],
  expiring: ['Refresher due soon', (c) => c.e],
};

// ── Matrix ──────────────────────────────────────────────────────────────────────

function MatrixTab({ params, set }: { params: URLSearchParams; set: (k: string, v: string) => void }) {
  const { data, isLoading } = useMatrix();
  const [open, setOpen] = useState<[EmployeeStub, RequirementStub] | null>(null);
  const q = params.get('q') ?? '';
  const role = params.get('role') ?? '';
  const category = params.get('category') ?? '';
  const status = params.get('status') ?? '';
  const test = STATUS_FILTERS[status]?.[1];

  const { employees, requirements, roles } = useMemo(() => {
    if (!data) return { employees: [], requirements: [], roles: [] as string[] };
    const cell = (e: EmployeeStub, r: RequirementStub) => data.cells[e.id]?.[r.id];
    let reqs = data.requirements.filter((r) => !category || r.category === category);
    let emps = data.employees.filter((e) => (!role || e.job_role_name === role) && matches(q, [e.employee_id, e.name, e.job_role_name]));
    if (test) {
      emps = emps.filter((e) => reqs.some((r) => { const c = cell(e, r); return c && test(c); }));
      reqs = reqs.filter((r) => emps.some((e) => { const c = cell(e, r); return c && test(c); }));
    }
    return { employees: emps, requirements: reqs, roles: [...new Set(data.employees.map((e) => e.job_role_name).filter(Boolean))].sort() };
  }, [data, q, role, category, test]);

  if (isLoading || !data) return <p className="text-sm text-neutral-600">Loading…</p>;
  const count = (e: EmployeeStub, t: (c: CompactCell) => boolean) => requirements.filter((r) => { const c = data.cells[e.id]?.[r.id]; return c && t(c); }).length;
  return (
    <>
      <RegisterToolbar placeholder="Search employee or role…" params={params} set={set} fullText={false}
                       linked={{ status: (v) => STATUS_FILTERS[v]?.[0] ?? v }}>
        <select className={cn(input, 'w-auto')} value={role} onChange={(e) => set('role', e.target.value)} aria-label="Job role">
          <option value="">All roles</option>
          {roles.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <select className={cn(input, 'w-auto')} value={category} onChange={(e) => set('category', e.target.value)} aria-label="Category">
          <option value="">All categories</option>
          {(['general', 'operational', 'technical', 'management'] as const).map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
        </select>
        <label className="inline-flex items-center gap-1.5 text-sm text-neutral-700">
          <input type="checkbox" checked={status === 'gap'} onChange={(e) => set('status', e.target.checked ? 'gap' : '')} /> Gaps only
        </label>
      </RegisterToolbar>
      <div className="hidden space-y-2 sm:block">
        <MatrixGrid data={data} employees={employees} requirements={requirements} onCell={(e, r) => setOpen([e, r])} />
        <MatrixKey />
      </div>
      <ul className="divide-y divide-divider rounded border border-divider bg-paper sm:hidden">
        {employees.map((e) => {
          const gaps = count(e, STATUS_FILTERS.gap[1]);
          const pending = count(e, STATUS_FILTERS.not_assessed[1]);
          return (
            <li key={e.id}>
              <Link to={`/training/employees/${e.id}`} className="block space-y-0.5 px-3 py-2.5 hover:bg-accent-100">
                <p className="flex items-baseline justify-between gap-2">
                  <span><b className="font-mono text-xs text-accent-800">{e.employee_id}</b> <span className="text-sm text-ink">{e.name}</span></span>
                  <span className={cn('text-xs', gaps ? 'font-semibold text-red-800' : 'text-emerald-800')}>{gaps ? `✕ ${gaps} gap${gaps === 1 ? '' : 's'}` : '✓ no gaps'}</span>
                </p>
                <p className="text-xs text-neutral-600">{e.job_role_name || 'No role'}{pending > 0 && ` · ${pending} not assessed`}</p>
              </Link>
            </li>
          );
        })}
      </ul>
      {open && <RecordPanel employeeId={open[0].id} requirementId={open[1].id} onClose={() => setOpen(null)} />}
    </>
  );
}

// ── Employees ───────────────────────────────────────────────────────────────────

const EMPLOYEE_COLUMNS: Column<Employee>[] = [
  { key: 'id', label: 'Employee ID', width: 96, sort: (e) => e.employee_id,
    render: (e) => <Link to={`/training/employees/${e.id}`} onClick={(ev) => ev.stopPropagation()} className="font-mono hover:underline">{e.employee_id}</Link> },
  { key: 'name', label: 'Employee name', width: 200, sort: (e) => e.name, render: (e) => <b className="font-medium">{e.name}</b> },
  { key: 'role', label: 'Job role', width: 200, sort: (e) => e.job_role_name || null, render: (e) => text(e.job_role_name) },
  { key: 'previous', label: 'Previous role', width: 180, sort: (e) => e.previous_role || null, render: (e) => text(e.previous_role) },
  { key: 'location', label: 'Duties / location', width: 160, render: (e) => text(e.duties_location) },
  { key: 'roster', label: 'Roster status', width: 100, sort: (e) => e.roster_status_display, render: (e) => e.roster_status_display },
  { key: 'gaps', label: 'Gaps', width: 70, sort: (e) => e.gaps ?? 0, app: true,
    render: (e) => (e.gaps ? <span className="font-semibold text-red-800">{e.gaps}</span> : <span className="text-emerald-800">0</span>) },
  { key: 'login', label: 'App access', width: 110, sort: (e) => e.login, app: true,
    render: (e) => <span className={cn(e.login === 'active' && 'text-emerald-800', e.login === 'invited' && 'text-amber-800')}>{LOGIN_LABELS[e.login]}</span> },
];

function EmployeesTab({ params, set }: { params: URLSearchParams; set: (k: string, v: string) => void }) {
  const { data = [], isLoading } = useEmployees();
  const q = params.get('q') ?? '';
  const roster = params.get('roster') ?? 'active';
  const rows = data.filter((e) => (roster === 'all' || e.roster_status === roster)
    && matches(q, [e.employee_id, e.name, e.job_role_name, e.previous_role, e.email]));
  return (
    <>
      <RegisterToolbar placeholder="Search ID, name, role…" params={params} set={set} fullText={false}>
        <select className={cn(input, 'w-auto')} value={roster} onChange={(e) => set('roster', e.target.value === 'active' ? '' : e.target.value)} aria-label="Roster status">
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
          <option value="all">All</option>
        </select>
      </RegisterToolbar>
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <>
          <div className="hidden sm:block">
            <RegisterTable columns={EMPLOYEE_COLUMNS} rows={rows} fullText={false} rowLink={(e) => `/training/employees/${e.id}`} empty="No employees match." />
          </div>
          <Cards sections={[{ label: 'Employees', rows: rows.map((e) => ({ ...e, ref: e.employee_id })) }]} to={(e) => `/training/employees/${e.id}`}
                 title={(e) => `${e.name} · ${e.job_role_name || 'No role'}`}
                 meta={(e) => <span className={cn('text-xs', e.gaps ? 'font-semibold text-red-800' : 'text-neutral-600')}>{e.gaps ? `${e.gaps} gaps` : LOGIN_LABELS[e.login]}</span>} />
        </>
      )}
    </>
  );
}

// ── Competencies ────────────────────────────────────────────────────────────────

const LEVEL_CELL: Record<string, string> = { M: 'font-semibold text-ink', C: 'text-amber-900 bg-[#FFF2CC]', A: 'text-accent-800' };

function CompetenciesTab({ params, set }: { params: URLSearchParams; set: (k: string, v: string) => void }) {
  const { data, isLoading } = useRequirements();
  const q = params.get('q') ?? '';
  const category = params.get('category') ?? '';
  const columns = useMemo<Column<Requirement>[]>(() => [
    { key: 'code', label: 'ID', width: 72, sort: (r) => r.code,
      render: (r) => <Link to={`/training/competencies/${r.id}`} onClick={(e) => e.stopPropagation()} className="font-mono hover:underline">{r.code}</Link> },
    { key: 'name', label: 'Competency', width: 220, sort: (r) => r.name,
      render: (r) => <span className={cn('font-medium', !r.in_programme && 'text-neutral-500')}>{r.name}{!r.in_programme && <span className="block text-xs font-normal">Excluded from current programme</span>}</span> },
    { key: 'category', label: 'Category', width: 100, sort: (r) => r.category_display, render: (r) => r.category_display },
    { key: 'critical', label: 'Critical', width: 70, sort: (r) => (r.critical ? 0 : 1),
      render: (r) => (r.critical ? <span className="font-semibold text-red-800">Yes</span> : 'No') },
    { key: 'refresher', label: 'Refresher (months)', width: 90, sort: (r) => r.validity_months ?? null, render: (r) => r.validity_months || dash },
    ...(data?.roles ?? []).map((role): Column<Requirement> => ({
      key: `role-${role.id}`, label: role.name, width: 84,
      cellClass: (r) => (r.levels[role.id] ? LEVEL_CELL[r.levels[role.id]] : undefined),
      render: (r) => <span className="block text-center">{r.levels[role.id] ?? <span className="text-neutral-400">N/A</span>}</span>,
    })),
    { key: 'criteria', label: 'Verification criteria', width: 300, long: true, render: (r) => text(r.criteria) },
    { key: 'basis', label: 'Basis', width: 220, long: true, render: (r) => text(r.basis) },
  ], [data?.roles]);
  if (isLoading || !data) return <p className="text-sm text-neutral-600">Loading…</p>;
  const rows = data.requirements.filter((r) => r.is_active && (!category || r.category === category) && matches(q, [r.code, r.name, r.criteria, r.basis]));
  return (
    <>
      <RegisterToolbar placeholder="Search ID, competency, criteria…" params={params} set={set}>
        <select className={cn(input, 'w-auto')} value={category} onChange={(e) => set('category', e.target.value)} aria-label="Category">
          <option value="">All categories</option>
          {(['general', 'operational', 'technical', 'management'] as const).map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
        </select>
      </RegisterToolbar>
      <p className="text-xs text-neutral-600">Role matrix: M mandatory · C conditional, required only when the employee is assigned that activity · A awareness · N/A not required.</p>
      <div className="hidden sm:block">
        <RegisterTable columns={columns} rows={rows} fullText={params.get('full') === '1'} rowLink={(r) => `/training/competencies/${r.id}`} empty="No competencies match." />
      </div>
      <Cards sections={[{ label: 'Competencies', rows: rows.map((r) => ({ ...r, ref: r.code })) }]} to={(r) => `/training/competencies/${r.id}`}
             title={(r) => r.name} meta={(r) => <span className="text-xs text-neutral-600">{r.category_display}{r.critical && ' · critical'}</span>} />
    </>
  );
}

// ── Plan ────────────────────────────────────────────────────────────────────────

const PLAN_COLUMNS: Column<SessionSummary>[] = [
  { key: 'ref', label: 'Plan ID', width: 96, sort: (s) => s.plan_ref || s.reference_number,
    render: (s) => <Link to={`/training/sessions/${s.id}`} onClick={(e) => e.stopPropagation()} className="font-mono hover:underline">{s.plan_ref || s.reference_number}</Link> },
  { key: 'title', label: 'Training topic', width: 240, sort: (s) => s.title, render: (s) => <b className="font-medium">{s.title}</b> },
  { key: 'reqs', label: 'Competency', width: 110, render: (s) => (s.requirements.length ? s.requirements.map((r) => r.code).join(', ') : <span className="text-amber-800">Not linked</span>) },
  { key: 'target', label: 'Target group', width: 180, long: true, render: (s) => text(s.target_group) },
  { key: 'gaps', label: 'Baseline gaps', width: 80, sort: (s) => s.baseline_gaps, render: (s) => s.baseline_gaps ?? dash },
  { key: 'trainer', label: 'Facilitator', width: 150, sort: (s) => s.trainer_name || null, render: (s) => text(s.trainer_name) },
  { key: 'date', label: 'Planned date', width: 104, sort: (s) => s.planned_date, render: (s) => sessionDate(s) },
  { key: 'budget', label: 'Budget (GHS)', width: 96, sort: (s) => (s.budget ? Number(s.budget) : null),
    render: (s) => (s.budget ? Number(s.budget).toLocaleString('en-GB') : dash) },
  { key: 'status', label: 'Status', width: 110, sort: (s) => s.status_display,
    cellClass: (s) => (s.status === 'held' ? 'bg-[#DDF1E3] group-hover:bg-[#DDF1E3]' : s.status === 'deferred' ? 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC]' : undefined),
    render: (s) => s.status_display },
  { key: 'attendance', label: 'Attendance', width: 100,
    render: (s) => (s.attended !== null || s.invited !== null ? `${s.attended ?? '—'} of ${s.invited ?? '—'}` : dash) },
  { key: 'evidence', label: 'Evidence', width: 180, long: true, render: (s) => text(s.evidence) },
];

function PlanTab({ params, set, year }: { params: URLSearchParams; set: (k: string, v: string) => void; year: number }) {
  const picked = params.get('year') ?? String(year);
  const status = params.get('status') ?? '';
  const { data, isLoading } = useSessions({ year: picked });
  const q = params.get('q') ?? '';
  const rows = (data?.results ?? []).filter((s) => (!status || s.status === status)
    && matches(q, [s.plan_ref, s.reference_number, s.title, s.target_group, s.trainer_name, ...s.requirements.map((r) => r.code)]));
  const years = [...new Set([...(data?.years ?? []), year])].sort();
  const total = rows.reduce((n, s) => n + (s.budget ? Number(s.budget) : 0), 0);
  return (
    <>
      <RegisterToolbar placeholder="Search topic, ID, facilitator…" params={params} set={set} linked={{}}>
        <select className={cn(input, 'w-auto')} value={picked} onChange={(e) => set('year', e.target.value === String(year) ? '' : e.target.value)} aria-label="Programme year">
          {years.map((y) => <option key={y} value={y}>{y}{y < year ? ' delivery' : ' plan'}</option>)}
        </select>
        <select className={cn(input, 'w-auto')} value={status} onChange={(e) => set('status', e.target.value)} aria-label="Status">
          <option value="">Any status</option>
          {Object.entries(SESSION_STATUS_LABELS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select>
      </RegisterToolbar>
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <>
          <p className="text-xs text-neutral-600">
            {rows.length} item{rows.length === 1 ? '' : 's'}{total > 0 && ` · budget GHS ${total.toLocaleString('en-GB')}`}
            {' '}· Completing a session records training only: competence stays to be verified against the criteria.
          </p>
          <div className="hidden sm:block">
            <RegisterTable columns={PLAN_COLUMNS} rows={rows} fullText={params.get('full') === '1'} rowLink={(s) => `/training/sessions/${s.id}`} empty={`Nothing planned for ${picked}.`} />
          </div>
          <Cards sections={[{ label: `${picked}`, rows: rows.map((s) => ({ ...s, ref: s.plan_ref || s.reference_number })) }]}
                 to={(s) => `/training/sessions/${s.id}`} title={(s) => s.title}
                 meta={(s) => <span className="text-xs text-neutral-600">{s.status_display} · {sessionDate(s)}</span>} />
        </>
      )}
    </>
  );
}

// ── Authorizations ──────────────────────────────────────────────────────────────

const AUTH_COLUMNS: Column<Authorization>[] = [
  { key: 'employee', label: 'Employee', width: 180, sort: (a) => a.employee.name,
    render: (a) => <Link to={`/training/authorizations/${a.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">
      <span className="font-mono text-xs text-neutral-500">{a.employee.employee_id}</span> {a.employee.name}</Link> },
  { key: 'task', label: 'Task', width: 200, sort: (a) => a.task.code, render: (a) => <><b className="font-mono font-medium">{a.task.code}</b> {a.task.task}</> },
  { key: 'scope', label: 'Scope / model', width: 160, long: true, render: (a) => text(a.scope) },
  { key: 'aref', label: 'Assessment ref', width: 110, render: (a) => text(a.assessment_ref) },
  { key: 'adate', label: 'Assessed', width: 96, sort: (a) => a.assessment_date, render: (a) => date(a.assessment_date) },
  { key: 'assessor', label: 'Assessor', width: 130, render: (a) => text(a.assessor) },
  { key: 'rating', label: 'Rating', width: 64, sort: (a) => a.rating || null, render: (a) => text(a.rating) },
  { key: 'critical', label: 'Critical criteria', width: 90, render: (a) => text(a.critical_result) },
  { key: 'hse', label: 'HSE verification', width: 96, render: (a) => text(a.hse_verification) },
  { key: 'decision', label: 'Operations decision', width: 120, sort: (a) => a.decision, render: (a) => a.decision },
  { key: 'approver', label: 'Approver', width: 130, render: (a) => text(a.approver) },
  { key: 'reassess', label: 'Reassessment due', width: 104, sort: (a) => a.reassessment_due, render: (a) => date(a.reassessment_due) },
  { key: 'annual', label: 'Annual review due', width: 104, sort: (a) => a.annual_review_due, render: (a) => date(a.annual_review_due) },
  { key: 'credential', label: 'Credential expiry', width: 104, sort: (a) => a.credential_expiry, render: (a) => date(a.credential_expiry) },
  { key: 'restrictions', label: 'Restrictions', width: 180, long: true, render: (a) => text(a.restrictions) },
  { key: 'status', label: 'Current status', width: 120, sort: (a) => a.status,
    cellClass: (a) => AUTH_STATUS_TONE[a.status], render: (a) => <span className="text-xs font-medium">{a.status}</span> },
];

function AuthorizationsTab({ params, set }: { params: URLSearchParams; set: (k: string, v: string) => void }) {
  const { data, isLoading } = useAuthorizations();
  const q = params.get('q') ?? '';
  const status = params.get('status') ?? '';
  const superseded = params.get('superseded') === '1';
  const rows = (data?.results ?? []).filter((a) => (superseded || !a.is_superseded)
    && (!status || (status === 'hold' ? ['Hold / verify', 'Review overdue'].includes(a.status) : a.status === status))
    && matches(q, [a.employee.name, a.employee.employee_id, a.task.code, a.task.task, a.scope, a.assessor, a.approver]));
  return (
    <>
      <RegisterToolbar placeholder="Search employee, task, scope…" params={params} set={set} linked={{ status: (v) => (v === 'hold' ? 'Hold / verify or overdue' : v) }}>
        <label className="inline-flex items-center gap-1.5 text-sm text-neutral-700">
          <input type="checkbox" checked={superseded} onChange={(e) => set('superseded', e.target.checked ? '1' : '')} /> Show superseded
        </label>
      </RegisterToolbar>
      {isLoading || !data ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <>
          <div className="hidden sm:block">
            <RegisterTable columns={AUTH_COLUMNS} rows={rows} fullText={params.get('full') === '1'} rowLink={(a) => `/training/authorizations/${a.id}`}
                           empty={data.results.length ? 'No authorizations match.' : 'No task authorization recorded yet.'} />
          </div>
          <Cards sections={[{ label: 'Task authorizations', rows: rows.map((a) => ({ ...a, ref: a.task.code })) }]} to={(a) => `/training/authorizations/${a.id}`}
                 title={(a) => `${a.employee.name} · ${a.task.task}${a.scope ? ` (${a.scope})` : ''}`}
                 meta={(a) => <span className={cn('rounded-sm px-1.5 py-0.5 text-xs', AUTH_STATUS_TONE[a.status])}>{a.status}</span>} />
          <details className="card p-4 text-sm sm:p-5">
            <summary className="cursor-pointer font-medium text-ink">Task catalogue ({data.tasks.length}) · technical and critical criteria (GPS-HRF-720-008)</summary>
            <ul className="mt-3 divide-y divide-divider">
              {data.tasks.map((t) => (
                <li key={t.id} className="grid gap-1 py-2 sm:grid-cols-[220px_1fr_1fr] sm:gap-4">
                  <b className="font-medium"><span className="font-mono">{t.code}</span> {t.task}</b>
                  <p className="text-neutral-700"><span className="text-neutral-500">Technical:</span> {t.technical_criteria || '—'}</p>
                  <p className="text-neutral-700"><span className="text-neutral-500">Critical:</span> {t.critical_criteria || '—'}</p>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </>
  );
}

// ── Page ────────────────────────────────────────────────────────────────────────

/** The status line: where competence stands. Each figure filters the matrix. */
function Standing({ onPick }: { onPick: (status: string) => void }) {
  const { data } = useOverview();
  if (!data) return null;
  const s = data.summary;
  const items: [string, number, string][] = [
    [`gap${s.gaps === 1 ? '' : 's'}${s.critical_gaps ? ` (${s.critical_gaps} critical)` : ''}`, s.gaps, 'gap'],
    ['not assessed', s.not_assessed, 'not_assessed'],
    ['to assign or mark N/A', s.conditional, 'conditional'],
    ['verified, evidence date needed', s.evidence_needed, 'evidence'],
    ['refresher due within 60 days', s.expiring, 'expiring'],
  ];
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-neutral-700">
      <span><b className="tabular-nums text-ink">{s.closed}</b> closed</span>
      {items.filter(([, n]) => n > 0).map(([t, n, k]) => (
        <span key={k}>· <button type="button" className="hover:text-ink hover:underline" onClick={() => onPick(k)}><b className="tabular-nums text-ink">{n}</b> {t}</button></span>
      ))}
    </p>
  );
}

const ADD: Partial<Record<Tab, [string, string, 'keeper' | 'manager']>> = {
  employees: ['/training/employees/new', 'Add employee', 'keeper'],
  competencies: ['/training/competencies/new', 'Add competency', 'manager'],
  plan: ['/training/sessions/new', 'Plan a session', 'keeper'],
  authorizations: ['/training/authorizations/new', 'Record authorization', 'keeper'],
};

/** Competence and training (GPS-HSP-720): the GPS-HRF-720-004 workbook's sheets, and the 720-009 authorization register. */
export default function TrainingPage() {
  const { user } = useAuth();
  const viewer = can.viewTrainingMatrix(user);
  const manager = hasCapability(user, 'ohs.manage');
  const keeper = can.maintainTraining(user);
  const [params, setParams] = useSearchParams();
  const { data: overview } = useOverview(viewer);
  if (!viewer) return <Navigate to="/training/me" replace />;

  const tab = (params.get('tab') ?? 'matrix') as Tab;
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const go = (t: string, also: Record<string, string> = {}) => setParams({ ...(t !== 'matrix' && { tab: t }), ...also }, { replace: true });
  const add = ADD[tab];
  const s = overview?.summary;
  const toolbar = { params, set };

  return (
    <div className="mx-auto max-w-[100rem] space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-heading text-[26px] font-medium text-ink">Training and competence</h1>
          <div className="flex flex-wrap gap-2">
            <Link to="/training/me" className={secondary}>My training</Link>
            {manager && <Link to="/training/import" className={secondary}>Import / export</Link>}
            {add && (add[2] === 'manager' ? manager : keeper) && <Link className={primary} to={add[0]}>{add[1]}</Link>}
          </div>
        </div>
        <RegisterTabs name="Training registers" tab={tab} onTab={(t) => go(t)}
          tabs={TABS.map(([key, label]) => ({
            key, label,
            count: (overview?.counts as Record<string, number> | undefined)?.[key],
            due: key === 'matrix' ? !!s && s.gaps > 0 && 'competence gaps'
              : key === 'plan' ? !!s && s.sessions_overdue + s.evaluations_due > 0 && 'sessions overdue or due an evaluation'
                : key === 'authorizations' && !!s && s.authorizations_hold > 0 && 'authorizations on hold or overdue',
          }))} />
        {overview?.control && <DocumentControl c={overview.control} manager={manager} />}
        {tab === 'matrix' && <Standing onPick={(st) => go('matrix', { status: st })} />}
      </div>
      {tab === 'matrix' && <MatrixTab key="m" {...toolbar} />}
      {tab === 'employees' && <EmployeesTab key="e" {...toolbar} />}
      {tab === 'competencies' && <CompetenciesTab key="c" {...toolbar} />}
      {tab === 'plan' && <PlanTab key="p" {...toolbar} year={overview?.year ?? new Date().getFullYear()} />}
      {tab === 'authorizations' && <AuthorizationsTab key="a" {...toolbar} />}
    </div>
  );
}

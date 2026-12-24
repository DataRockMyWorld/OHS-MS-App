import { Link } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { Card } from '@/components/ui/Card';
import { useIncidents } from '@/features/incidents/hooks/useIncidents';
import { useCorrectiveActions } from '@/features/corrective_actions/hooks/useCorrectiveActions';
import OverviewPage from './OverviewPage';
import ComplianceRing from '@/features/observations/components/ComplianceRing';
import OutboxList from '@/features/observations/components/OutboxList';
import { useLeague } from '@/features/observations/hooks/useObservations';
import { useMyTraining } from '@/features/training/hooks/useTraining';

function currentMonth(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

/** The member's accepted PIs against this month's target (prototype home card). */
function PICompliance() {
  const { data } = useLeague(currentMonth());
  const me = data?.me;
  const month = new Date().toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
  return (
    <Card>
      <p className="kicker mb-3">PI compliance</p>
      <div className="flex items-center gap-3.5">
        {me?.target ? <ComplianceRing accepted={me.accepted} target={me.target} /> : null}
        <div className="text-sm leading-snug">
          {me?.target
            ? <><b>{me.accepted} of {me.target} accepted</b> in {month}<br /></>
            : <>No PI target set for you this month.<br /></>}
          <span className="text-neutral-600">{me?.pending ?? 0} pending review</span>
        </div>
      </div>
      <div className="mt-3 flex gap-4 text-sm">
        <Link to="/potential-incidents" className="link">My PIs</Link>
        <Link to="/pi-league" className="link">Company league</Link>
      </div>
    </Card>
  );
}

/** The member's own training: gaps, expiring items and restrictions to know before work. */
function MyTraining() {
  const { data } = useMyTraining();
  const required = (data?.requirements ?? []).filter((r) => !['not_required', 'not_applicable', 'conditional'].includes(r.cell.status));
  if (!data?.employee || required.length === 0) return null;
  const notMet = required.filter((r) => r.cell.status === 'gap' || r.cell.status === 'expired');
  const pending = required.filter((r) => r.cell.status === 'not_assessed');
  const expiring = required.filter((r) => r.cell.expiring);
  const restricted = required.filter((r) => r.cell.restrictions);
  return (
    <Card>
      <p className="kicker mb-3">My training</p>
      <p className="text-sm">
        {notMet.length ? <b>{notMet.length} of {required.length} competencies with a gap</b> : `No competence gaps (${required.length} required).`}
        {pending.length > 0 && <span className="text-neutral-600"> · {pending.length} not assessed</span>}
        {expiring.length > 0 && <span className="text-neutral-600"> · {expiring.length} refresher due soon</span>}
      </p>
      {restricted.map((r) => (
        <p key={r.requirement.id} className="mt-1 text-xs text-amber-800">{r.requirement.name}: {r.cell.restrictions}</p>
      ))}
      <Link to="/training/me" className="link mt-3 inline-block text-sm">My training record</Link>
    </Card>
  );
}

/**
 * Home: the organization dashboard for members with dashboard.view; otherwise
 * the member's own work (GPS staff see their own records and assigned actions).
 */
export default function HomePage() {
  const { user } = useAuth();
  return hasCapability(user, 'dashboard.view') ? <OverviewPage /> : <MyWorkPage />;
}

function MyWorkPage() {
  const { user } = useAuth();
  // The API already narrows both lists to the member's own records.
  const incidents = useIncidents();
  const actions = useCorrectiveActions();

  const openActions = (actions.data?.results ?? []).filter((a) => a.status !== 'closed');
  const myReports = incidents.data?.results ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-ink">
          Welcome{user?.first_name ? `, ${user.first_name}` : ''}.
        </p>
        {hasCapability(user, 'incidents.report') && (
          <Link
            to="/potential-incidents/new"
            className="inline-flex h-9 items-center rounded-md border border-accent px-4 text-sm text-accent hover:bg-accent/[0.12]"
          >
            Report a PI
          </Link>
        )}
      </div>

      <OutboxList />
      <PICompliance />
      <MyTraining />

      <Card>
        <p className="kicker mb-3">Actions assigned to me</p>
        {actions.isLoading ? (
          <p className="text-sm text-neutral-600">Loading…</p>
        ) : openActions.length === 0 ? (
          <p className="text-sm text-neutral-600">No open actions are assigned to you.</p>
        ) : (
          <ul className="divide-y divide-divider">
            {openActions.map((a) => (
              <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2.5">
                <Link to={`/corrective-actions/${a.id}`} className="link min-w-0">
                  <span className="text-neutral-600">{a.reference_number}</span> {a.title}
                </Link>
                <span className="text-xs text-neutral-600">
                  {a.status_display}
                  {a.target_date && ` · due ${a.target_date}`}
                  {a.is_overdue && <span className="font-semibold text-red-700"> · overdue</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <p className="kicker mb-3">My incident reports</p>
        {incidents.isLoading ? (
          <p className="text-sm text-neutral-600">Loading…</p>
        ) : myReports.length === 0 ? (
          <p className="text-sm text-neutral-600">You haven’t reported any incidents.</p>
        ) : (
          <ul className="divide-y divide-divider">
            {myReports.slice(0, 10).map((i) => (
              <li key={i.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2.5">
                <Link to={`/incidents/${i.id}`} className="link min-w-0">
                  <span className="text-neutral-600">{i.reference_number}</span> {i.title}
                </Link>
                <span className="text-xs text-neutral-600">{i.status_display}</span>
              </li>
            ))}
          </ul>
        )}
        {myReports.length > 10 && (
          <Link to="/incidents" className="link mt-3 inline-block text-sm">All my incident reports</Link>
        )}
      </Card>
    </div>
  );
}

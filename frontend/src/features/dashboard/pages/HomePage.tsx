import { Link } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { Card } from '@/components/ui/Card';
import { useIncidents } from '@/features/incidents/hooks/useIncidents';
import { useCorrectiveActions } from '@/features/corrective_actions/hooks/useCorrectiveActions';
import DashboardPage from './DashboardPage';

/**
 * Home: the organization dashboard for members with dashboard.view; otherwise
 * the member's own work (GPS staff see their own records and assigned actions).
 */
export default function HomePage() {
  const { user } = useAuth();
  return hasCapability(user, 'dashboard.view') ? <DashboardPage /> : <MyWorkPage />;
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
            to="/incidents/new"
            className="inline-flex h-9 items-center rounded-md border border-accent px-4 text-sm text-accent hover:bg-accent/[0.12]"
          >
            Report an incident
          </Link>
        )}
      </div>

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
        <p className="kicker mb-3">My reports</p>
        {incidents.isLoading ? (
          <p className="text-sm text-neutral-600">Loading…</p>
        ) : myReports.length === 0 ? (
          <p className="text-sm text-neutral-600">You haven’t reported anything yet.</p>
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
          <Link to="/incidents" className="link mt-3 inline-block text-sm">All my reports</Link>
        )}
      </Card>
    </div>
  );
}

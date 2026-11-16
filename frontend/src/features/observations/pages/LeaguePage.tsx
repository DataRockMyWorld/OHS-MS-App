import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import ComplianceRing from '../components/ComplianceRing';
import { useLeague } from '../hooks/useObservations';

function thisMonth(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

function monthLabel(month: string): string {
  return new Date(`${month}-01T00:00:00`).toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
}

/** Company PI league: accepted reports against each member's target for the month. */
export default function LeaguePage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const linked = params.get('month');
  const [month, setMonth] = useState(linked && /^\d{4}-\d{2}$/.test(linked) && linked <= thisMonth() ? linked : thisMonth());
  const { data, isLoading } = useLeague(month);

  return (
    <div className="mx-auto max-w-4xl space-y-5 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">PI league</h1>
          <p className="text-sm text-neutral-600">{monthLabel(month)} · accepted reports only; accepted duplicates count.</p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <input type="month" value={month} max={thisMonth()} onChange={(e) => e.target.value && setMonth(e.target.value)}
                 className="rounded-md border border-divider bg-paper px-2.5 py-1.5" aria-label="Month" />
          {hasCapability(user, 'ohs.manage') && <Link to="/pi-targets" className="link">Targets</Link>}
        </div>
      </div>

      {isLoading || !data ? <p className="text-sm text-neutral-600">Loading…</p> : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="card flex items-center gap-4">
              {data.me?.target ? (
                <>
                  <ComplianceRing accepted={data.me.accepted} target={data.me.target} />
                  <div className="text-sm leading-snug">
                    <b>{data.me.accepted} of {data.me.target} accepted</b> in {monthLabel(month)}
                    <br />
                    <span className="text-neutral-600">
                      {data.me.pending} pending review{data.me.rank && ` · rank ${data.me.rank}`}
                    </span>
                  </div>
                </>
              ) : (
                <p className="text-sm text-neutral-600">
                  You have no PI target for this month{data.me?.job_role ? '' : ' (no job role set)'}.
                </p>
              )}
            </div>
            <div className="card text-sm leading-relaxed">
              <p className="kicker mb-1">Company</p>
              <p>
                Participation <b>{data.summary.participation_pct ?? '—'}%</b> of target ·{' '}
                {data.summary.members_meeting_target} of {data.summary.members_with_target} members on target
              </p>
              <p className="text-neutral-600">
                {data.summary.accepted} accepted reports covering {data.summary.unique_issues} unique issue
                {data.summary.unique_issues !== 1 && 's'} · {data.summary.awaiting_review} awaiting review
              </p>
            </div>
          </div>

          <div className="overflow-x-auto rounded border border-divider bg-paper">
            <table className="w-full min-w-[520px] text-sm">
              <thead className="border-b border-divider text-left text-xs text-neutral-600">
                <tr><th className="px-4 py-2.5 font-normal">Rank</th><th className="px-4 py-2.5 font-normal">Name</th>
                  <th className="px-4 py-2.5 font-normal">Job role</th><th className="px-4 py-2.5 text-right font-normal">Accepted / target</th>
                  <th className="px-4 py-2.5 text-right font-normal">Achievement</th></tr>
              </thead>
              <tbody className="divide-y divide-divider">
                {data.rows.map((r) => (
                  <tr key={r.user_id} className={cn(r.user_id === user?.id && 'bg-accent-100/60')}>
                    <td className="px-4 py-2.5 tabular-nums">{r.rank ?? '—'}</td>
                    <td className="px-4 py-2.5">{r.name}</td>
                    <td className="px-4 py-2.5 text-neutral-700">{r.job_role ?? '—'}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{r.target ? `${r.accepted} / ${r.target}` : `${r.accepted} / —`}</td>
                    <td className={cn('px-4 py-2.5 text-right tabular-nums', r.met && 'font-semibold text-accent-700')}>
                      {r.achievement_pct === null ? 'No target' : `${r.achievement_pct}%`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-neutral-600">
            Ranked by achievement; ties share a rank and sort alphabetically. Each member's target is the one for the
            job role they held at the end of the month (today, for this month). Reports count in the month they were
            submitted, once accepted.
          </p>
        </>
      )}
    </div>
  );
}

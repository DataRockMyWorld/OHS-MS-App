import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { monthlyReportsApi } from '../api/monthlyReportsApi';
import { apiError, input, monthLabel, openBlob, secondary } from '../format';
import { useInputDefinitions, useReportList, useReportMutation } from '../hooks/useMonthlyReports';
import type { ReportListRow } from '../types';

function status(row: ReportListRow): { text: string; tone: string } {
  if (!row.status) return { text: 'Not started', tone: 'text-neutral-600' };
  if (row.status === 'approved') return { text: `Approved · Rev ${row.revision_number}`, tone: 'text-emerald-800' };
  if (row.latest_approved) return { text: `Correction in progress (Rev ${row.revision_number})`, tone: 'text-accent-800' };
  return { text: 'Draft', tone: 'text-accent-800' };
}

function InputSettings() {
  const { data = [] } = useInputDefinitions(true);
  const [label, setLabel] = useState('');
  const [unit, setUnit] = useState('count');
  const add = useReportMutation(() => monthlyReportsApi.saveInputDefinition({
    label, unit, code: label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 50),
    order: data.length,
  }));
  const toggle = useReportMutation((id: string) =>
    monthlyReportsApi.saveInputDefinition({ is_active: !data.find((d) => d.id === id)?.is_active }, id));
  return (
    <details className="rounded border border-divider bg-paper px-4 py-3 text-sm">
      <summary className="cursor-pointer text-accent-700">Monthly inputs · {data.filter((d) => d.is_active).length} in use</summary>
      <p className="mt-2 text-xs text-neutral-600">
        Figures entered by hand each month because the app doesn’t capture them. A retired input keeps its past values.
      </p>
      <ul className="mt-2 divide-y divide-divider">
        {data.map((d) => (
          <li key={d.id} className={cn('flex items-center gap-2 py-1.5', !d.is_active && 'text-neutral-500')}>
            <span className="min-w-0 flex-1">{d.label} <span className="text-xs text-neutral-500">({d.unit})</span></span>
            <button type="button" className="link text-xs" onClick={() => toggle.mutate(d.id)}>{d.is_active ? 'Retire' : 'Reuse'}</button>
          </li>
        ))}
      </ul>
      <form className="mt-2 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate(undefined, { onSuccess: () => setLabel('') }); }}>
        <input className={cn(input, 'w-auto flex-1')} placeholder="New input, e.g. Site inspections" aria-label="New input"
               value={label} onChange={(e) => setLabel(e.target.value)} />
        <select className={cn(input, 'w-auto')} aria-label="Unit" value={unit} onChange={(e) => setUnit(e.target.value)}>
          <option value="count">count</option>
          <option value="hours">hours</option>
        </select>
        <button type="submit" className={secondary} disabled={!label.trim() || add.isPending}>Add</button>
      </form>
      {(add.error || toggle.error) && <p role="alert" className="mt-2 text-red-700">{apiError(add.error ?? toggle.error)}</p>}
    </details>
  );
}

/** Monthly OHS reports: HSE prepares and approves; report viewers read approved revisions. */
export default function MonthlyReportsPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data = [], isLoading } = useReportList();

  async function pdf(row: ReportListRow) {
    const rev = row.latest_approved!.revision_number;
    openBlob(await monthlyReportsApi.snapshotPdf(row.month, rev), `OHS-report-${row.month}-rev${rev}.pdf`);
  }

  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div>
        <h1 className="font-heading text-[26px] font-medium text-ink">Monthly reports</h1>
        <p className="text-sm text-neutral-600">
          {manager
            ? 'Figures come from the records and monthly inputs; you write the narrative. Approval locks a snapshot and its PDF; corrections become the next revision.'
            : 'Approved monthly OHS reports.'}
        </p>
      </div>
      {manager && <InputSettings />}
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : data.length === 0 ? (
        <p className="text-sm text-neutral-600">No approved reports yet.</p>
      ) : (
        <ul className="divide-y divide-divider rounded border border-divider bg-paper">
          {data.map((row) => {
            const s = status(row);
            return (
              <li key={row.month} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 px-4 py-3">
                <Link to={`/monthly-reports/${row.month}`} className="link min-w-[9rem] font-medium">{monthLabel(row.month)}</Link>
                <span className={cn('min-w-0 flex-1 text-sm', s.tone)}>{s.text}</span>
                {row.latest_approved && (
                  <span className="text-xs text-neutral-600">
                    {row.latest_approved.approved_by}, {formatDate(row.latest_approved.approved_at)}
                    {row.latest_approved.pdf_status === 'ready' && (
                      <> · <button type="button" className="link" onClick={() => void pdf(row)}>PDF</button></>
                    )}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

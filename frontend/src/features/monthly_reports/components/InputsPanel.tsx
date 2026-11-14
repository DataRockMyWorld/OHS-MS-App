import { useState } from 'react';
import { cn, formatDateTime } from '@/lib/utils';
import { monthlyReportsApi } from '../api/monthlyReportsApi';
import { apiError, ghost, input, primary } from '../format';
import { useReportMutation } from '../hooks/useMonthlyReports';
import type { InputRow } from '../types';

function InputEditor({ month, row }: { month: string; row: InputRow }) {
  const [editing, setEditing] = useState(row.state === 'missing');
  const [value, setValue] = useState(row.value?.toString() ?? '');
  const [na, setNa] = useState(row.state === 'not_applicable');
  const [reason, setReason] = useState(row.na_reason);
  const save = useReportMutation(() => monthlyReportsApi.saveInput(month, {
    definition: row.definition, value: na || value === '' ? null : value, not_applicable: na, na_reason: na ? reason : '',
  }));
  const shown = row.state === 'entered' ? row.value?.toLocaleString('en-GB')
    : row.state === 'not_applicable' ? `Not applicable — ${row.na_reason}` : 'Missing';

  return (
    <li className="space-y-2 py-2.5">
      <div className="flex flex-wrap items-baseline gap-2 text-sm">
        <span className="min-w-0 flex-1">
          <b className="font-medium text-ink">{row.label}</b>
          {row.help_text && <span className="block text-xs text-neutral-600">{row.help_text}</span>}
        </span>
        <span className={cn('font-medium', row.state === 'missing' ? 'text-red-700' : 'text-ink')}>{shown}</span>
        {!editing && <button type="button" className="link text-xs" onClick={() => setEditing(true)}>Change</button>}
      </div>
      {row.entered_by && !editing && (
        <p className="text-[11px] text-neutral-600">{row.entered_by} · {formatDateTime(row.updated_at)}</p>
      )}
      {editing && (
        <form className="flex flex-wrap items-center gap-2"
              onSubmit={(e) => { e.preventDefault(); save.mutate(undefined, { onSuccess: () => setEditing(false) }); }}>
          {!na && (
            <input className={cn(input, 'w-36')} type="number" min={0} step="any" inputMode="decimal" aria-label={row.label}
                   value={value} onChange={(e) => setValue(e.target.value)} placeholder={row.unit === 'hours' ? 'hours' : 'count'} />
          )}
          <label className="flex items-center gap-1.5 text-sm">
            <input type="checkbox" checked={na} onChange={(e) => setNa(e.target.checked)} /> Not applicable
          </label>
          {na && (
            <input className={cn(input, 'min-w-[200px] flex-1')} placeholder="Reason (required)" aria-label={`${row.label} reason`}
                   value={reason} onChange={(e) => setReason(e.target.value)} />
          )}
          <button type="submit" className={primary} disabled={save.isPending || (!na && value === '' && row.state === 'missing')}>
            Save to inputs
          </button>
          {row.state !== 'missing' && <button type="button" className={ghost} onClick={() => setEditing(false)}>Cancel</button>}
          {save.error && <p role="alert" className="w-full text-sm text-red-700">{apiError(save.error)}</p>}
        </form>
      )}
    </li>
  );
}

/**
 * Monthly inputs: figures the app doesn't capture. Missing is never counted as
 * zero; approval waits until each is entered or marked not applicable.
 */
export default function InputsPanel({ month, inputs }: { month: string; inputs: InputRow[] }) {
  const missing = inputs.filter((i) => i.state === 'missing').length;
  return (
    <section id="inputs" className="card scroll-mt-20 p-4 sm:p-5">
      <p className="kicker">Monthly inputs</p>
      <p className="mt-1 text-xs text-neutral-600">
        {missing ? `${missing} missing — approval is blocked until each is entered or marked not applicable with a reason.`
          : 'All entered. Changes are kept with their history.'}
      </p>
      <ul className="mt-1 divide-y divide-divider">
        {inputs.map((row) => <InputEditor key={`${row.definition}-${row.state}-${row.value}`} month={month} row={row} />)}
      </ul>
    </section>
  );
}

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { trainingApi } from '../api/trainingApi';
import { apiError, openBlob, primary, secondary } from '../format';
import { useTrainingMutation } from '../hooks/useTraining';
import type { ImportResult } from '../types';

function Result({ r }: { r: ImportResult }) {
  return (
    <div className="space-y-3 text-sm">
      <p className={cn('rounded border px-3 py-2', r.applied ? 'border-emerald-300 bg-emerald-50 text-emerald-900' : 'border-divider bg-neutral-50 text-neutral-800')}>
        {r.applied ? `Imported ${r.file_name}: ${r.total_changes} change${r.total_changes === 1 ? '' : 's'} saved.`
          : `Preview of ${r.file_name}: ${r.total_changes} change${r.total_changes === 1 ? '' : 's'}. Nothing is saved yet.`}
      </p>
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-neutral-600"><tr><th className="py-1 font-medium">Sheet</th><th className="font-medium">New</th><th className="font-medium">Changed</th><th className="font-medium">Unchanged</th></tr></thead>
        <tbody className="divide-y divide-divider">
          {r.parts.map((p) => (
            <tr key={p.key}><td className="py-1.5">{p.label}</td><td className="tabular-nums">{p.new}</td><td className="tabular-nums">{p.changed}</td><td className="tabular-nums text-neutral-600">{p.unchanged}</td></tr>
          ))}
        </tbody>
      </table>
      {r.messages.length > 0 && (
        <div className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-amber-950">
          <p className="font-medium">To check in the workbook</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">{r.messages.map((m) => <li key={m}>{m}</li>)}</ul>
        </div>
      )}
      {r.changes.length > 0 && (
        <details>
          <summary className="cursor-pointer text-neutral-700">The changes{r.total_changes > r.changes.length && ` (first ${r.changes.length})`}</summary>
          <ul className="mt-2 max-h-80 divide-y divide-divider overflow-y-auto rounded border border-divider text-xs">
            {r.changes.map((c, i) => (
              <li key={i} className="flex gap-3 px-3 py-1.5">
                <span className="w-28 shrink-0 text-neutral-500">{c.part}</span>
                <span className="w-24 shrink-0 font-mono">{c.ref}</span>
                <span className={cn('w-16 shrink-0', c.outcome === 'new' ? 'text-emerald-800' : 'text-accent-800')}>{c.outcome}</span>
                <span className="min-w-0 text-neutral-700">{c.detail}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** Import the GPS-HRF-720-004 workbook (and the 720-009 register): preview first, then apply. Export writes the same layout. */
export default function ImportPage() {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const run = useTrainingMutation((apply: boolean) => trainingApi.importWorkbook(file!, apply));
  const exporter = useTrainingMutation(async (which: '720-004' | '720-009') => {
    const names = { '720-004': 'GPS-HRF-720-004_Competence_Training_Management.xlsx', '720-009': 'GPS-HRF-720-009_Authorization_Register.xlsx' };
    openBlob(await trainingApi.exportWorkbook(which), names[which], true);
  });
  return (
    <div className="mx-auto max-w-4xl space-y-5 px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/training" className="link text-sm">← Training and competence</Link>
      <h1 className="font-heading text-[26px] font-medium text-ink">Import / export workbook</h1>
      <section className="card space-y-3 p-4 sm:p-5">
        <p className="kicker">Import</p>
        <p className="text-sm text-neutral-700">
          GPS-HRF-720-004 (cover, employees, catalogue, role matrix, live assessment, training records, plan and delivery) or GPS-HRF-720-009
          (task catalogue and authorization register). Rows match on their permanent IDs. Only sheets in the file change, blank cells never erase
          anything, and nothing is deleted.
        </p>
        <input type="file" accept=".xlsx" aria-label="Workbook" className="block text-sm"
               onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }} />
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondary} disabled={!file || run.isPending} onClick={() => run.mutate(false, { onSuccess: setResult })}>
            {run.isPending && !result ? 'Reading…' : 'Preview'}</button>
          {result && !result.applied && result.total_changes > 0 && (
            <button type="button" className={primary} disabled={run.isPending} onClick={() => run.mutate(true, { onSuccess: setResult })}>
              Apply {result.total_changes} change{result.total_changes === 1 ? '' : 's'}</button>
          )}
        </div>
        {run.error && <p role="alert" className="text-sm text-red-700">{apiError(run.error)}</p>}
        {result && <Result r={result} />}
      </section>
      <section className="card space-y-3 p-4 sm:p-5">
        <p className="kicker">Export</p>
        <p className="text-sm text-neutral-700">The workbooks in their GPS layout, from the app’s records. Statuses are computed as in the workbook.</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondary} disabled={exporter.isPending} onClick={() => exporter.mutate('720-004')}>GPS-HRF-720-004 Competence &amp; Training</button>
          <button type="button" className={secondary} disabled={exporter.isPending} onClick={() => exporter.mutate('720-009')}>GPS-HRF-720-009 Authorization Register</button>
        </div>
        {exporter.error && <p role="alert" className="text-sm text-red-700">{apiError(exporter.error)}</p>}
      </section>
    </div>
  );
}

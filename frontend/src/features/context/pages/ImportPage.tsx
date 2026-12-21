import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { cn, formatDateTime } from '@/lib/utils';
import { contextApi } from '../api/contextApi';
import { apiError, openBlob, primary, secondary } from '../format';
import { contextKeys, useImportAction, useImports, useUpload } from '../hooks/useContext';
import { REGISTER_LABELS, type ImportBatch, type ImportPlan, type ImportRow, type Register } from '../types';

const ORDER: Register[] = ['issues', 'risks', 'parties'];
const EXPORTS: Register[] = ['issues', 'parties', 'risks', 'hira', 'legal', 'objectives'];
const STATUS_TEXT: Record<ImportRow['status'], string> = { new: 'New', changed: 'Changed', unchanged: 'Unchanged', error: 'Not imported' };
const STATUS_TONE: Record<ImportRow['status'], string> = {
  new: 'border-accent-400 bg-accent-100 text-accent-900', changed: 'border-amber-500 bg-amber-50 text-amber-900',
  unchanged: 'border-divider text-neutral-600', error: 'border-red-500 bg-red-50 text-red-800',
};

function show(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  const text = String(v);
  return text.length > 220 ? `${text.slice(0, 220)}…` : text;
}

function Exports() {
  const [busy, setBusy] = useState('');
  const [error, setError] = useState<unknown>(null);
  const download = async (reg: Register, blank: boolean) => {
    setBusy(`${reg}${blank}`);
    setError(null);
    try {
      const blob = await contextApi.exportFile(reg, blank);
      openBlob(blob, `${REGISTER_LABELS[reg].number}${blank ? '_template' : ''}.xlsx`, true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy('');
    }
  };
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <p className="kicker">Export</p>
      <p className="text-sm text-neutral-600">
        The registers in the GPS workbook layout: same sheets and columns, drop-downs and rating formulas. The app’s extra
        columns (owner, review date, HSP-400 details) follow the GPS columns, so an exported file imports back unchanged.
      </p>
      <ul className="divide-y divide-divider text-sm">
        {EXPORTS.map((reg) => (
          <li key={reg} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span><b>{REGISTER_LABELS[reg].title}</b> <span className="text-neutral-600">{REGISTER_LABELS[reg].number}</span></span>
            <span className="flex gap-2">
              <button type="button" className={secondary} disabled={!!busy} onClick={() => download(reg, false)}>
                {busy === `${reg}false` ? 'Preparing…' : 'Download'}</button>
              <button type="button" className={secondary} disabled={!!busy} onClick={() => download(reg, true)}>Blank template</button>
            </span>
          </li>
        ))}
      </ul>
      {error ? <p role="alert" className="text-sm text-red-700">{apiError(error)}</p> : null}
    </section>
  );
}

function Upload({ onDone }: { onDone: (b: ImportBatch) => void }) {
  const upload = useUpload();
  const [file, setFile] = useState<File | null>(null);
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <p className="kicker">Import a register workbook</p>
      <ol className="list-decimal space-y-1 pl-5 text-sm text-neutral-700">
        {ORDER.map((reg) => (
          <li key={reg}><b>{REGISTER_LABELS[reg].title}</b> ({REGISTER_LABELS[reg].number})
            {reg === 'risks' && <span className="text-neutral-600"> — it numbers the interested parties (IP-I-, IP-E-)</span>}
            {reg === 'parties' && <span className="text-neutral-600"> — its INT-/EXT- rows then match the parties by name</span>}
          </li>
        ))}
      </ol>
      <p className="text-sm text-neutral-700">The <b>GPS HIRA</b>, the <b>legal and other requirements register</b> and the yearly <b>objectives workbooks</b> import here too; each is recognised by its sheets and headings.</p>
      <p className="text-xs text-neutral-600">
        Nothing changes until you apply the preview. Rows are matched on REF NO.; only the columns in the file change, and
        rows missing from the file are listed, never deleted.
      </p>
      <form className="flex flex-wrap items-center gap-3" onSubmit={(e) => {
        e.preventDefault();
        if (file) upload.mutate({ file, createDepartments: false }, { onSuccess: onDone });
      }}>
        <input type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
               onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" aria-label="Register workbook" />
        <button className={primary} disabled={!file || upload.isPending}>{upload.isPending ? 'Reading…' : 'Preview import'}</button>
      </form>
      {upload.error && <p role="alert" className="text-sm text-red-700">{apiError(upload.error)}</p>}
    </section>
  );
}

function RowItem({ row }: { row: ImportRow }) {
  const [open, setOpen] = useState(row.status === 'error');
  const expandable = row.changes.length > 0 || row.messages.length > 0;
  return (
    <li className="py-2.5">
      <button type="button" className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 text-left" disabled={!expandable}
              onClick={() => setOpen(!open)} aria-expanded={expandable ? open : undefined}>
        <span className={cn('rounded-sm border px-1.5 py-0.5 text-xs', STATUS_TONE[row.status])}>{STATUS_TEXT[row.status]}</span>
        <span className="w-20 font-semibold tabular-nums text-accent-800">{row.ref || '—'}</span>
        <span className="min-w-0 flex-1 truncate text-sm">{row.title}</span>
        <span className="text-xs text-neutral-500">{row.sheet}, row {row.row}</span>
        {expandable && <span className="text-xs text-accent-700">{open ? 'Hide' : row.status === 'changed' ? `${row.changes.length} changes` : 'Details'}</span>}
      </button>
      {open && (
        <div className="mt-2 space-y-1 pl-2 text-xs">
          {row.messages.map((m) => <p key={m} className={row.status === 'error' ? 'text-red-800' : 'text-neutral-700'}>{m}</p>)}
          {/* What the import worked out for itself (targets, steps, figures) is shown for new rows too, to check. */}
          {row.status === 'new' && row.changes.filter((c) => c.field === c.label).map((c) => (
            <p key={c.field}><span className="text-neutral-500">{c.label}:</span> {show(c.after)}</p>
          ))}
          {row.status === 'changed' && row.changes.map((c) => (
            <p key={c.field}><span className="text-neutral-500">{c.label}:</span> <s className="text-neutral-500">{show(c.before)}</s> → {show(c.after)}</p>
          ))}
        </div>
      )}
    </li>
  );
}

function Plan({ plan, applied }: { plan: ImportPlan; applied: boolean }) {
  const [filter, setFilter] = useState<ImportRow['status'] | 'all'>(plan.counts.error ? 'error' : 'all');
  const rows = plan.rows.filter((r) => filter === 'all' || r.status === filter);
  return (
    <>
      <div className="flex flex-wrap gap-1.5">
        {(['all', 'new', 'changed', 'unchanged', 'error'] as const).map((s) => (
          <button key={s} type="button" aria-pressed={filter === s} onClick={() => setFilter(s)}
                  className={cn('rounded-sm px-2.5 py-1 text-xs', filter === s ? 'bg-accent text-white' : 'border border-divider bg-paper text-ink')}>
            {s === 'all' ? `All ${plan.rows.length}` : `${STATUS_TEXT[s]} ${plan.counts[s]}`}
          </button>
        ))}
      </div>
      {plan.sources_added.length > 0 && (
        <p className="text-sm"><b>{applied ? 'Added' : 'Will add'} to the 4.1 / 4.2 registers:</b> {plan.sources_added.join('; ')}</p>
      )}
      {plan.not_in_file.length > 0 && (
        <p className="text-sm text-neutral-700"><b>In the register but not in this file</b> (kept, not deleted): {plan.not_in_file.join(', ')}</p>
      )}
      <ul className="divide-y divide-divider">{rows.map((r) => <RowItem key={`${r.sheet}-${r.row}`} row={r} />)}</ul>
    </>
  );
}

function Preview({ batch, onChange }: { batch: ImportBatch; onChange: (b: ImportBatch | null) => void }) {
  const act = useImportAction();
  const applied = batch.status === 'applied';
  const plan = (applied ? batch.result : batch.preview) ?? batch.preview;
  const target = batch.register === 'hira' ? '/hira' : batch.register === 'legal' ? '/legal' : batch.register === 'objectives' ? `/objectives?year=${(batch.preview.meta as { year?: number } | undefined)?.year ?? ''}` : batch.register === 'risks' ? '/context/risks' : `/context?tab=${batch.register}`;
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="kicker">{applied ? 'Imported' : batch.status === 'discarded' ? 'Discarded' : 'Preview'}</p>
        <button type="button" className="link text-sm" onClick={() => onChange(null)}>Close</button>
      </div>
      <p className="text-sm">
        <b>{batch.register_display}</b> from <b>{batch.file_name}</b>
        {batch.document_number && <> · {batch.document_number}</>}{batch.revision && <> rev {batch.revision}</>}
        <span className="text-neutral-600"> · uploaded by {batch.uploaded_by}, {formatDateTime(batch.created_at)}</span>
      </p>
      {batch.register === 'risks' && <p className="text-xs text-neutral-600">Q1–Q4 ratings in the file are recorded for {plan.year}.</p>}

      {!applied && (plan.unmatched_departments.length > 0 || plan.departments_added.length > 0) && (
        <div className="rounded border border-divider bg-canvas px-3 py-2 text-sm">
          <p>Responsible names that are not departments yet: <b>{[...plan.unmatched_departments, ...plan.departments_added].join(', ')}</b>.</p>
          <label className="mt-1 inline-flex items-center gap-2">
            <input type="checkbox" checked={batch.preview.create_departments} disabled={act.isPending}
                   onChange={(e) => act.mutate({ id: batch.id, step: 'preview', createDepartments: e.target.checked }, { onSuccess: onChange })} />
            Add them as departments
          </label>
          <p className="text-xs text-neutral-600">Left unticked, they stay as a responsibility note on each entry. Untick for names such as “All functions”.</p>
        </div>
      )}

      {plan.validation && plan.validation.length > 0 && (
        <details className="rounded border border-divider px-3 py-2 text-sm">
          <summary className="cursor-pointer">Validation actions: {plan.validation.filter((v) => v.status === 'new').length} new,{' '}
            {plan.validation.filter((v) => v.status === 'changed').length} changed, {plan.validation.filter((v) => v.status === 'unchanged').length} unchanged</summary>
          <ul>{plan.validation.map((v) => <RowItem key={v.ref} row={v} />)}</ul>
        </details>
      )}
      {plan.control && (
        <ul className="rounded border border-divider px-3"><RowItem row={plan.control} /></ul>
      )}
      <Plan plan={plan} applied={applied} />

      {batch.status === 'previewed' && (
        <div className="flex flex-wrap items-center gap-2 border-t border-divider pt-3">
          <button type="button" className={primary} disabled={act.isPending || plan.counts.new + plan.counts.changed + (plan.control && ['new', 'changed'].includes(plan.control.status) ? 1 : 0)
            + (plan.validation ?? []).filter((v) => ['new', 'changed'].includes(v.status)).length === 0}
                  onClick={() => act.mutate({ id: batch.id, step: 'apply' }, { onSuccess: onChange })}>
            Apply: {plan.counts.new} new, {plan.counts.changed} changed{plan.control && plan.control.status !== 'unchanged' && plan.control.status !== 'error' ? ', document control' : ''}
          </button>
          <button type="button" className={secondary} disabled={act.isPending}
                  onClick={() => act.mutate({ id: batch.id, step: 'discard' }, { onSuccess: () => onChange(null) })}>Discard</button>
          {plan.counts.error > 0 && <span className="text-xs text-red-800">{plan.counts.error} rows will not be imported.</span>}
        </div>
      )}
      {applied && <Link to={target} className="link text-sm">Open the register →</Link>}
      {act.error && <p role="alert" className="text-sm text-red-700">{apiError(act.error)}</p>}
    </section>
  );
}

/** Excel import and export of the three GPS registers. HSE Manager only. */
export default function ImportPage() {
  const [params, setParams] = useSearchParams();
  const batchId = params.get('batch');
  const { data: batch } = useQuery({
    queryKey: [...contextKeys.all, 'import', batchId], queryFn: () => contextApi.importBatch(batchId!), enabled: !!batchId,
  });
  const { data: recent = [] } = useImports();
  const choose = (b: ImportBatch | null) => setParams(b ? { batch: b.id } : {}, { replace: true });

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div>
        <Link to="/context" className="link text-sm">← Context of the organization</Link>
        <h1 className="mt-1 font-heading text-[26px] font-medium text-ink">Import / export</h1>
        <p className="text-sm text-neutral-600">The app is the master copy of the registers; Excel is a way in and out.</p>
      </div>
      {batch ? <Preview batch={batch} onChange={choose} /> : <Upload onDone={choose} />}
      <Exports />
      {recent.length > 0 && (
        <section className="card p-4 sm:p-5 space-y-2 text-sm">
          <p className="kicker">Recent imports</p>
          <ul className="divide-y divide-divider">
            {recent.map((b) => (
              <li key={b.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
                <button type="button" className="link text-left" onClick={() => setParams({ batch: b.id })}>{b.file_name}</button>
                <span className="text-xs text-neutral-600">{REGISTER_LABELS[b.register].title} · {b.status} · {b.uploaded_by}, {formatDateTime(b.created_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

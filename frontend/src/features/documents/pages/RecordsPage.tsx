import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useSites } from '@/features/observations/hooks/useObservations';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime, formatFileSize } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import DocumentTabs from '../components/DocumentTabs';
import { apiError, ghost, input, label, openBlob, primary, secondary, today } from '../format';
import { useDocumentMutation, useDocuments, useRecordClasses, useRecords } from '../hooks/useDocuments';
import type { RetainedRecord } from '../types';

function NewRecord({ onDone }: { onDone: () => void }) {
  const { data: classes = [] } = useRecordClasses();
  const { data: forms = [] } = useDocuments({ category: 'form' });
  const { data: sites = [] } = useSites();
  const [values, setValues] = useState({
    record_class: '', form: '', title: '', record_date: today(), site: '', job_reference: '', responsible_name: '',
  });
  const [file, setFile] = useState<File | null>(null);
  const create = useDocumentMutation(() => documentsApi.createRecord(values, file!));
  const set = (key: keyof typeof values, value: string) => setValues((v) => ({ ...v, [key]: value }));
  return (
    <form className="card p-4 sm:p-5 space-y-3" onSubmit={(e) => { e.preventDefault(); create.mutate(undefined, { onSuccess: onDone }); }}>
      <p className="kicker">File a record</p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label><span className={label}>Record class</span>
          <select className={input} required value={values.record_class} onChange={(e) => set('record_class', e.target.value)}>
            <option value="">Choose…</option>
            {classes.filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name} · {c.retention_rule}</option>)}
          </select></label>
        <label><span className={label}>Made on form (optional)</span>
          <select className={input} value={values.form} onChange={(e) => set('form', e.target.value)}>
            <option value="">—</option>
            {forms.map((f) => <option key={f.id} value={f.id}>{f.doc_number} {f.title}</option>)}
          </select></label>
        <label className="sm:col-span-2"><span className={label}>Title</span>
          <input className={input} required value={values.title} onChange={(e) => set('title', e.target.value)}
                 placeholder="e.g. Hot work permit, tank 2" /></label>
        <label><span className={label}>Record date</span>
          <input className={input} type="date" max={today()} required value={values.record_date} onChange={(e) => set('record_date', e.target.value)} /></label>
        <label><span className={label}>Responsible person</span>
          <input className={input} required value={values.responsible_name} onChange={(e) => set('responsible_name', e.target.value)} /></label>
        <label><span className={label}>Station</span>
          <select className={input} value={values.site} onChange={(e) => set('site', e.target.value)}>
            <option value="">—</option>
            {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select></label>
        <label><span className={label}>Job, asset or equipment</span>
          <input className={input} value={values.job_reference} onChange={(e) => set('job_reference', e.target.value)} /></label>
      </div>
      <label className="block"><span className={label}>Scan or photo (PDF or image)</span>
        <input type="file" required accept="application/pdf,image/*" className="block text-sm" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
      <p className="text-xs text-neutral-600">Filed records can’t be changed. A correction adds a new file and keeps the original.</p>
      {create.error && <p role="alert" className="text-sm text-red-700">{apiError(create.error)}</p>}
      <div className="flex gap-2">
        <button type="submit" className={primary} disabled={create.isPending || !file}>File record</button>
        <button type="button" className={ghost} onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

function RecordRow({ record }: { record: RetainedRecord }) {
  const { user } = useAuth();
  const [mode, setMode] = useState<'correct' | 'dispose' | null>(null);
  const [note, setNote] = useState('');
  const [authorizedBy, setAuthorizedBy] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const latest = [...record.files].reverse().find((f) => !record.files.some((g) => g.corrects === f.id)) ?? record.files[0];
  const correct = useDocumentMutation(() => documentsApi.correctRecord(record.id, latest.id, note, file!));
  const dispose = useDocumentMutation(() => documentsApi.disposeRecord(record.id, { authorized_by: authorizedBy, note }));
  const due = !record.disposed_at && record.retain_until && record.retain_until < today();
  const done = () => { setMode(null); setNote(''); setFile(null); };

  async function open(fileId: string, name: string) {
    openBlob(await documentsApi.recordFile(record.id, fileId), name);
  }

  return (
    <li className={cn('card space-y-2 p-4 sm:p-5', record.disposed_at && 'text-neutral-500')}>
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="font-mono text-[11px] font-semibold text-neutral-600">{record.reference_number}</span>
        <span className="min-w-0 flex-1 text-ink">{record.title}</span>
        <span className="text-xs text-neutral-600">{record.record_class_name}</span>
      </div>
      <p className="text-xs text-neutral-600">
        {formatDate(record.record_date)} · {record.responsible_name}
        {record.site_name && ` · ${record.site_name}`}{record.job_reference && ` · ${record.job_reference}`}
        {record.form && <> · form <Link className="link" to={`/documents/${record.form.id}`}>{record.form.doc_number}</Link></>}
        {' · '}{record.retain_until ? `keep until ${formatDate(record.retain_until)}` : 'event-based retention'}
        {due && <b className="text-red-700"> · retention ended</b>}
      </p>
      <ul className="space-y-1 text-sm">
        {record.files.map((f) => (
          <li key={f.id}>
            {f.available
              ? <button type="button" className="link" onClick={() => void open(f.id, f.file_name)}>{f.file_name}</button>
              : <span>{f.file_name} (destroyed)</span>}
            <span className="text-xs text-neutral-600"> · {formatFileSize(f.size)} · {f.uploaded_by.full_name} · {formatDateTime(f.created_at)}</span>
            {record.files.some((g) => g.corrects === f.id) && <span className="text-xs text-neutral-600"> · corrected</span>}
            {f.corrects && <span className="block text-xs text-neutral-600">Correction: {f.correction_note}</span>}
          </li>
        ))}
      </ul>
      {record.disposed_at && (
        <p className="text-xs">Disposed {formatDateTime(record.disposed_at)} by {record.disposed_by?.full_name}, authorized by {record.disposal_authorized_by}{record.disposal_note && ` — ${record.disposal_note}`}</p>
      )}
      {!record.disposed_at && (
        <div className="flex flex-wrap gap-2">
          {can.maintainDocuments(user) && mode !== 'correct' && <button type="button" className={ghost} onClick={() => setMode('correct')}>Correct…</button>}
          {hasCapability(user, 'ohs.manage') && mode !== 'dispose' && (due || !record.retain_until) && (
            <button type="button" className={ghost} onClick={() => setMode('dispose')}>Record disposal…</button>
          )}
        </div>
      )}
      {mode === 'correct' && (
        <div className="space-y-2 rounded border border-divider p-3">
          <input className={input} placeholder="What was corrected" aria-label="Correction note" value={note} onChange={(e) => setNote(e.target.value)} />
          <input type="file" accept="application/pdf,image/*" className="block text-sm" aria-label="Corrected file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <div className="flex gap-2">
            <button type="button" className={secondary} disabled={!file || !note.trim() || correct.isPending} onClick={() => correct.mutate(undefined, { onSuccess: done })}>Add correction</button>
            <button type="button" className={ghost} onClick={done}>Cancel</button>
          </div>
        </div>
      )}
      {mode === 'dispose' && (
        <div className="space-y-2 rounded border border-divider p-3">
          <input className={input} placeholder="Authorized by (record owner) and how" aria-label="Authorized by" value={authorizedBy} onChange={(e) => setAuthorizedBy(e.target.value)} />
          <input className={input} placeholder={record.retain_until ? 'Note (optional)' : 'Why the retention period has ended'} aria-label="Disposal note" value={note} onChange={(e) => setNote(e.target.value)} />
          <p className="text-xs text-neutral-600">The files are destroyed. This entry stays as the disposal log.</p>
          <div className="flex gap-2">
            <button type="button" className={primary} disabled={dispose.isPending} onClick={() => dispose.mutate(undefined, { onSuccess: done })}>Destroy files</button>
            <button type="button" className={ghost} onClick={done}>Cancel</button>
          </div>
        </div>
      )}
      {(correct.error || dispose.error) && <p role="alert" className="text-sm text-red-700">{apiError(correct.error ?? dispose.error)}</p>}
    </li>
  );
}

/** Retained records (HSP-750 §8): completed forms, permits, training evidence. */
export default function RecordsPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [q, setQ] = useState('');
  const [recordClass, setRecordClass] = useState('');
  const [dueOnly, setDueOnly] = useState(params.get('due_disposal') === '1');
  const [filing, setFiling] = useState(false);
  const { data: classes = [] } = useRecordClasses();
  const { data, isLoading } = useRecords({
    q: q.trim() || undefined, record_class: recordClass || undefined, due_disposal: dueOnly ? 1 : undefined,
  });
  const rows = data?.results ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Records</h1>
          <p className="text-sm text-neutral-600">
            Completed forms, permits, toolbox talks and other evidence, kept against loss and alteration for their retention period.
          </p>
        </div>
        {can.maintainDocuments(user) && !filing && <button type="button" className={primary} onClick={() => setFiling(true)}>File a record</button>}
      </div>
      <DocumentTabs />
      {filing && <NewRecord onDone={() => setFiling(false)} />}

      <div className="flex flex-wrap items-center gap-2">
        <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search reference, title, job" value={q}
               onChange={(e) => setQ(e.target.value)} aria-label="Search records" />
        <select className={cn(input, 'w-auto')} value={recordClass} onChange={(e) => setRecordClass(e.target.value)} aria-label="Record class">
          <option value="">All classes</option>
          {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label className="flex items-center gap-1.5 text-sm text-neutral-700">
          <input type="checkbox" checked={dueOnly} onChange={(e) => setDueOnly(e.target.checked)} /> Retention ended
        </label>
      </div>
      {classes.length === 0 && (
        <p className="text-sm text-neutral-600">
          Set up the <Link className="link" to="/documents/retention">retention schedule</Link> before filing records.
        </p>
      )}
      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : rows.length === 0 ? (
        <p className="text-sm text-neutral-600">No records.</p>
      ) : (
        <ul className="space-y-3">{rows.map((r) => <RecordRow key={r.id} record={r} />)}</ul>
      )}
      {(data?.count ?? 0) > rows.length && <p className="text-xs text-neutral-600">Showing the latest {rows.length} of {data?.count}. Search to narrow.</p>}
    </div>
  );
}

import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { cn, formatDate } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import { ContentView } from '../components/ContentEditor';
import { apiError, ghost, input, label, primary, sectionNumbers, today } from '../format';
import { useDocumentMutation } from '../hooks/useDocuments';
import type { ImportPerson, ImportPreview } from '../types';

type Dates = { prepared_on: string; reviewed_on: string; approved_on: string; effective_date: string };

function PersonRow({ heading, person, date, onDate, required }: {
  heading: string; person: ImportPerson; date: string; onDate: (v: string) => void; required?: boolean;
}) {
  return (
    <tr className="align-top">
      <th scope="row" className="py-2 pr-3 text-left font-normal text-neutral-600">{heading}</th>
      <td className="py-2 pr-3">{person.name || <span className="text-red-700">not given</span>}
        {person.role && <span className="block text-xs text-neutral-600">{person.role}</span>}</td>
      <td className="py-2">
        <input type="date" className={cn(input, 'w-40')} max={today()} value={date} aria-label={`${heading} date`}
               onChange={(e) => onDate(e.target.value)} />
        {!person.date && (
          <span className={cn('mt-1 block text-xs', required ? 'text-red-700' : 'text-neutral-600')}>
            {required ? 'Not in the footer; record it.' : 'Not in the footer; prints “Not separately recorded” if left blank.'}
          </span>
        )}
      </td>
    </tr>
  );
}

/**
 * Bring an approved document in from its Word file, or from its approved PDF
 * when the Word source is gone: the text becomes the editable master and the
 * PDF is produced in the GPS layout. Nothing is saved until Import.
 */
export default function ImportDocxPage() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [approvedPdf, setApprovedPdf] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [reading, setReading] = useState(false);
  const [readError, setReadError] = useState<unknown>(null);
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [dates, setDates] = useState<Dates>({ prepared_on: '', reviewed_on: '', approved_on: '', effective_date: '' });
  const [showText, setShowText] = useState(false);

  const fromPdf = Boolean(file?.name.toLowerCase().endsWith('.pdf'));
  const apply = useDocumentMutation(() => documentsApi.importDocx(file!, {
    title, change_summary: summary, ...dates,
  }, fromPdf ? null : approvedPdf));

  async function read(chosen: File) {
    setFile(chosen);
    setPreview(null);
    setReadError(null);
    setReading(true);
    try {
      const p = await documentsApi.previewDocx(chosen);
      setPreview(p);
      setTitle(p.suggested_title);
      setSummary('');
      setShowText(false);
      setDates({
        prepared_on: p.prepared.date ?? '', reviewed_on: p.reviewed.date ?? '', approved_on: p.approved.date ?? '',
        effective_date: p.effective_date ?? '',
      });
    } catch (e) {
      setReadError(e);
    } finally {
      setReading(false);
    }
  }

  const ownRow = preview?.history.some((h) => h.revision === preview.revision_label);
  const needsSummary = Boolean(preview && !ownRow && preview.revision_label !== '00');
  const blocked = !preview || preview.already_registered || !title.trim() || !dates.approved_on || !dates.effective_date
    || (needsSummary && !summary.trim());
  const set = (key: keyof Dates) => (v: string) => setDates((d) => ({ ...d, [key]: v }));
  const numbers = sectionNumbers(preview?.content.sections ?? []);
  const sop = /STANDARD OPERATING|INSTRUCTION/i.test(preview?.type_text ?? '');
  const tables = preview?.content.sections.reduce((n, s) => n + s.blocks.filter((b) => b.type === 'table').length, 0) ?? 0;

  return (
    <div className="mx-auto max-w-4xl space-y-5 px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/documents/register" className="link text-sm">← Register</Link>
      <header className="space-y-1">
        <h1 className="font-heading text-[26px] font-medium text-ink">Import an approved document</h1>
        <p className="text-sm text-neutral-600">
          From its Word file, or from the approved PDF when the Word file is gone. The text becomes the editable master and the
          controlled PDF is produced in the GPS layout. Approval names and dates are read from the footer, earlier revisions
          from the cover. Nothing is saved until you import.
        </p>
      </header>

      <section className="card space-y-3 p-5">
        <label className="block">
          <span className={label}>Word file (.docx) or approved PDF</span>
          <input type="file" className="block text-sm"
                 accept=".docx,.pdf,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                 onChange={(e) => { const f = e.target.files?.[0]; if (f) void read(f); }} />
        </label>
        {file && !fromPdf && (
          <label className="block">
            <span className={label}>The approved PDF, as signed (optional: kept as the approval evidence)</span>
            <input type="file" className="block text-sm" accept="application/pdf" onChange={(e) => setApprovedPdf(e.target.files?.[0] ?? null)} />
          </label>
        )}
        {fromPdf && <p className="text-xs text-neutral-600">The text is read from the PDF, and the PDF itself is kept as the approval evidence.</p>}
        {reading && <p className="text-sm text-neutral-600">Reading {file?.name}…</p>}
        {readError ? <p role="alert" className="text-sm text-red-700">{apiError(readError)}</p> : null}
      </section>

      {preview && (
        <>
          {preview.already_registered && (
            <p className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">
              {preview.doc_number} is already registered. IDs are never reused: start a new revision on that document instead.
            </p>
          )}
          {preview.warnings.length > 0 && (
            <div className="rounded border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <p className="font-semibold">Check before importing</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">{preview.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
            </div>
          )}

          <section className="card space-y-4 p-5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-[160px_minmax(0,1fr)_120px]">
              <div><span className={label}>Document number</span><p className="py-2 font-mono text-sm font-semibold">{preview.doc_number || '—'}</p></div>
              <label><span className={label}>Title</span>
                <input className={input} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
              <div><span className={label}>Revision</span><p className="py-2 text-sm">Rev {preview.revision_label || '—'}</p></div>
            </div>
            <p className="text-sm text-neutral-700">Type: {preview.type_text || 'not given (registered as a system procedure)'}</p>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-neutral-600">
                  <tr><th className="pb-1 font-normal" /><th className="pb-1 font-normal">Name and role</th><th className="pb-1 font-normal">Date</th></tr>
                </thead>
                <tbody className="divide-y divide-divider">
                  <PersonRow heading="Prepared by" person={preview.prepared} date={dates.prepared_on} onDate={set('prepared_on')} />
                  <PersonRow heading="Reviewed by" person={preview.reviewed} date={dates.reviewed_on} onDate={set('reviewed_on')} />
                  <PersonRow heading="Approved by" person={preview.approved} date={dates.approved_on} onDate={set('approved_on')} required />
                  <tr className="align-top">
                    <th scope="row" className="py-2 pr-3 text-left font-normal text-neutral-600">Effective</th>
                    <td className="py-2 pr-3 text-neutral-600">Released from</td>
                    <td className="py-2"><input type="date" className={cn(input, 'w-40')} value={dates.effective_date} aria-label="Effective date"
                                                onChange={(e) => set('effective_date')(e.target.value)} /></td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div className="space-y-1.5 text-sm">
              <p className={label}>Revision history on the cover</p>
              {preview.history.length === 0 ? <p className="text-neutral-600">No rows.</p> : (
                <ul className="space-y-1">
                  {preview.history.map((h) => (
                    <li key={h.revision + h.description}><b>Rev {h.revision}</b> · {formatDate(h.date)} · {h.description}</li>
                  ))}
                </ul>
              )}
              {needsSummary && (
                <label className="block pt-1">
                  <span className={label}>What changed in Rev {preview.revision_label}? (the cover has no row for it)</span>
                  <textarea className={cn(input, 'min-h-[64px]')} value={summary} onChange={(e) => setSummary(e.target.value)} />
                </label>
              )}
            </div>

            <div className="space-y-2 border-t border-divider pt-3 text-sm">
              <p>
                <b>{preview.content.sections.length} sections</b>, {tables} tables.{' '}
                <button type="button" className="link" onClick={() => setShowText((v) => !v)}>{showText ? 'Hide the text' : 'Show the text'}</button>
              </p>
              {!showText && (
                <ol className="space-y-0.5 pl-1 text-neutral-700">
                  {preview.content.sections.map((s, i) => (
                    <li key={i}><span className="inline-block w-6 tabular-nums text-neutral-500">{numbers[i] && `${numbers[i]}.`}</span>{s.heading}</li>
                  ))}
                </ol>
              )}
              {showText && (
                <div className="max-h-[520px] overflow-y-auto rounded border border-divider p-4">
                  <ContentView content={preview.content} numberSubheadings={sop} />
                </div>
              )}
            </div>
          </section>

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className={primary} disabled={blocked || apply.isPending}
                    onClick={() => apply.mutate(undefined, { onSuccess: (d) => navigate(`/documents/${d.id}?tab=text`) })}>
              {apply.isPending ? 'Importing and producing the PDF…' : `Import ${preview.doc_number} Rev ${preview.revision_label}`}
            </button>
            <Link to="/documents/register" className={ghost}>Cancel</Link>
            {!approvedPdf && !fromPdf && <span className="text-xs text-neutral-600">No signed PDF attached: the import itself is recorded as the evidence trail.</span>}
          </div>
          {apply.error ? <p role="alert" className="text-sm text-red-700">{apiError(apply.error)}</p> : null}
          <p className="text-xs text-neutral-600">
            The revision is recorded as approved and released on these dates. Staff aren’t notified: it is already in use.
          </p>
        </>
      )}
    </div>
  );
}

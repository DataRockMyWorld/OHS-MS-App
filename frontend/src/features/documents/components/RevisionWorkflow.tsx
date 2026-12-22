import { useState } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatFileSize } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import { apiError, ghost, input, label, openBlob, primary, revisionLabel, secondary, today } from '../format';
import { useDocumentMutation } from '../hooks/useDocuments';
import type { DocumentDetail, Revision } from '../types';
import PdfPreview from './PdfPreview';

const STEPS = ['Draft', 'Approval recorded', 'Scheduled', 'Current'] as const;

function Steps({ revision }: { revision: Revision }) {
  const at = { draft: 0, approved: 1, scheduled: 2, current: 3 }[revision.state as string] ?? 0;
  return (
    <ol className="flex flex-wrap items-center gap-1.5 text-xs" aria-label="Revision lifecycle">
      {STEPS.map((step, i) => (
        <li key={step} className="flex items-center gap-1.5">
          <span className={cn('rounded-sm px-2 py-0.5',
            i === at ? 'bg-accent-100 font-semibold text-accent-800' : i < at ? 'text-ink' : 'text-neutral-500')}>
            {step === 'Scheduled' && revision.effective_date ? `Scheduled ${formatDate(revision.effective_date)}` : step}
          </span>
          {i < STEPS.length - 1 && <span className="text-neutral-400">→</span>}
        </li>
      ))}
    </ol>
  );
}

function Reason({ title, action, onSubmit, pending, danger }: {
  title: string; action: string; onSubmit: (reason: string) => void; pending: boolean; danger?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  if (!open) {
    return <button type="button" className={danger ? ghost : secondary} onClick={() => setOpen(true)}>{action}…</button>;
  }
  return (
    <div className="w-full space-y-2">
      <label className="block">
        <span className={label}>{title}</span>
        <input className={input} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      <div className="flex gap-2">
        <button type="button" className={primary} disabled={!reason.trim() || pending} onClick={() => onSubmit(reason)}>{action}</button>
        <button type="button" className={ghost} onClick={() => setOpen(false)}>Back</button>
      </div>
    </div>
  );
}

function DraftDetails({ document, revision }: { document: DocumentDetail; revision: Revision }) {
  const external = document.category === 'external';
  const [values, setValues] = useState({
    change_type: revision.change_type, change_summary: revision.change_summary, author_name: revision.author_name,
    author_role: revision.author_role, prepared_on: revision.prepared_on ?? '', edition: revision.edition, technical_reviewer_name: revision.technical_reviewer_name,
    technical_reviewed_on: revision.technical_reviewed_on ?? '',
  });
  const save = useDocumentMutation(() => documentsApi.updateRevision(revision.id, {
    ...values, technical_reviewed_on: values.technical_reviewed_on || null, prepared_on: values.prepared_on || null,
  }));
  const [previewing, setPreviewing] = useState<unknown>(null);
  async function preview() {
    setPreviewing(null);
    try {
      openBlob(await documentsApi.preview(revision.id), `${document.doc_number}_Rev${String(revision.revision_number).padStart(2, '0')}_preview.pdf`);
    } catch (e) {
      setPreviewing(e);
    }
  }
  const upload = useDocumentMutation(({ kind, file }: { kind: 'file' | 'source'; file: File }) =>
    documentsApi.upload(revision.id, kind, file));
  const set = (key: keyof typeof values, value: string) => setValues((v) => ({ ...v, [key]: value }));

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3">
        {revision.revision_number > 0 && !external && (
          <label>
            <span className={label}>Kind of change</span>
            <select className={input} value={values.change_type} onChange={(e) => set('change_type', e.target.value)}>
              <option value="substantive">Change (full review and approval route)</option>
              <option value="editorial">Editorial correction (needs a documented delegation)</option>
            </select>
          </label>
        )}
        {external ? (
          <>
            <label><span className={label}>Current edition</span>
              <input className={input} placeholder="e.g. 2025 edition, Rev C" value={values.edition} onChange={(e) => set('edition', e.target.value)} /></label>
            <label><span className={label}>Source and edition checked by</span>
              <input className={input} value={values.technical_reviewer_name} onChange={(e) => set('technical_reviewer_name', e.target.value)} /></label>
            <label><span className={label}>Checked on</span>
              <input className={input} type="date" max={today()} value={values.technical_reviewed_on} onChange={(e) => set('technical_reviewed_on', e.target.value)} /></label>
          </>
        ) : (
          <fieldset className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <legend className={cn(label, 'sm:col-span-3')}>Prepared by{revision.has_content && ' (printed in the footer)'}</legend>
            <input className={input} aria-label="Author" placeholder="Name" value={values.author_name} onChange={(e) => set('author_name', e.target.value)} />
            <input className={input} aria-label="Author's role" placeholder="Role" value={values.author_role} onChange={(e) => set('author_role', e.target.value)} />
            <input className={input} aria-label="Prepared on" type="date" max={today()} value={values.prepared_on} onChange={(e) => set('prepared_on', e.target.value)} />
          </fieldset>
        )}
        <label>
          <span className={label}>{external ? 'Changes assessed (what changed, and controls or training updated)' : 'Revision history: changed sections and reason'}</span>
          <textarea className={cn(input, 'min-h-[72px]')} value={values.change_summary} onChange={(e) => set('change_summary', e.target.value)} />
        </label>
      </div>
      <button type="button" className={secondary} disabled={save.isPending} onClick={() => save.mutate(undefined)}>Save draft details</button>
      {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}

      {revision.has_content ? (
        <div className="space-y-2 border-t border-divider pt-3 text-sm">
          <p><b>Controlled copy (PDF):</b> produced from the text when approval is recorded, then fixed.</p>
          <button type="button" className={secondary} onClick={() => void preview()}>Preview PDF</button>
          {previewing ? <p role="alert" className="text-red-700">{apiError(previewing)}</p> : null}
        </div>
      ) : (
      <div className="space-y-2 border-t border-divider pt-3 text-sm">
        <p>
          <b>{external ? 'Document (PDF, optional with a link)' : 'Controlled copy (PDF)'}:</b>{' '}
          {revision.has_file ? <>{revision.file_name} · {formatFileSize(revision.file_size ?? 0)} · SHA-256 {revision.file_sha256.slice(0, 12)}…</> : 'not uploaded'}
        </p>
        <input type="file" accept="application/pdf" aria-label="Upload PDF" className="block text-sm"
               onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate({ kind: 'file', file: f }); e.target.value = ''; }} />
        {!external && (
          <>
            <p><b>Editable source (optional, controllers only):</b> {revision.source_file_name || 'none'}</p>
            <input type="file" aria-label="Upload source file" className="block text-sm"
                   accept=".doc,.docx,.xls,.xlsx,.ppt,.pptx,.odt,.ods"
                   onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate({ kind: 'source', file: f }); e.target.value = ''; }} />
          </>
        )}
        {upload.isPending && <p className="text-neutral-600">Uploading…</p>}
        {upload.error && <p role="alert" className="text-red-700">{apiError(upload.error)}</p>}
      </div>
      )}
    </div>
  );
}

function ApprovalForm({ document, revision }: { document: DocumentDetail; revision: Revision }) {
  const editorial = revision.change_type === 'editorial';
  const temporary = document.category === 'temporary_instruction';
  const [values, setValues] = useState({
    technical_reviewer_name: revision.technical_reviewer_name, technical_reviewer_role: revision.technical_reviewer_role,
    technical_reviewed_on: revision.technical_reviewed_on ?? '',
    ohs_reviewed_on: today(), approver_name: '', approver_role: document.approval_authority, approved_on: today(),
    delegation_reference: '',
  });
  const [evidence, setEvidence] = useState<File | null>(null);
  const record = useDocumentMutation(() => documentsApi.recordApproval(revision.id, values, evidence));
  const set = (key: keyof typeof values, value: string) => setValues((v) => ({ ...v, [key]: value }));
  const needsDelegation = editorial
    || (document.approval_authority && values.approver_role.trim().toLowerCase() !== document.approval_authority.trim().toLowerCase());

  return (
    <div className="space-y-3 border-t border-divider pt-3">
      <p className="kicker">Record approval</p>
      <p className="text-xs text-neutral-600">
        Approval happens outside the app (signature or traceable electronic approval). Record who reviewed and approved
        it, and attach the evidence. The author may not be the sole reviewer and approver.
      </p>
      {!editorial && !temporary && (
        <fieldset className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <legend className={cn(label, 'sm:col-span-3')}>{document.technical_review_label}</legend>
          <input className={input} aria-label="Reviewer name" placeholder="Name" value={values.technical_reviewer_name} onChange={(e) => set('technical_reviewer_name', e.target.value)} />
          <input className={input} aria-label="Reviewer role" placeholder="Role" value={values.technical_reviewer_role} onChange={(e) => set('technical_reviewer_role', e.target.value)} />
          <input className={input} aria-label="Technical review date" type="date" max={today()} value={values.technical_reviewed_on} onChange={(e) => set('technical_reviewed_on', e.target.value)} />
        </fieldset>
      )}
      <label className="block">
        <span className={label}>OHS review by you (HSE Manager), date{editorial || temporary ? ' (optional)' : ''}</span>
        <input className={input} type="date" max={today()} value={values.ohs_reviewed_on} onChange={(e) => set('ohs_reviewed_on', e.target.value)} />
      </label>
      <fieldset className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <legend className={cn(label, 'sm:col-span-3')}>Approved by{document.approval_authority && ` (authority: ${document.approval_authority})`}</legend>
        <input className={input} aria-label="Approver name" placeholder="Name" value={values.approver_name} onChange={(e) => set('approver_name', e.target.value)} />
        <input className={input} aria-label="Approver role" placeholder="Role" value={values.approver_role} onChange={(e) => set('approver_role', e.target.value)} />
        <input className={input} aria-label="Approval date" type="date" max={today()} value={values.approved_on} onChange={(e) => set('approved_on', e.target.value)} />
      </fieldset>
      {needsDelegation && (
        <label className="block">
          <span className={label}>{editorial ? 'Delegation covering editorial corrections' : 'Approval matrix entry or MD delegation'}</span>
          <input className={input} value={values.delegation_reference} onChange={(e) => set('delegation_reference', e.target.value)} />
        </label>
      )}
      <label className="block">
        <span className={label}>Approval evidence (signed page, approval email as PDF, or photo)</span>
        <input type="file" accept="application/pdf,image/jpeg,image/png,.eml,.msg" className="block text-sm"
               onChange={(e) => setEvidence(e.target.files?.[0] ?? null)} />
      </label>
      {revision.has_content && (
        <p className="text-xs text-neutral-600">Recording the approval produces the controlled PDF with these names and dates, and fixes it.</p>
      )}
      <button type="button" className={primary} disabled={record.isPending || !evidence} onClick={() => record.mutate(undefined)}>
        {record.isPending && revision.has_content ? 'Recording and producing the PDF…' : 'Record approval'}
      </button>
      {record.error && <p role="alert" className="text-sm text-red-700">{apiError(record.error)}</p>}
    </div>
  );
}

function ReleaseForm({ document, revision }: { document: DocumentDetail; revision: Revision }) {
  const external = document.category === 'external';
  const temporary = document.category === 'temporary_instruction';
  const [effective, setEffective] = useState(today());
  const [validUntil, setValidUntil] = useState('');
  const [notify, setNotify] = useState(revision.change_type !== 'editorial');
  const release = useDocumentMutation(() => documentsApi.release(revision.id, {
    effective_date: effective, valid_until: temporary ? validUntil || null : null, notify,
  }));
  return (
    <div className="space-y-3 border-t border-divider pt-3">
      <p className="kicker">{external ? 'Record this edition' : 'Release'}</p>
      <div className="flex flex-wrap gap-3">
        <label><span className={label}>Effective from</span>
          <input className={input} type="date" value={effective} onChange={(e) => setEffective(e.target.value)} /></label>
        {temporary && (
          <label><span className={label}>Valid until</span>
            <input className={input} type="date" min={effective} value={validUntil} onChange={(e) => setValidUntil(e.target.value)} /></label>
        )}
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
        Notify {document.audience_all ? 'all staff' : document.audience.join(', ')} and record them as recipients
      </label>
      {!external && (
        <p className="text-xs text-neutral-600">
          Releasing records publication. It does not replace the approver’s authority for this document type.
          Until the effective date, staff keep seeing the current revision.
        </p>
      )}
      <button type="button" className={primary} disabled={release.isPending || !effective} onClick={() => release.mutate(undefined)}>
        {external ? 'Record edition' : `Release, effective ${formatDate(effective)}`}
      </button>
      {release.error && <p role="alert" className="text-sm text-red-700">{apiError(release.error)}</p>}
    </div>
  );
}

export function ApprovalSummary({ revision, controller }: { revision: Revision; controller: boolean }) {
  if (!revision.approver_name) return null;
  async function evidence() {
    const blob = await documentsApi.file(revision.id, 'evidence');
    openBlob(blob, revision.approval_evidence_name || 'approval-evidence', true);
  }
  return (
    <div className="space-y-0.5 text-sm">
      {revision.technical_reviewer_name && (
        <p>Reviewer: {revision.technical_reviewer_name}{revision.technical_reviewer_role && `, ${revision.technical_reviewer_role}`} · {formatDate(revision.technical_reviewed_on)}</p>
      )}
      {revision.ohs_reviewer && <p>OHS review: {revision.ohs_reviewer.full_name} · {formatDate(revision.ohs_reviewed_on)}</p>}
      <p>Approver: {revision.approver_name}, {revision.approver_role} · {formatDate(revision.approved_on)}</p>
      {revision.delegation_reference && <p>Delegation: {revision.delegation_reference}</p>}
      {controller && revision.approval_evidence_name && (
        <p>Evidence: <button type="button" className="link" onClick={() => void evidence()}>{revision.approval_evidence_name}</button></p>
      )}
    </div>
  );
}

/** The revision being prepared, approved or scheduled, and the actions open to the viewer. */
export default function RevisionWorkflow({ document, revision }: { document: DocumentDetail; revision: Revision | null }) {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const controller = can.maintainDocuments(user);
  const external = document.category === 'external';
  const [summary, setSummary] = useState('');
  const [kind, setKind] = useState<'substantive' | 'editorial'>('substantive');
  const start = useDocumentMutation(() => documentsApi.startRevision(document.id, { change_summary: summary, change_type: kind }));
  const cancel = useDocumentMutation((reason: string) => documentsApi.cancel(revision!.id, reason));
  const back = useDocumentMutation((reason: string) => documentsApi.returnToDraft(revision!.id, reason));

  if (document.is_withdrawn) return null;
  if (!revision) {
    if (!controller) return null;
    return (
      <section className="card p-4 sm:p-5 space-y-3">
        <p className="kicker">{external ? 'New edition' : 'Next revision'}</p>
        {!external && (
          <select className={input} value={kind} onChange={(e) => setKind(e.target.value as 'substantive' | 'editorial')} aria-label="Kind of change">
            <option value="substantive">Change</option>
            <option value="editorial">Editorial correction</option>
          </select>
        )}
        <textarea className={cn(input, 'min-h-[64px]')} placeholder={external ? 'What changed in the new edition?' : 'Changed sections and reason (can be completed later)'}
                  value={summary} onChange={(e) => setSummary(e.target.value)} />
        <button type="button" className={primary} disabled={start.isPending} onClick={() => start.mutate(undefined)}>
          {external ? 'Start recording a new edition' : 'Start draft'}
        </button>
        {start.error && <p role="alert" className="text-sm text-red-700">{apiError(start.error)}</p>}
      </section>
    );
  }

  const label_ = revisionLabel(revision, document.category);
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-heading text-lg text-ink">{label_} · {revision.state_display}</p>
        {revision.change_request_reference && <span className="text-xs text-neutral-600">from {revision.change_request_reference}</span>}
      </div>
      {!external && <Steps revision={revision} />}
      {revision.state === 'scheduled' && (
        <p className="text-sm text-neutral-700">
          Takes effect {formatDate(revision.effective_date)}. Staff keep seeing the current revision until then.
        </p>
      )}

      {revision.state === 'draft' && controller && <DraftDetails key={revision.id} document={document} revision={revision} />}
      {revision.state === 'draft' && revision.has_file && <PdfPreview revisionId={revision.id} filename={`${document.doc_number} ${label_} (draft).pdf`} height={420} />}
      {revision.state === 'draft' && <p className="text-xs text-neutral-600">A draft has no authority for operational use.</p>}

      {revision.state !== 'draft' && <ApprovalSummary revision={revision} controller={controller} />}
      {revision.state === 'approved' && revision.has_file && (
        <PdfPreview revisionId={revision.id} filename={`${document.doc_number} ${label_}.pdf`} height={420} />
      )}

      {manager && revision.state === 'draft' && !external && <ApprovalForm document={document} revision={revision} />}
      {manager && ((revision.state === 'draft' && external) || revision.state === 'approved') && (
        <ReleaseForm document={document} revision={revision} />
      )}

      <div className="flex flex-wrap gap-2 border-t border-divider pt-3">
        {manager && revision.state === 'approved' && (
          <Reason title="Why return it to draft? The recorded approval is voided." action="Return to draft"
                  pending={back.isPending} onSubmit={(r) => back.mutate(r)} />
        )}
        {((revision.state === 'draft' && controller) || (manager && ['approved', 'scheduled'].includes(revision.state))) && (
          <Reason title={revision.state === 'scheduled' ? 'Why call back this release?' : 'Why cancel this revision?'}
                  action={revision.state === 'scheduled' ? 'Cancel release' : 'Cancel revision'} danger
                  pending={cancel.isPending} onSubmit={(r) => cancel.mutate(r)} />
        )}
      </div>
      {(cancel.error || back.error) && <p role="alert" className="text-sm text-red-700">{apiError(cancel.error ?? back.error)}</p>}
    </section>
  );
}

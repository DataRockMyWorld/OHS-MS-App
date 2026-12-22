import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { RegisterTabs } from '@/features/context/components/RegisterPage';
import ChangeRequestForm from '../components/ChangeRequestForm';
import ContentEditor from '../components/ContentEditor';
import ControlPanel from '../components/ControlPanel';
import PdfPreview from '../components/PdfPreview';
import RevisionWorkflow, { ApprovalSummary } from '../components/RevisionWorkflow';
import StateTag from '../components/StateTag';
import { revisionLabel, secondary } from '../format';
import { useDocument } from '../hooks/useDocuments';
import { CATEGORY_LABELS, type DocumentDetail, type Revision } from '../types';

function revisionNote(document: DocumentDetail, r: Revision): string {
  switch (r.state) {
    case 'current':
      return [
        r.effective_date && `effective ${formatDate(r.effective_date)}`,
        r.valid_until ? `valid until ${formatDate(r.valid_until)}` : r.review_due && `review due ${formatDate(r.review_due)}`,
        document.category !== 'external' && 'released file can’t be changed',
      ].filter(Boolean).join(', ');
    case 'scheduled':
      return `takes effect ${formatDate(r.effective_date)}; staff keep seeing the current revision until then`;
    case 'superseded':
      return `archived ${formatDate(r.superseded_on)}, restricted access`;
    case 'expired':
      return `validity ended ${formatDate(r.valid_until)}; incorporate it into a document or withdraw it`;
    case 'withdrawn':
      return `withdrawn ${formatDate(document.withdrawn_at)}`;
    case 'cancelled':
      return r.cancel_reason ? `cancelled: ${r.cancel_reason}` : 'cancelled';
    default:
      return r.change_summary ? r.change_summary.slice(0, 120) : 'new draft';
  }
}

/** One identity, many revisions (prototype 1j). */
export default function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const { data: document, isLoading, error } = useDocument(id!);
  const [requesting, setRequesting] = useState(false);
  const [sent, setSent] = useState(false);
  const [params, setParams] = useSearchParams();

  if (isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (error || !document) {
    return (
      <div className="px-4 py-8 lg:px-8">
        <p className="text-sm text-neutral-700">This document isn’t available. It may not be in effect yet, or it was withdrawn.</p>
        <Link to="/documents" className="link text-sm">Back to documents</Link>
      </div>
    );
  }

  const controller = can.maintainDocuments(user);
  const external = document.category === 'external';
  const current = document.revisions.find((r) => r.state === 'current' || r.state === 'expired' || r.state === 'withdrawn');
  const pending = document.revisions.find((r) => ['draft', 'approved', 'scheduled'].includes(r.state)) ?? null;
  // The text tab shows the revision being prepared, or else the latest written in the app.
  const textRevision = (pending && (pending.has_content || pending.state === 'draft') ? pending : null)
    ?? document.revisions.find((r) => r.has_content && r.state !== 'cancelled') ?? null;
  const showText = controller && !external && Boolean(textRevision);
  const tab = showText && params.get('tab') === 'text' ? 'text' : 'overview';
  const setTab = (key: string) => {
    const next = new URLSearchParams(params);
    if (key === 'text') next.set('tab', 'text'); else next.delete('tab');
    setParams(next, { replace: true });
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to={can.viewDocumentRegister(user) ? '/documents/register' : '/documents'} className="link text-sm">
        ← {can.viewDocumentRegister(user) ? 'Register' : 'Documents'}
      </Link>

      <header className="mt-4 space-y-2 rounded border border-divider bg-paper px-5 py-5 lg:px-7">
        <p className="font-mono text-[12px] font-semibold text-neutral-600">
          {document.doc_number}{document.legacy_id && <span className="font-normal"> · formerly {document.legacy_id}</span>}
        </p>
        <h1 className="font-heading text-[26px] font-medium leading-tight text-ink">{document.title}</h1>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-sm border border-neutral-400 px-2 py-0.5 text-neutral-700">{CATEGORY_LABELS[document.category]}</span>
          <span className="text-neutral-700">Audience: {document.audience_all ? 'all staff' : document.audience.join(', ')}</span>
          <span className="text-neutral-700">· {external ? 'Process owner' : 'Owner'}: {document.owner?.full_name ?? document.owner_role}</span>
          {!external && document.approval_authority && <span className="text-neutral-700">· Approval: {document.approval_authority}</span>}
          {external && <span className="text-neutral-700">· Issued by {document.issuer}</span>}
          {document.site_name && <span className="text-neutral-700">· {document.site_name}{document.customer_project && `, ${document.customer_project}`}</span>}
          {document.is_withdrawn && <StateTag state="withdrawn" />}
        </div>
        {document.parent && (
          <p className="text-sm">Form for <Link className="link" to={`/documents/${document.parent.id}`}>{document.parent.doc_number} {document.parent.title}</Link></p>
        )}
        {document.is_withdrawn && (
          <p className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">
            Withdrawn {formatDate(document.withdrawn_at)}{document.withdrawn_by && ` by ${document.withdrawn_by.full_name}`}: {document.withdrawal_reason}
          </p>
        )}
      </header>

      {showText && (
        <div className="mt-5">
          <RegisterTabs name="Document views" tab={tab} onTab={setTab} tabs={[
            { key: 'overview', label: 'Overview' },
            { key: 'text', label: textRevision!.state === 'draft' ? `Text · Rev ${textRevision!.revision_number} draft` : 'Text' },
          ]} />
        </div>
      )}

      {tab === 'text' && textRevision ? (
        <div className="mt-5"><ContentEditor key={textRevision.id} document={document} revision={textRevision} /></div>
      ) : (
      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-5">
          <section className="card p-4 sm:p-5 space-y-3">
            <p className="kicker">{external ? 'Editions' : 'Revisions'}</p>
            <ul className="space-y-2.5">
              {document.revisions.map((r) => (
                <li key={r.id} className={cn('text-sm', r.state === 'cancelled' && 'text-neutral-500')}>
                  <span className="flex flex-wrap items-baseline gap-2">
                    <b className="text-ink">{revisionLabel(r, document.category)}</b>
                    <StateTag state={r.state} />
                    <span className="text-neutral-700">{revisionNote(document, r)}</span>
                  </span>
                  {r.change_summary && r.state !== 'draft' && (
                    <span className="mt-0.5 block text-xs text-neutral-600">{r.change_type_display}: {r.change_summary}</span>
                  )}
                </li>
              ))}
              {document.revisions.length === 0 && <li className="text-sm text-neutral-600">Nothing issued yet.</li>}
            </ul>
          </section>

          {current?.has_file && current.state === 'current' && (
            <section className="card p-4 sm:p-5 space-y-3">
              <p className="kicker">{revisionLabel(current, document.category)} · current</p>
              <PdfPreview revisionId={current.id} filename={`${document.doc_number} ${revisionLabel(current, document.category)}.pdf`} />
            </section>
          )}
          {external && document.external_url && (
            <p className="text-sm">Current edition kept at <a className="link break-all" href={document.external_url} target="_blank" rel="noreferrer">{document.external_url}</a></p>
          )}
          {document.children.length > 0 && (
            <section className="card p-4 sm:p-5 space-y-2">
              <p className="kicker">Forms</p>
              {document.children.map((c) => (
                <p key={c.id} className="text-sm"><Link className="link" to={`/documents/${c.id}`}>{c.doc_number}</Link> {c.title}</p>
              ))}
            </section>
          )}
        </div>

        <aside className="space-y-5">
          {controller && <RevisionWorkflow document={document} revision={pending} />}
          {current && current.state === 'current' && (
            <section className="card p-4 sm:p-5 space-y-2">
              <p className="kicker">{external ? 'Edition check' : 'Approval'} · {revisionLabel(current, document.category)}</p>
              {external ? (
                <p className="text-sm">Checked by {current.technical_reviewer_name} · {formatDate(current.technical_reviewed_on)}</p>
              ) : <ApprovalSummary revision={current} controller={controller} />}
              {current.released_by && <p className="text-xs text-neutral-600">Released by {current.released_by.full_name}</p>}
            </section>
          )}
          {!document.is_withdrawn && (
            <section className="card p-4 sm:p-5 space-y-3">
              {sent ? (
                <p className="text-sm">Request sent to HSE. You’ll be notified of the decision.{' '}
                  <Link className="link" to="/documents/change-requests">My requests</Link></p>
              ) : requesting ? (
                <ChangeRequestForm document={document} onDone={() => { setRequesting(false); setSent(true); }}
                                   onCancel={() => setRequesting(false)} />
              ) : (
                <>
                  <p className="text-sm text-neutral-700">Is this document wrong, unclear or out of date? Tell HSE; don’t mark up copies by hand.</p>
                  <button type="button" className={secondary} onClick={() => setRequesting(true)}>Request a change</button>
                </>
              )}
            </section>
          )}
          {controller && <ControlPanel document={document} />}
        </aside>
      </div>
      )}
    </div>
  );
}

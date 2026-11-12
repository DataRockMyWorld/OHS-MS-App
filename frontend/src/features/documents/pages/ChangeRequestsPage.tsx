import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { can, hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import ChangeRequestForm from '../components/ChangeRequestForm';
import DocumentTabs from '../components/DocumentTabs';
import { apiError, ghost, input, primary, secondary } from '../format';
import { useChangeRequests, useDocumentMutation } from '../hooks/useDocuments';
import type { ChangeRequest } from '../types';

function Decision({ request }: { request: ChangeRequest }) {
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState('');
  const accept = useDocumentMutation(() => documentsApi.acceptChangeRequest(request.id));
  const decline = useDocumentMutation(() => documentsApi.declineChangeRequest(request.id, reason));
  const newDocument = `/documents/new?${new URLSearchParams({
    change_request: request.id, title: request.proposed_title,
    ...(request.proposed_category ? { category: request.proposed_category } : {}),
  })}`;
  return (
    <div className="space-y-2">
      {declining ? (
        <div className="flex flex-wrap gap-2">
          <input className={cn(input, 'w-auto flex-1')} autoFocus placeholder="Reason (shown to the requester)" value={reason}
                 onChange={(e) => setReason(e.target.value)} aria-label="Reason for declining" />
          <button type="button" className={primary} disabled={!reason.trim() || decline.isPending} onClick={() => decline.mutate(undefined)}>Decline</button>
          <button type="button" className={ghost} onClick={() => setDeclining(false)}>Back</button>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {request.document ? (
            <button type="button" className={primary} disabled={accept.isPending} onClick={() => accept.mutate(undefined)}>
              Accept · start draft
            </button>
          ) : (
            <Link to={newDocument} className={primary}>Register the new document</Link>
          )}
          <button type="button" className={secondary} onClick={() => setDeclining(true)}>Decline…</button>
        </div>
      )}
      {(accept.error || decline.error) && <p role="alert" className="text-sm text-red-700">{apiError(accept.error ?? decline.error)}</p>}
    </div>
  );
}

/** Document change requests (GPS-HSF-750-01). Members see their own; HSE sees and decides all. */
export default function ChangeRequestsPage() {
  const { user } = useAuth();
  const controller = can.maintainDocuments(user);
  const manager = hasCapability(user, 'ohs.manage');
  const [params, setParams] = useSearchParams();
  const [filter, setFilter] = useState<'submitted' | ''>(controller ? 'submitted' : '');
  const { data, isLoading } = useChangeRequests({ status: filter || undefined });
  const rows = data?.results ?? [];
  const creating = params.get('new') === '1';
  const [sent, setSent] = useState(false);

  function close(done: boolean) {
    setSent(done);
    const next = new URLSearchParams(params);
    next.delete('new');
    setParams(next, { replace: true });
  }

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Document change requests</h1>
          <p className="text-sm text-neutral-600">
            Anyone can ask for a new document or a change. The HSE Manager checks for an existing document, assigns an
            owner and ID, and starts the draft.
          </p>
        </div>
        {!creating && (
          <button type="button" className={primary} onClick={() => { setSent(false); setParams({ new: '1' }); }}>New request</button>
        )}
      </div>
      <DocumentTabs />

      {creating && (
        <section className="card p-4 sm:p-5">
          <p className="kicker mb-3">Request a new document</p>
          <p className="mb-3 text-xs text-neutral-600">To change an existing document, open it and choose “Request a change”.</p>
          <ChangeRequestForm onDone={() => close(true)} onCancel={() => close(false)} />
        </section>
      )}
      {sent && <p className="rounded border border-divider bg-paper px-3 py-2 text-sm">Request sent to HSE. You’ll be notified of the decision.</p>}

      {controller && (
        <div className="flex gap-1.5">
          {([['submitted', 'To decide'], ['', 'All']] as const).map(([value, text]) => (
            <button key={text} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}
                    className={cn('rounded-sm px-2.5 py-1 text-xs',
                      filter === value ? 'bg-accent-100 text-accent-800' : 'border border-divider text-neutral-700')}>
              {text}
            </button>
          ))}
        </div>
      )}

      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : rows.length === 0 ? (
        <p className="text-sm text-neutral-600">{controller && filter ? 'No requests waiting for a decision.' : 'No requests yet.'}</p>
      ) : (
        <ul className="space-y-3">
          {rows.map((r) => (
            <li key={r.id} className="card p-4 sm:p-5 space-y-2">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="font-mono text-[11px] font-semibold text-neutral-600">{r.reference_number}</span>
                <span className="min-w-0 flex-1 text-ink">
                  {r.document
                    ? <>Change to <Link className="link" to={`/documents/${r.document.id}`}>{r.document.doc_number}</Link> {r.document.title}</>
                    : <>New: {r.proposed_title}{r.proposed_category_display && ` (${r.proposed_category_display})`}</>}
                </span>
                <span className="rounded-sm border border-neutral-400 px-2 py-0.5 text-xs text-neutral-700">{r.status_display}</span>
              </div>
              <p className="whitespace-pre-wrap text-sm text-ink">{r.description}</p>
              <p className="text-xs text-neutral-600">
                {r.requested_by.full_name} · {formatDate(r.created_at)}
                {r.decided_by && ` · ${r.status === 'declined' ? 'declined' : 'decided'} by ${r.decided_by.full_name} ${formatDate(r.decided_at)}`}
                {r.decision_note && ` — ${r.decision_note}`}
              </p>
              {manager && r.status === 'submitted' && <Decision request={r} />}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

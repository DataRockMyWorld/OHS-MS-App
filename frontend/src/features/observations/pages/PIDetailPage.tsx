import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDateTime } from '@/lib/utils';
import { observationsApi } from '../api/observationsApi';
import PIStatusTag from '../components/PIStatusTag';
import { creditLabel } from '../format';
import { usePI, usePIDecision, usePossibleDuplicates } from '../hooks/useObservations';
import { IMPACT_LABELS, PI_STATUS_LABELS, type PotentialIncident } from '../types';

function apiError(error: unknown): string | null {
  if (!error) return null;
  const data = (error as { response?: { data?: Record<string, unknown> } }).response?.data;
  const text = data ? Object.values(data).flat().filter((v) => typeof v === 'string').join(' ') : '';
  return text || 'Something went wrong. Please try again.';
}

const btn = 'inline-flex h-9 items-center rounded-md border px-4 text-sm disabled:opacity-50';
const primary = `${btn} border-accent text-accent hover:bg-accent/[0.12]`;
const secondary = `${btn} border-divider bg-paper text-ink hover:bg-ink/[0.07]`;
const ghost = `${btn} border-transparent text-accent hover:bg-accent/10`;
const input = 'w-full rounded-md border border-divider bg-paper px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none';

function ReviewBar({ pi }: { pi: PotentialIncident }) {
  const pending = pi.status === 'submitted';
  const duplicates = usePossibleDuplicates(pi.id, pending);
  const accept = usePIDecision(pi.id, observationsApi.accept);
  const reject = usePIDecision(pi.id, observationsApi.reject);
  const requestInfo = usePIDecision(pi.id, observationsApi.requestInfo);
  const reopen = usePIDecision(pi.id, observationsApi.reopenReview);
  const [open, setOpen] = useState<'reject' | 'info' | 'reopen' | null>(null);
  const [text, setText] = useState('');
  const busy = accept.isPending || reject.isPending || requestInfo.isPending || reopen.isPending;
  const error = apiError(accept.error ?? reject.error ?? requestInfo.error ?? reopen.error);

  function submitText() {
    const call = open === 'reject' ? reject : open === 'info' ? requestInfo : reopen;
    call.mutate(text, { onSuccess: () => { setOpen(null); setText(''); } });
  }

  return (
    <div className="space-y-3 border-t border-divider pt-4">
      {pending && (duplicates.data ?? []).map((issue) => (
        <div key={issue.id} className="flex flex-wrap items-center gap-3 rounded border border-accent-400 bg-accent-100 px-3.5 py-3 text-sm">
          <span className="min-w-0 flex-1"><b>Possible duplicate:</b> {issue.reference_number} “{issue.title}”</span>
          <button type="button" className={primary} disabled={busy} onClick={() => accept.mutate({ issue: issue.id })}>
            Link to issue
          </button>
        </div>
      ))}
      {pending && (duplicates.data?.length ?? 0) > 0 && (
        <p className="text-xs text-neutral-600">Linking a duplicate still credits the reporter; the issue and its actions are shared.</p>
      )}

      {open && (
        <label className="block">
          <span className="mb-1 block text-sm text-neutral-700">
            {open === 'reject' ? 'Reason for rejection (shown to reporter)'
              : open === 'info' ? 'What do you need to know? (shown to reporter)' : 'Why reopen the review?'}
          </span>
          <input className={input} value={text} autoFocus onChange={(e) => setText(e.target.value)}
                 placeholder={open === 'reject' ? 'e.g. Not an OHS observation. Logged as a maintenance request.' : ''} />
        </label>
      )}

      <div className="flex flex-wrap items-center gap-2.5">
        {open ? (
          <>
            <button type="button" className={primary} disabled={busy || !text.trim()} onClick={submitText}>
              {open === 'reject' ? 'Reject' : open === 'info' ? 'Send request' : 'Reopen review'}
            </button>
            <button type="button" className={ghost} onClick={() => { setOpen(null); setText(''); }}>Cancel</button>
          </>
        ) : pending ? (
          <>
            <button type="button" className={primary} disabled={busy} onClick={() => accept.mutate({})}>
              Accept · credit {creditLabel(pi.credit_month)}
            </button>
            <button type="button" className={secondary} disabled={busy} onClick={() => setOpen('info')}>Request info</button>
            <button type="button" className={ghost} disabled={busy} onClick={() => setOpen('reject')}>Reject…</button>
          </>
        ) : pi.status === 'info_requested' ? (
          <>
            <span className="text-sm text-neutral-600">Waiting for the reporter.</span>
            <button type="button" className={ghost} onClick={() => setOpen('reject')}>Reject…</button>
          </>
        ) : (
          <button type="button" className={secondary} onClick={() => setOpen('reopen')}>Reopen review</button>
        )}
      </div>
      {pending && <p className="text-xs text-neutral-600">Accepting without linking creates a new issue from this report.</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  );
}

function InfoResponse({ pi }: { pi: PotentialIncident }) {
  const respond = usePIDecision(pi.id, observationsApi.respond);
  const [answer, setAnswer] = useState('');
  const [location, setLocation] = useState(pi.location_detail);
  return (
    <div className="space-y-3 rounded border border-accent-400 bg-accent-100 p-4 text-sm">
      <p><b>HSE asked:</b> {pi.review_note}</p>
      <label className="block">
        <span className="mb-1 block text-neutral-700">Your answer</span>
        <textarea className={`${input} min-h-[80px]`} value={answer} onChange={(e) => setAnswer(e.target.value)} />
      </label>
      <label className="block">
        <span className="mb-1 block text-neutral-700">Location (correct it if needed)</span>
        <input className={input} value={location} onChange={(e) => setLocation(e.target.value)} />
      </label>
      <button type="button" className={primary} disabled={!answer.trim() || respond.isPending}
              onClick={() => respond.mutate({ response: answer, location_detail: location })}>
        Send answer
      </button>
      {respond.error && <p className="text-red-700">{apiError(respond.error)}</p>}
    </div>
  );
}

export default function PIDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const { data: pi, isLoading, error } = usePI(id!);

  if (isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (error || !pi) {
    return (
      <div className="px-4 py-8 lg:px-8">
        <p className="text-sm text-neutral-700">This report was not found or you don't have access to it.</p>
        <Link to="/potential-incidents" className="link text-sm">Back to potential incidents</Link>
      </div>
    );
  }

  const isReporter = pi.reported_by.id === user?.id;
  const isHSE = hasCapability(user, 'ohs.manage');

  return (
    <div className="mx-auto max-w-4xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/potential-incidents" className="link text-sm">← Potential incidents</Link>
      <div className="mt-4 space-y-4 rounded border border-divider bg-paper px-5 py-5 lg:px-7 lg:py-6">
        <div className="flex flex-wrap items-baseline gap-2.5">
          <span className="font-mono text-[11px] font-semibold text-neutral-600">{pi.reference_number}</span>
          <h1 className="min-w-0 flex-1 font-heading text-[26px] font-medium leading-tight text-ink">{pi.title}</h1>
          <span className="rounded-sm border border-neutral-400 px-2 py-0.5 text-xs text-neutral-700">{pi.observation_type_display}</span>
          {pi.impacts.map((i) => (
            <span key={i} className="rounded-sm bg-neutral-200 px-2 py-0.5 text-xs text-neutral-800">{IMPACT_LABELS[i]}</span>
          ))}
        </div>
        <p className="text-sm text-neutral-700">
          Occurred {formatDateTime(pi.occurred_at)} · Submitted {formatDateTime(pi.submitted_at)} · {pi.reported_by.full_name}
          {(pi.site_name || pi.location_detail) && ` · ${[pi.site_name, pi.location_detail].filter(Boolean).join(', ')}`}
        </p>
        <PIStatusTag pi={pi} />

        {pi.photos.length > 0 && (
          <div className="flex flex-wrap gap-3">
            {pi.photos.map((p) => (
              <a key={p.id} href={p.url} target="_blank" rel="noreferrer"
                 className="block h-[104px] w-[150px] overflow-hidden rounded border border-divider bg-neutral-200">
                <img src={p.url} alt="Report photo" className="h-full w-full object-cover" loading="lazy" />
              </a>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 gap-5 text-sm leading-relaxed sm:grid-cols-2">
          <div><p className="kicker mb-1">Description</p><p className="whitespace-pre-wrap text-ink">{pi.description}</p></div>
          <div><p className="kicker mb-1">Immediate action</p><p className="whitespace-pre-wrap text-ink">{pi.immediate_action || '—'}</p></div>
        </div>

        {pi.issue && (
          <p className="rounded border border-divider px-3.5 py-3 text-sm">
            {pi.is_duplicate ? 'Linked to existing issue ' : 'Issue '}
            {hasCapability(user, 'records.view_all')
              ? <Link className="link" to={`/issues/${pi.issue.id}`}>{pi.issue.reference_number}</Link>
              : <b>{pi.issue.reference_number}</b>}
            {pi.is_duplicate && '. Both reporters earn credit; the issue and its actions are shared.'}
          </p>
        )}
        {pi.status === 'rejected' && pi.review_note && (
          <p className="rounded border border-divider px-3.5 py-3 text-sm"><b>Reason:</b> {pi.review_note}</p>
        )}
        {pi.status === 'info_requested' && isReporter && <InfoResponse pi={pi} />}
        {pi.status === 'info_requested' && !isReporter && (
          <p className="rounded border border-divider px-3.5 py-3 text-sm"><b>Info requested:</b> {pi.review_note}</p>
        )}

        {isHSE && <ReviewBar pi={pi} />}

        <details className="border-t border-divider pt-3 text-sm">
          <summary className="cursor-pointer text-accent-700">History ({pi.status_history.length})</summary>
          <ol className="mt-2 space-y-2">
            {pi.status_history.map((h) => (
              <li key={h.id} className="text-xs text-neutral-700">
                <b className="font-semibold text-ink">{PI_STATUS_LABELS[h.to_status] ?? h.to_status}</b> · {h.changed_by.full_name} ·{' '}
                {formatDateTime(h.created_at)}{h.comment && ` — ${h.comment}`}
              </li>
            ))}
          </ol>
        </details>
      </div>
    </div>
  );
}

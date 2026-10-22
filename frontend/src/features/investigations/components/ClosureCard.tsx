import { useState } from 'react';
import { Link } from 'react-router-dom';
import Button from '@/components/ui/Button';
import { Card, CardTitle } from '@/components/ui/Card';
import Textarea from '@/components/ui/Textarea';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDateTime } from '@/lib/utils';
import { useUpdateInvestigation, useTransitionInvestigation } from '../hooks/useInvestigationMutations';
import { useInvestigationCAs } from '../hooks/useInvestigationReport';
import type { Investigation } from '../types/investigation.types';

function errorText(error: unknown): string | null {
  if (!error) return null;
  const data = (error as { response?: { data?: Record<string, unknown> } }).response?.data;
  const values = data ? Object.values(data).flat().filter((v): v is string => typeof v === 'string') : [];
  return values.length ? values.join(' ') : 'Something went wrong. Please try again.';
}

/**
 * Closure: HSE records whether the actions addressed the causes, then closes.
 * Closing the last action never closes the investigation by itself.
 */
export default function ClosureCard({ investigation }: { investigation: Investigation }) {
  const { user } = useAuth();
  const isHSE = hasCapability(user, 'ohs.manage');
  const update = useUpdateInvestigation(investigation.id);
  const transition = useTransitionInvestigation(investigation.id);
  const { data: actions = [] } = useInvestigationCAs(investigation.id);
  const [review, setReview] = useState(investigation.closure_review);

  const openActions = actions.filter((a) => a.status !== 'closed');
  const closed = investigation.status === 'closed';
  const canClose = investigation.allowed_transitions.includes('closed');
  const canReopen = investigation.allowed_transitions.includes('initiated');

  if (closed) {
    return (
      <Card>
        <CardTitle className="mb-3">Closure</CardTitle>
        <p className="text-xs text-neutral-600">
          Closed by {investigation.closed_by?.full_name ?? '—'} · {formatDateTime(investigation.closed_at)}
        </p>
        {investigation.closure_review && (
          <p className="mt-2 whitespace-pre-wrap text-sm text-ink">{investigation.closure_review}</p>
        )}
        {canReopen && (
          <Button
            className="mt-4"
            size="sm"
            variant="secondary"
            loading={transition.isPending}
            onClick={() => transition.mutate({ new_status: 'initiated', comment: 'Reopened' })}
          >
            Reopen
          </Button>
        )}
      </Card>
    );
  }

  if (!isHSE && !investigation.closure_review) return null;

  return (
    <Card>
      <CardTitle className="mb-3">Closure review</CardTitle>
      <p className="mb-3 text-xs text-neutral-600">
        {actions.length === 0
          ? 'No actions are linked.'
          : openActions.length > 0
            ? `${openActions.length} linked action${openActions.length !== 1 ? 's are' : ' is'} still open.`
            : 'All linked actions are closed.'}{' '}
        The investigation closes only after this review is recorded.
      </p>
      {openActions.length > 0 && (
        <ul className="mb-3 space-y-1 text-xs">
          {openActions.slice(0, 5).map((a) => (
            <li key={a.id}>
              <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number}</Link>{' '}
              <span className="text-neutral-600">{a.status_display}</span>
            </li>
          ))}
        </ul>
      )}
      {isHSE ? (
        <>
          <Textarea
            id="closure-review"
            label="Were the causes addressed?"
            rows={4}
            value={review}
            onChange={(e) => setReview(e.target.value)}
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="secondary"
              loading={update.isPending}
              disabled={review === investigation.closure_review}
              onClick={() => update.mutate({ closure_review: review })}
            >
              Save review
            </Button>
            <Button
              size="sm"
              loading={transition.isPending}
              disabled={!canClose || !investigation.closure_review.trim() || review !== investigation.closure_review || openActions.length > 0}
              onClick={() => transition.mutate({ new_status: 'closed', comment: 'Closure review recorded.' })}
            >
              Close investigation
            </Button>
          </div>
          {!canClose && (
            <p className="mt-2 text-xs text-neutral-600">Closing is possible once recommendations are issued.</p>
          )}
        </>
      ) : (
        <p className="whitespace-pre-wrap text-sm text-ink">{investigation.closure_review}</p>
      )}
      {(update.error || transition.error) && (
        <p className="mt-2 text-sm text-red-700">{errorText(update.error ?? transition.error)}</p>
      )}
    </Card>
  );
}

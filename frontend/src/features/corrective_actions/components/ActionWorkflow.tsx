import { useState } from 'react';
import { CheckCircleIcon } from '@heroicons/react/24/outline';
import Button from '@/components/ui/Button';
import { Card, CardTitle } from '@/components/ui/Card';
import Modal from '@/components/ui/Modal';
import Textarea from '@/components/ui/Textarea';
import Input from '@/components/ui/Input';
import Select from '@/components/ui/Select';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import {
  useAddExternalNotification,
  useAddSiteVerification,
  useTransitionCA,
} from '../hooks/useCorrectiveActionMutations';
import {
  NOTIFICATION_METHOD_LABELS,
  SITE_VERIFICATION_OUTCOME_LABELS,
  type CAStatus,
  type CorrectiveAction,
  type NotificationMethod,
  type SiteVerificationOutcome,
} from '../types/ca.types';

const today = () => new Date().toISOString().split('T')[0];

function apiErrorMessage(error: unknown): string | null {
  if (!error) return null;
  const data = (error as { response?: { data?: Record<string, unknown> } }).response?.data;
  if (data && typeof data === 'object') {
    const values = Object.values(data).flat().filter((v): v is string => typeof v === 'string');
    if (values.length) return values.join(' ');
  }
  return 'Something went wrong. Please try again.';
}

// ─── Lifecycle steps ──────────────────────────────────────────────────────────

interface Step {
  label: string;
  done: boolean;
  detail?: string;
}

function lifecycleSteps(ca: CorrectiveAction): Step[] {
  const reached = (statuses: CAStatus[]) => statuses.includes(ca.status);
  const latestReview = ca.effectiveness_reviews[0];
  const effectivenessNA = ca.effectiveness_requirement === 'not_applicable';
  return [
    { label: 'Raised', done: true, detail: `${ca.created_by.full_name} · ${formatDate(ca.created_at)}` },
    {
      label: ca.responsibility === 'external' ? 'Correction confirmed on site' : 'Completed',
      done: Boolean(ca.completed_at) || reached(['closed']),
      detail: ca.completed_by ? `${ca.completed_by.full_name} · ${formatDateTime(ca.completed_at)}` : undefined,
    },
    {
      label: 'Verified by HSE',
      done: Boolean(ca.verified_at) || reached(['closed']),
      detail: ca.verified_by ? `${ca.verified_by.full_name} · ${formatDateTime(ca.verified_at)}` : undefined,
    },
    {
      label: effectivenessNA ? 'Effectiveness review not applicable' : 'Effectiveness reviewed',
      done: effectivenessNA || (reached(['verified', 'closed']) && latestReview?.rating === 'fully_effective'),
      detail: effectivenessNA
        ? ca.effectiveness_na_reason
        : latestReview && `${latestReview.rating_display} · ${formatDate(latestReview.review_date)}`,
    },
    {
      label: 'Closed',
      done: ca.status === 'closed',
      detail: ca.closed_by ? `${ca.closed_by.full_name} · ${formatDateTime(ca.closed_at)}` : undefined,
    },
  ];
}

// ─── Transition buttons ───────────────────────────────────────────────────────

interface TransitionCopy {
  button: string;
  title: string;
  description: string;
  commentLabel: string;
  commentRequired?: boolean;
  variant?: 'primary' | 'secondary' | 'danger';
}

function transitionCopy(ca: CorrectiveAction, target: CAStatus): TransitionCopy {
  switch (target) {
    case 'in_progress':
      return ca.status === 'implemented' || ca.status === 'verified'
        ? {
            button: 'Send back', title: 'Send back for more work', variant: 'danger',
            description: 'Completion and verification will need to be recorded again.',
            commentLabel: 'What still needs doing', commentRequired: true,
          }
        : {
            button: 'Start work', title: 'Start work',
            description: 'Mark that work on this action has started.', commentLabel: 'Comment',
          };
    case 'implemented':
      return {
        button: 'Mark complete', title: 'Mark complete',
        description: 'Confirms the work is done. HSE verifies it next; this does not close the action.',
        commentLabel: 'Comment',
      };
    case 'verified':
      return {
        button: 'Verify (HSE)', title: 'HSE verification',
        description: ca.effectiveness_requirement === 'not_applicable'
          ? 'Confirm the work was done as required. The action can then be closed.'
          : 'Confirm the work was done as required. An effectiveness review follows before closure.',
        commentLabel: 'Verification notes', commentRequired: true,
      };
    case 'closed':
      return {
        button: 'Close action', title: 'Close action',
        description: 'Closing is final until the action is reopened.', commentLabel: 'Closing comment',
      };
    case 'reopened':
      return {
        button: 'Reopen', title: 'Reopen action', variant: 'secondary',
        description: 'Reopening clears completion, verification and closure.',
        commentLabel: 'Reason for reopening', commentRequired: true,
      };
    default:
      return { button: target, title: target, description: '', commentLabel: 'Comment' };
  }
}

function TransitionButtons({ ca }: { ca: CorrectiveAction }) {
  const transition = useTransitionCA(ca.id);
  const [target, setTarget] = useState<CAStatus | null>(null);
  const [comment, setComment] = useState('');
  const copy = target ? transitionCopy(ca, target) : null;

  function close() {
    setTarget(null);
    setComment('');
    transition.reset();
  }

  async function confirm() {
    if (!target) return;
    await transition.mutateAsync({ new_status: target, comment });
    close();
  }

  if (ca.allowed_transitions.length === 0) return null;

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {ca.allowed_transitions.map((t) => {
          const c = transitionCopy(ca, t);
          return (
            <Button key={t} size="sm" variant={c.variant ?? 'primary'} onClick={() => setTarget(t)}>
              {c.button}
            </Button>
          );
        })}
      </div>
      {copy && (
        <Modal
          isOpen
          onClose={close}
          title={copy.title}
          description={copy.description}
          footer={
            <>
              <Button variant="ghost" size="sm" onClick={close} disabled={transition.isPending}>Cancel</Button>
              <Button
                size="sm"
                loading={transition.isPending}
                disabled={copy.commentRequired && !comment.trim()}
                onClick={confirm}
              >
                {copy.button}
              </Button>
            </>
          }
        >
          <Textarea
            id="transition-comment"
            label={copy.commentLabel}
            required={copy.commentRequired}
            rows={3}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
          {transition.error && (
            <p className="mt-3 text-sm text-red-700">{apiErrorMessage(transition.error)}</p>
          )}
        </Modal>
      )}
    </>
  );
}

/** Lifecycle progress and the next steps this member may take. */
export function WorkflowCard({ ca }: { ca: CorrectiveAction }) {
  const steps = lifecycleSteps(ca);
  return (
    <Card>
      <CardTitle className="mb-4">Progress</CardTitle>
      <ol className="space-y-3">
        {steps.map((step) => (
          <li key={step.label} className="flex gap-2.5">
            <CheckCircleIcon
              className={cn('mt-0.5 h-4 w-4 shrink-0', step.done ? 'text-accent' : 'text-neutral-300')}
            />
            <div className="min-w-0">
              <p className={cn('text-sm', step.done ? 'text-ink' : 'text-neutral-600')}>{step.label}</p>
              {step.detail && <p className="text-xs text-neutral-600 break-words">{step.detail}</p>}
            </div>
          </li>
        ))}
      </ol>
      {ca.verification_notes && (
        <p className="mt-4 border-t border-divider pt-3 text-xs text-neutral-700">
          <span className="font-semibold">Verification notes:</span> {ca.verification_notes}
        </p>
      )}
      <div className="mt-4">
        <TransitionButtons ca={ca} />
      </div>
    </Card>
  );
}

// ─── External responsibility ──────────────────────────────────────────────────

function NotificationModal({ ca, onClose }: { ca: CorrectiveAction; onClose: () => void }) {
  const add = useAddExternalNotification(ca.id);
  const [party, setParty] = useState(ca.external_party);
  const [method, setMethod] = useState<NotificationMethod>('email');
  const [notifiedOn, setNotifiedOn] = useState(today());
  const [notes, setNotes] = useState('');

  async function save() {
    await add.mutateAsync({ notified_party: party, method, notified_on: notifiedOn, notes });
    onClose();
  }

  return (
    <Modal
      isOpen
      onClose={onClose}
      title="Record notification"
      description="Evidence that the responsible party was told. This does not complete or close the action."
      footer={
        <>
          <Button variant="ghost" size="sm" onClick={onClose}>Cancel</Button>
          <Button size="sm" loading={add.isPending} disabled={!party.trim() || !notifiedOn} onClick={save}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        <Input id="notified-party" label="Who was notified" required value={party} onChange={(e) => setParty(e.target.value)} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Select id="notify-method" label="How" value={method} onChange={(e) => setMethod(e.target.value as NotificationMethod)}>
            {Object.entries(NOTIFICATION_METHOD_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </Select>
          <Input id="notified-on" label="Date" type="date" required value={notifiedOn} onChange={(e) => setNotifiedOn(e.target.value)} />
        </div>
        <Textarea id="notify-notes" label="Notes" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        {add.error && <p className="text-sm text-red-700">{apiErrorMessage(add.error)}</p>}
      </div>
    </Modal>
  );
}

function SiteVisitModal({ ca, onClose }: { ca: CorrectiveAction; onClose: () => void }) {
  const add = useAddSiteVerification(ca.id);
  const [visitedOn, setVisitedOn] = useState(today());
  const [outcome, setOutcome] = useState<SiteVerificationOutcome | ''>('');
  const [notes, setNotes] = useState('');

  async function save() {
    if (!outcome) return;
    await add.mutateAsync({ visited_on: visitedOn, outcome, notes });
    onClose();
  }

  return (
    <Modal
      isOpen
      onClose={onClose}
      title="Record site verification"
      description="GPS site visit to check the correction. A confirmed correction completes the action; HSE then verifies and closes it."
      footer={
        <>
          <Button variant="ghost" size="sm" onClick={onClose}>Cancel</Button>
          <Button size="sm" loading={add.isPending} disabled={!outcome || !visitedOn} onClick={save}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        <Input id="visited-on" label="Visit date" type="date" required value={visitedOn} onChange={(e) => setVisitedOn(e.target.value)} />
        <Select
          id="visit-outcome"
          label="Outcome"
          required
          value={outcome}
          onChange={(e) => setOutcome(e.target.value as SiteVerificationOutcome)}
        >
          <option value="">Select…</option>
          {Object.entries(SITE_VERIFICATION_OUTCOME_LABELS).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </Select>
        <Textarea id="visit-notes" label="What was seen" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
        {add.error && <p className="text-sm text-red-700">{apiErrorMessage(add.error)}</p>}
      </div>
    </Modal>
  );
}

/** Notifications and GPS site verifications for actions owned by a client or site owner. */
export function ExternalPanel({ ca }: { ca: CorrectiveAction }) {
  const { user } = useAuth();
  const [modal, setModal] = useState<'notify' | 'visit' | null>(null);
  const isHSE = hasCapability(user, 'ohs.manage');
  const worksIt = [ca.assigned_to?.id, ca.created_by.id, ca.follow_up_owner?.id].includes(user?.id);
  const canNotify = ca.status !== 'closed' && (isHSE || worksIt);
  const canVisit = ['open', 'in_progress', 'reopened'].includes(ca.status)
    && (isHSE || ca.follow_up_owner?.id === user?.id);

  return (
    <div className="space-y-5 pt-5">
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <CardTitle>Responsible party</CardTitle>
        </div>
        <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-neutral-600">Client / site owner</dt>
            <dd className="text-ink">{ca.external_party || '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-neutral-600">GPS follow-up owner</dt>
            <dd className="text-ink">{ca.follow_up_owner?.full_name ?? '—'}</dd>
          </div>
        </dl>
        <p className="mt-3 text-xs text-neutral-600">
          Notifying the owner is recorded as evidence only. The action is completed by a GPS site
          verification that confirms the correction, then verified and closed by HSE.
        </p>
      </Card>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <CardTitle>Notifications</CardTitle>
          {canNotify && <Button size="xs" variant="secondary" onClick={() => setModal('notify')}>Record notification</Button>}
        </div>
        {ca.external_notifications.length === 0 ? (
          <p className="text-sm text-neutral-600">No notifications recorded.</p>
        ) : (
          <ul className="divide-y divide-divider">
            {ca.external_notifications.map((n) => (
              <li key={n.id} className="py-2.5 text-sm">
                <p className="text-ink">{n.notified_party} · {n.method_display} · {formatDate(n.notified_on)}</p>
                <p className="text-xs text-neutral-600">Recorded by {n.recorded_by.full_name}{n.notes && ` — ${n.notes}`}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <CardTitle>Site verifications</CardTitle>
          {canVisit && <Button size="xs" onClick={() => setModal('visit')}>Record site visit</Button>}
        </div>
        {ca.site_verifications.length === 0 ? (
          <p className="text-sm text-neutral-600">No site visits recorded.</p>
        ) : (
          <ul className="divide-y divide-divider">
            {ca.site_verifications.map((v) => (
              <li key={v.id} className="py-2.5 text-sm">
                <p className={cn('font-semibold', v.outcome === 'corrected' ? 'text-accent-700' : 'text-red-700')}>
                  {v.outcome_display}
                </p>
                <p className="text-xs text-neutral-600">
                  {v.verified_by.full_name} · {formatDate(v.visited_on)}{v.notes && ` — ${v.notes}`}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {modal === 'notify' && <NotificationModal ca={ca} onClose={() => setModal(null)} />}
      {modal === 'visit' && <SiteVisitModal ca={ca} onClose={() => setModal(null)} />}
    </div>
  );
}

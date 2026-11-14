import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate, formatDateTime } from '@/lib/utils';
import { monthlyReportsApi } from '../api/monthlyReportsApi';
import InputsPanel from '../components/InputsPanel';
import { League, Readiness, ReportBody, SectionTitle, Statistics } from '../components/ReportParts';
import { apiError, ghost, input, monthLabel, openBlob, primary, secondary } from '../format';
import { useReportMonth, useReportMutation } from '../hooks/useMonthlyReports';
import type { Narrative, ReportMonth, SnapshotSummary } from '../types';

const SECTIONS: [string, string][] = [
  ['s1', 'Executive summary'], ['s2', 'Statistics'], ['s3', 'Activities'], ['s4', 'Resource needs'],
  ['s5', 'PI league'], ['s6', 'Next month'],
];

function Revisions({ month, snapshots, manager }: { month: string; snapshots: SnapshotSummary[]; manager: boolean }) {
  const retry = useReportMutation((rev: number) => monthlyReportsApi.retryPdf(month, rev));
  async function download(rev: number) {
    openBlob(await monthlyReportsApi.snapshotPdf(month, rev), `OHS-report-${month}-rev${rev}.pdf`);
  }
  if (snapshots.length === 0) return null;
  return (
    <section className="card space-y-2 p-4">
      <p className="kicker">Approved revisions</p>
      <ul className="space-y-2 text-sm">
        {snapshots.map((s, i) => (
          <li key={s.id}>
            <b className="text-ink">Rev {s.revision_number}</b>
            {i > 0 && <span className="text-xs text-neutral-600"> · superseded</span>}
            <span className="block text-xs text-neutral-600">{s.approved_by} · {formatDateTime(s.approved_at)}</span>
            {s.correction_reason && <span className="block text-xs text-neutral-600">Correction: {s.correction_reason}</span>}
            {s.pdf_status === 'ready' && <button type="button" className="link text-xs" onClick={() => void download(s.revision_number)}>PDF</button>}
            {s.pdf_status === 'pending' && <span className="text-xs text-neutral-600">PDF being generated…</span>}
            {s.pdf_status === 'failed' && (
              <span className="text-xs text-red-700">PDF failed.{' '}
                {manager && <button type="button" className="link" onClick={() => retry.mutate(s.revision_number)}>Try again</button>}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** ``value`` is what's saved; ``seed`` (e.g. a drafted summary) starts the text unsaved. */
function NarrativeField({ month, field, title, n, value, seed, children }: {
  month: string; field: keyof Narrative; title: string; n: number; value: string; seed?: string | null; children?: React.ReactNode;
}) {
  const [text, setText] = useState(seed ?? value);
  const save = useReportMutation((next: string) => monthlyReportsApi.saveNarrative(month, { [field]: next }));
  const dirty = text !== value;
  return (
    <section className="space-y-2">
      <SectionTitle n={n} id={`s${n}`} title={title} />
      {children}
      <textarea className={cn(input, 'min-h-[110px] leading-relaxed')} value={text} aria-label={title}
                onChange={(e) => setText(e.target.value)} onBlur={() => dirty && save.mutate(text)} />
      <div className="flex items-center gap-3 text-xs text-neutral-600">
        {save.isPending ? 'Saving…' : dirty ? <button type="button" className="link" onClick={() => save.mutate(text)}>Save</button> : 'Saved'}
        {save.error && <span role="alert" className="text-red-700">{apiError(save.error)}</span>}
      </div>
    </section>
  );
}

function SummaryDraft({ month, onDraft }: { month: string; onDraft: (text: string) => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-neutral-600">
      <button type="button" className={ghost} disabled={busy} onClick={async () => {
        setBusy(true);
        try { onDraft(await monthlyReportsApi.draftSummary(month)); } finally { setBusy(false); }
      }}>
        Draft from the figures
      </button>
      <span>A factual first draft built from section 2. Review and edit before approving.</span>
    </div>
  );
}

function ApprovedView({ data, month }: { data: ReportMonth; month: string }) {
  const snap = data.approved!;
  return (
    <>
      <p className="rounded border border-emerald-600/40 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
        Approved snapshot · Rev {snap.revision} · {snap.approved_by}, {formatDate(snap.approved_at)}.
        {' '}Figures and text are locked; a correction becomes the next revision.
        {snap.correction_reason && <span className="block text-xs">Correction: {snap.correction_reason}</span>}
      </p>
      <ReportBody narrative={snap.narrative} data={snap} baselines={snap.baselines} />
      <p className="text-xs text-neutral-600">Snapshot of {monthLabel(month)} as approved. Source records may have changed since.</p>
    </>
  );
}

function Correction({ month }: { month: string }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const correct = useReportMutation(() => monthlyReportsApi.correct(month, reason));
  if (!open) return <button type="button" className={secondary} onClick={() => setOpen(true)}>Start correction…</button>;
  return (
    <div className="w-full space-y-2">
      <input className={input} autoFocus placeholder="What is being corrected, and why" aria-label="Correction reason"
             value={reason} onChange={(e) => setReason(e.target.value)} />
      <div className="flex gap-2">
        <button type="button" className={primary} disabled={!reason.trim() || correct.isPending} onClick={() => correct.mutate(undefined)}>
          Start the next revision
        </button>
        <button type="button" className={ghost} onClick={() => setOpen(false)}>Cancel</button>
      </div>
      {correct.error && <p role="alert" className="text-sm text-red-700">{apiError(correct.error)}</p>}
    </div>
  );
}

/** One month's report: the draft (HSE) or the approved snapshot (prototype 1k). */
export default function MonthlyReportPage() {
  const { month = '' } = useParams<{ month: string }>();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data, isLoading, error } = useReportMonth(month);
  const start = useReportMutation(() => monthlyReportsApi.start(month));
  const approve = useReportMutation(() => monthlyReportsApi.approve(month));
  const [summaryKey, setSummaryKey] = useState(0);
  const [drafted, setDrafted] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);

  if (isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (error || !data) {
    return (
      <div className="px-4 py-8 lg:px-8">
        <p className="text-sm text-neutral-700">The {monthLabel(month)} report hasn’t been approved yet.</p>
        <Link to="/monthly-reports" className="link text-sm">Back to monthly reports</Link>
      </div>
    );
  }

  const report = data.report;
  const draft = manager && report?.status === 'draft';
  const blocked = (data.readiness ?? []).filter((c) => !c.ok);
  const state = !report ? 'not started' : report.status === 'approved' ? `approved · Rev ${report.revision_number}`
    : report.revision_number > 1 ? `correction · Rev ${report.revision_number} draft` : 'draft';

  async function preview() {
    setPreviewing(true);
    try { openBlob(await monthlyReportsApi.previewPdf(month), `OHS-report-${month}-draft.pdf`); } finally { setPreviewing(false); }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/monthly-reports" className="link text-sm">← Monthly reports</Link>
      <div className="mt-3 flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="font-heading text-[26px] font-medium text-ink">
          {monthLabel(month)} <span className="text-base text-neutral-600">· {manager ? state : `approved · Rev ${data.approved?.revision}`}</span>
        </h1>
        {manager && (
          <div className="flex flex-wrap gap-2">
            {!report && <button type="button" className={primary} disabled={start.isPending} onClick={() => start.mutate(undefined)}>Start report</button>}
            {draft && <button type="button" className={secondary} disabled={previewing} onClick={() => void preview()}>Preview PDF</button>}
            {draft && (
              <button type="button" className={primary} disabled={blocked.length > 0 || approve.isPending}
                      title={blocked.length ? 'Complete the readiness checks first' : undefined}
                      onClick={() => approve.mutate(undefined)}>
                Approve &amp; lock{blocked.length ? ' (blocked)' : ''}
              </button>
            )}
            {manager && report?.status === 'approved' && <Correction month={month} />}
          </div>
        )}
      </div>
      {(start.error || approve.error) && <p role="alert" className="mt-2 text-sm text-red-700">{apiError(start.error ?? approve.error)}</p>}
      {draft && <p className="mt-1 text-xs text-neutral-600">After approval the snapshot is locked; corrections become the next revision.</p>}

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
          {manager && data.readiness && report?.status !== 'approved' && (
            <section className="card space-y-2 p-4">
              <p className="kicker">Readiness</p>
              <Readiness checks={data.readiness} />
              {blocked.some((c) => c.key === 'pis_reviewed') && (
                <Link className="link text-xs" to="/potential-incidents?status=submitted">Review PIs →</Link>
              )}
            </section>
          )}
          <section className="card space-y-1 p-4 text-sm">
            <p className="kicker mb-1">Sections</p>
            {SECTIONS.map(([id, title], i) => <a key={id} href={`#${id}`} className="block text-accent-700 hover:underline">{i + 1} {title}</a>)}
            {draft && <a href="#inputs" className="block text-accent-700 hover:underline">Monthly inputs</a>}
          </section>
          <Revisions month={month} snapshots={data.snapshots} manager={manager} />
        </aside>

        <main className="min-w-0 space-y-6">
          {manager && (data.changes_since_approval?.length ?? 0) > 0 && (
            <div className="rounded border border-amber-400 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              <b>Changed at source since approval:</b>{' '}
              {data.changes_since_approval!.map((c) => `${c.label} ${c.approved ?? '—'} → ${c.now ?? '—'}`).join('; ')}.
              Start a correction if the report should reflect this.
            </div>
          )}

          {!draft && data.approved && <ApprovedView data={data} month={month} />}
          {!draft && !data.approved && manager && (
            <p className="text-sm text-neutral-700">
              No report yet. Start it to write the narrative; monthly inputs can be entered now.
            </p>
          )}

          {manager && report?.status !== 'approved' && data.live && <InputsPanel month={month} inputs={data.live.inputs} />}

          {draft && data.live && report && (
            <>
              {report.revision_number > 1 && (
                <p className="rounded border border-divider bg-paper px-3 py-2 text-sm">
                  Correction (Rev {report.revision_number}): {report.correction_reason}. Rev {report.revision_number - 1} stays
                  in force until this is approved.
                </p>
              )}
              <NarrativeField key={`s1-${summaryKey}`} month={month} field="executive_summary" n={1} title="Executive summary"
                              value={report.executive_summary} seed={drafted}>
                <SummaryDraft month={month} onDraft={(text) => { setDrafted(text); setSummaryKey((k) => k + 1); }} />
              </NarrativeField>
              <section className="space-y-2">
                <SectionTitle n={2} id="s2" title="Statistics" note="Computed from the records — not editable here. Correct a figure at its source; it updates here until approval." />
                <Statistics data={data.live} baselines={data.baselines ?? {}} />
              </section>
              <NarrativeField month={month} field="activities" n={3} title="Activities" value={report.activities} />
              <NarrativeField month={month} field="resource_needs" n={4} title="Resource needs" value={report.resource_needs} />
              <section className="space-y-2"><SectionTitle n={5} id="s5" title="PI league" /><League league={data.live.league} /></section>
              <NarrativeField month={month} field="next_month" n={6} title="Next month" value={report.next_month} />
            </>
          )}

          {manager && report?.history && report.history.length > 0 && (
            <details className="border-t border-divider pt-3 text-sm">
              <summary className="cursor-pointer text-accent-700">History ({report.history.length})</summary>
              <ol className="mt-2 space-y-1">
                {report.history.map((h, i) => (
                  <li key={i} className="text-xs text-neutral-700"><b className="text-ink">{h.event}</b> · {h.actor} · {formatDateTime(h.created_at)}{h.comment && ` — ${h.comment}`}</li>
                ))}
              </ol>
            </details>
          )}
        </main>
      </div>
    </div>
  );
}

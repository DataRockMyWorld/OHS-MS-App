import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckIcon, SparklesIcon } from '@heroicons/react/24/outline';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary } from '@/features/context/format';
import { useAcceptSuggestion, useAiHistory, useAiRequest, useRequirements, useStartAi } from '../hooks';
import type { AiRequest, Requirement, Suggestion } from '../types';

const ACTION_LABEL: Record<Suggestion['action'], string> = {
  update: 'Update', add_requirement: 'New requirement', add_source: 'New legal source',
};

function SuggestionCard({ request, index, s, current }: {
  request: AiRequest; index: number; s: Suggestion; current?: Requirement;
}) {
  const accept = useAcceptSuggestion(request.id);
  const done = request.applied.includes(index);
  return (
    <li className={cn('space-y-2 rounded-md border p-3 text-sm', done ? 'border-emerald-300 bg-emerald-50/50' : 'border-divider bg-paper')}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-medium text-ink">
          <span className="mr-2 rounded-sm bg-accent-100 px-1.5 py-0.5 text-xs text-accent-800">{ACTION_LABEL[s.action]}</span>
          {s.action === 'update' ? (current ? <Link className="link" to={`/legal/${current.id}`}>{s.ref}</Link> : s.ref)
            : s.action === 'add_requirement' ? `${s.kind === 'other' ? 'Other requirement' : `Obligation under ${s.source_code}`}`
              : s.changes.find((c) => c.field === 'code')?.value}
        </p>
        {done ? <span className="inline-flex items-center gap-1 text-xs text-emerald-800"><CheckIcon className="h-4 w-4" /> Accepted</span> : (
          <button type="button" className={primary} disabled={accept.isPending}
                  onClick={() => accept.mutate({ index })}>Accept</button>
        )}
      </div>
      <table className="w-full text-left text-xs">
        <thead className="text-neutral-500"><tr><th className="w-40 py-1 font-normal">Field</th>
          {s.action === 'update' && <th className="py-1 font-normal">Now</th>}<th className="py-1 font-normal">Proposed</th></tr></thead>
        <tbody className="align-top">
          {s.changes.map((c) => (
            <tr key={c.field} className="border-t border-divider">
              <td className="py-1 pr-2 text-neutral-700">{c.field.replace(/_/g, ' ')}</td>
              {s.action === 'update' && (
                <td className="py-1 pr-2 text-neutral-500 line-through decoration-neutral-400">
                  {String((current as unknown as Record<string, unknown> | undefined)?.[c.field] ?? '') || '—'}</td>
              )}
              <td className="whitespace-pre-line py-1 text-ink">{c.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-neutral-700"><b>Why:</b> {s.reason}</p>
      {s.quote && <blockquote className="border-l-2 border-accent-300 pl-2 text-xs italic text-neutral-600">“{s.quote}”</blockquote>}
      {accept.error && <p role="alert" className="text-xs text-red-700">{apiError(accept.error)}</p>}
    </li>
  );
}

function Proposal({ id }: { id: string }) {
  const { data: req } = useAiRequest(id);
  const { data: reqs = [] } = useRequirements();
  if (!req) return null;
  if (req.status === 'pending') return <p className="card p-4 sm:p-5 animate-pulse text-sm text-neutral-600">Reading the text against the register…</p>;
  if (req.status === 'failed') return <p role="alert" className="card p-4 sm:p-5 text-sm text-red-700">{req.error}</p>;
  const suggestions = req.result.suggestions ?? [];
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <div>
        <p className="kicker">Proposed changes · {req.source_note}</p>
        <p className="mt-1 text-sm text-ink">{req.result.summary}</p>
      </div>
      {req.result.verify && (
        <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950">
          <b>Before accepting:</b> {req.result.verify}</p>
      )}
      {suggestions.length === 0 ? <p className="text-sm text-neutral-600">No change to the register follows from this text.</p> : (
        <ol className="space-y-2">
          {suggestions.map((s, i) => (
            <SuggestionCard key={i} request={req} index={i} s={s} current={reqs.find((r) => r.ref === s.ref)} />
          ))}
        </ol>
      )}
      <p className="text-xs text-neutral-600">Accepted items are saved through the register’s rules, with this text quoted in their
        history. New entries start “to validate” and “not assessed”: the AI never records applicability or compliance.</p>
    </section>
  );
}

/** HSE pastes a legal change, regulator notice or client requirement; the AI proposes register changes to accept. */
export default function AiUpdates() {
  const [form, setForm] = useState({ prompt: '', source_note: '' });
  const [current, setCurrent] = useState<string>();
  const start = useStartAi();
  const { data: history = [] } = useAiHistory('update');
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_18rem]">
      <div className="space-y-4">
        <form className="card p-4 sm:p-5 space-y-3" onSubmit={(e) => {
          e.preventDefault();
          start.mutate({ kind: 'update', ...form }, { onSuccess: (r) => setCurrent(r.id) });
        }}>
          <div>
            <p className="flex items-center gap-1.5 font-heading text-lg font-semibold text-ink">
              <SparklesIcon className="h-5 w-5 text-accent" aria-hidden /> Update the register from a change</p>
            <p className="text-sm text-neutral-600">Paste a new or amended law, a regulator notice or a client HSE requirement. The AI
              proposes changes; you accept them one by one. News and summaries must be checked against the official text (HSP-613).</p>
          </div>
          <div><label className={label} htmlFor="ai-source">Where is this text from?</label>
            <input id="ai-source" className={input} value={form.source_note} placeholder="e.g. Gazette notice, 3 Nov 2026; TotalEnergies HSE rules Ed. 4"
                   onChange={(e) => setForm({ ...form, source_note: e.target.value })} /></div>
          <div><label className={label} htmlFor="ai-text">Text</label>
            <textarea id="ai-text" rows={8} className={input} value={form.prompt}
                      onChange={(e) => setForm({ ...form, prompt: e.target.value })} /></div>
          {start.error && <p role="alert" className="text-sm text-red-700">{apiError(start.error)}</p>}
          <div className="flex gap-2">
            <button className={primary} disabled={start.isPending || !form.prompt.trim()}>Propose changes</button>
            {current && <button type="button" className={secondary} onClick={() => { setCurrent(undefined); setForm({ prompt: '', source_note: '' }); }}>New text</button>}
          </div>
        </form>
        {current && <Proposal id={current} />}
      </div>
      <aside className="card p-4 sm:p-5 h-fit space-y-2 text-sm">
        <p className="kicker">Earlier proposals</p>
        {history.length === 0 ? <p className="text-neutral-600">None yet.</p> : (
          <ul className="divide-y divide-divider">
            {history.map((h) => (
              <li key={h.id}>
                <button type="button" onClick={() => setCurrent(h.id)}
                        className={cn('w-full py-2 text-left hover:text-accent', current === h.id && 'font-semibold')}>
                  {h.source_note || h.prompt.slice(0, 50)}
                  <span className="block text-xs font-normal text-neutral-600">
                    {formatDate(h.created_at)} · {h.status === 'done' ? `${h.applied.length}/${h.result.suggestions?.length ?? 0} accepted` : h.status}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
    </div>
  );
}

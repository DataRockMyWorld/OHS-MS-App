import { useState } from 'react';
import { Link } from 'react-router-dom';
import { MagnifyingGlassIcon, SparklesIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { cn } from '@/lib/utils';
import { apiError, input } from '@/features/context/format';
import { useAiRequest, useRequirements, useStartAi } from '../hooks';

const EXAMPLES = [
  'What do we need for fire certificates at our offices?',
  'Which obligations apply to fuel-contaminated waste?',
  'What must drivers of GPS vehicles hold?',
];

/**
 * One box for both: typing filters the table at once (every word must match);
 * "Ask" sends the question to the AI, which answers from the register and cites
 * the entries it used.
 */
export default function AskPanel({ q, setQ, aiEnabled, onShowRefs }: {
  q: string; setQ: (q: string) => void; aiEnabled: boolean; onShowRefs: (refs: string[]) => void;
}) {
  const [text, setText] = useState(q);
  const [requestId, setRequestId] = useState<string>();
  const start = useStartAi();
  const { data: answer } = useAiRequest(requestId);
  const { data: all = [] } = useRequirements();
  const idOf = (ref: string) => all.find((r) => r.ref === ref)?.id;

  const ask = (question = text) => {
    if (!question.trim()) return;
    setText(question);
    setQ(''); // a sentence is not a keyword filter: the answer cites the entries instead
    start.mutate({ kind: 'ask', prompt: question }, { onSuccess: (r) => setRequestId(r.id) });
  };

  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-label="Search and ask the register">
      <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); if (aiEnabled) ask(); }}>
        <div className="relative flex-1">
          <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-500" aria-hidden />
          <input className={cn(input, 'h-11 pl-9 pr-9 text-[15px]')} type="search" value={text}
                 aria-label="Search the register or ask a question"
                 placeholder={aiEnabled ? 'Search the register, or ask a question…' : 'Search IDs, laws, themes, sites, regulators…'}
                 onChange={(e) => { setText(e.target.value); setQ(e.target.value); }} />
          {text && (
            <button type="button" aria-label="Clear" onClick={() => { setText(''); setQ(''); setRequestId(undefined); }}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-neutral-500 hover:text-ink">
              <XMarkIcon className="h-4 w-4" />
            </button>
          )}
        </div>
        {aiEnabled && (
          <button type="submit" disabled={!text.trim() || start.isPending}
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50">
            <SparklesIcon className="h-4 w-4" aria-hidden /> Ask AI
          </button>
        )}
      </form>
      {aiEnabled && !requestId && !text && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-neutral-600">
          <span>Try:</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" onClick={() => ask(ex)}
                    className="rounded-full border border-divider px-2.5 py-0.5 text-ink hover:border-accent-400">{ex}</button>
          ))}
        </div>
      )}
      {!aiEnabled && (
        <p className="text-xs text-neutral-600">Typing filters the table: every word must appear (e.g. “fire kumasi”). The AI
          assistant is off until an API key is set for this installation.</p>
      )}
      {start.error && <p role="alert" className="text-sm text-red-700">{apiError(start.error)}</p>}
      {answer && (
        <div className="rounded-md border border-accent-200 bg-accent-100/60 p-3 text-sm" aria-live="polite">
          <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-accent-800">
            <SparklesIcon className="h-3.5 w-3.5" aria-hidden /> AI answer from the register
          </p>
          {answer.status === 'pending' && <p className="animate-pulse text-neutral-600">Reading the register…</p>}
          {answer.status === 'failed' && <p role="alert" className="text-red-700">{answer.error}</p>}
          {answer.status === 'done' && (
            <div className="space-y-2">
              <p className="whitespace-pre-line text-ink">{answer.result.answer}</p>
              {!!answer.result.refs?.length && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs text-neutral-600">Based on</span>
                  {answer.result.refs.map((ref) => {
                    const id = idOf(ref);
                    return id
                      ? <Link key={ref} to={`/legal/${id}`} className="rounded-sm border border-accent-300 bg-paper px-1.5 py-0.5 text-xs text-accent-800 hover:bg-accent-100">{ref}</Link>
                      : <span key={ref} className="rounded-sm border border-divider bg-paper px-1.5 py-0.5 text-xs">{ref}</span>;
                  })}
                  <button type="button" className="link text-xs" onClick={() => onShowRefs(answer.result.refs!)}>Show these in the table</button>
                </div>
              )}
              {answer.result.caveats && <p className="text-xs text-amber-900"><b>Check:</b> {answer.result.caveats}</p>}
              <p className="text-[11px] text-neutral-500">AI answers can be wrong. Rely on the cited entries and the official text.</p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

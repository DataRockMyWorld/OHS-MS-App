import { useState } from 'react';
import { cn } from '@/lib/utils';
import { apiError, input, label, primary, secondary } from '@/features/context/format';
import { useScore } from '../hooks';
import { SCORE_MEANING, started, type ObjectiveDetail, type Quarter } from '../types';
import { scoreFill } from '../format';

/** Q1–Q4 decision on effectiveness, by the workbook's Score Table. */
export default function Scores({ o, editable }: { o: ObjectiveDetail; editable: boolean }) {
  const score = useScore(o.id);
  const [form, setForm] = useState<{ quarter: Quarter; score: string; evidence: string } | null>(null);
  const edit = (q: Quarter) => setForm({ quarter: q, score: o.scores[q]?.score.toString() ?? '', evidence: o.scores[q]?.evidence ?? '' });
  return (
    <section className="card space-y-3 p-4 text-sm sm:p-5">
      <p className="kicker">Decision on effectiveness</p>
      <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {(['1', '2', '3', '4'] as Quarter[]).map((q) => {
          const s = o.scores[q], open = started(o.year, 3 * Number(q) - 2);
          return (
            <li key={q} className="space-y-1 rounded border border-divider p-3">
              <p className="flex items-center justify-between gap-2"><b>Q{q}</b>
                <span className={cn('rounded-sm px-2 font-heading text-xl font-medium lining-nums', scoreFill(s) ?? 'text-neutral-500')}>{s ? s.score : '—'}</span></p>
              <p className="text-neutral-700">{s ? s.meaning : open ? 'Not scored' : 'Not started'}</p>
              {s && <p className="text-xs text-neutral-600">{s.evidence} · {s.scored_by}</p>}
              {editable && open && <button type="button" className="link" onClick={() => edit(q)}>{s ? 'Change' : 'Score'}</button>}
            </li>
          );
        })}
      </ul>
      {form && (
        <form className="grid gap-3 rounded border border-divider bg-canvas/50 p-3" onSubmit={(e) => {
          e.preventDefault();
          score.mutate({ quarter: Number(form.quarter), score: Number(form.score), evidence: form.evidence }, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor="sc-score">Q{form.quarter} score</label>
            <select id="sc-score" className={input} value={form.score} onChange={(e) => setForm({ ...form, score: e.target.value })}>
              <option value="">Choose…</option>
              {SCORE_MEANING.map((m, n) => <option key={m} value={n}>{n} — {m}</option>)}
            </select></div>
          <div><label className={label} htmlFor="sc-ev">Evidence behind the score</label>
            <textarea id="sc-ev" rows={2} className={input} value={form.evidence} onChange={(e) => setForm({ ...form, evidence: e.target.value })} /></div>
          {score.error && <p role="alert" className="text-red-700">{apiError(score.error)}</p>}
          <div className="flex gap-2"><button className={primary} disabled={score.isPending || form.score === ''}>Save score</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
    </section>
  );
}

import { cn } from '@/lib/utils';
import { formatValue, monthLabel } from '../format';
import {
  GROUP_LABELS, type Baselines, type Computed, type Figure, type FigureGroup, type InputRow, type Narrative,
  type ReadinessCheck,
} from '../types';

export function SectionTitle({ n, title, id, note }: { n: number; title: string; id: string; note?: string }) {
  return (
    <div id={id} className="scroll-mt-20">
      <h2 className="font-heading text-lg text-ink">{n} · {title}</h2>
      {note && <p className="text-xs text-neutral-600">{note}</p>}
    </div>
  );
}

export function Readiness({ checks }: { checks: ReadinessCheck[] }) {
  return (
    <ul className="space-y-1.5 text-sm">
      {checks.map((c) => (
        <li key={c.key} className="flex gap-2">
          <span aria-hidden className={c.ok ? 'text-emerald-700' : 'text-red-700'}>{c.ok ? '☑' : '☐'}</span>
          <span className="sr-only">{c.ok ? 'Done:' : 'Not done:'}</span>
          <span className={cn(!c.ok && 'text-ink')}>
            {c.label}{c.detail && <span className={cn('text-xs', c.ok ? 'text-neutral-600' : 'text-red-700')}> — {c.detail}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

function inputValue(i: InputRow): string {
  if (i.state === 'missing') return 'Not entered';
  if (i.state === 'not_applicable') return 'Not applicable';
  return formatValue(i.value, i.unit);
}

/** Section 2: computed figures with baselines from approved reports, then the monthly inputs. */
export function Statistics({ data, baselines }: { data: Computed; baselines: Baselines }) {
  const groups = Object.keys(GROUP_LABELS) as FigureGroup[];
  const month = monthLabel(data.month, 'short');
  const row = (f: Figure) => {
    const base = baselines[f.key];
    return (
      <tr key={f.key}>
        <td className="px-3 py-1.5">
          {f.label}
          {f.note && <span className="block text-[11px] text-neutral-600">{f.note}</span>}
        </td>
        <td className={cn('px-3 py-1.5 text-right font-medium tabular-nums', f.value === null && 'text-red-700')}>
          {formatValue(f.value, f.unit)}
        </td>
        <td className="px-3 py-1.5 text-right tabular-nums text-neutral-700">{formatValue(base?.previous, f.unit)}</td>
        <td className="px-3 py-1.5 text-right tabular-nums text-neutral-700">
          {formatValue(base?.average, f.unit)}{base?.months ? <span className="text-[11px] text-neutral-500"> ({base.months})</span> : null}
        </td>
      </tr>
    );
  };
  return (
    <div className="overflow-x-auto rounded border border-divider bg-paper">
      <table className="w-full min-w-[560px] text-sm">
        <thead className="border-b border-divider text-xs text-neutral-600">
          <tr>
            <th className="px-3 py-2 text-left font-normal">Measure</th>
            <th className="px-3 py-2 text-right font-normal">{month}</th>
            <th className="px-3 py-2 text-right font-normal">Previous month</th>
            <th className="px-3 py-2 text-right font-normal">12-month average</th>
          </tr>
        </thead>
        {groups.map((g) => {
          const figures = data.figures.filter((f) => f.group === g);
          if (figures.length === 0) return null;
          return (
            <tbody key={g} className="divide-y divide-divider border-b border-divider">
              <tr><th colSpan={4} className="px-3 pb-1 pt-2.5 text-left text-xs font-semibold text-accent-800">{GROUP_LABELS[g]}</th></tr>
              {figures.map(row)}
            </tbody>
          );
        })}
        <tbody className="divide-y divide-divider">
          <tr><th colSpan={4} className="px-3 pb-1 pt-2.5 text-left text-xs font-semibold text-accent-800">Monthly inputs</th></tr>
          {data.inputs.map((i) => (
            <tr key={i.code}>
              <td className="px-3 py-1.5">
                {i.label}
                {i.state === 'not_applicable' && <span className="block text-[11px] text-neutral-600">{i.na_reason}</span>}
              </td>
              <td className={cn('px-3 py-1.5 text-right font-medium', i.state === 'missing' && 'text-red-700')}>{inputValue(i)}</td>
              <td className="px-3 py-1.5" colSpan={2} />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Section 5: the PI league for the month. */
export function League({ league }: { league: Computed['league'] }) {
  const s = league.summary;
  return (
    <div className="space-y-2">
      <p className="text-sm text-neutral-700">
        Participation {formatValue(s.participation_pct, 'percent')} · {s.members_meeting_target} of {s.members_with_target} members on
        target · {s.accepted} accepted, {s.unique_issues} unique issues
      </p>
      <div className="overflow-x-auto rounded border border-divider bg-paper">
        <table className="w-full min-w-[480px] text-sm">
          <thead className="border-b border-divider text-left text-xs text-neutral-600">
            <tr><th className="px-3 py-2 font-normal">Rank</th><th className="px-3 py-2 font-normal">Member</th>
              <th className="px-3 py-2 font-normal">Job role</th><th className="px-3 py-2 text-right font-normal">Accepted / target</th>
              <th className="px-3 py-2 text-right font-normal">Achievement</th></tr>
          </thead>
          <tbody className="divide-y divide-divider">
            {league.rows.map((r) => (
              <tr key={r.user_id}>
                <td className="px-3 py-1.5">{r.rank ?? '—'}</td>
                <td className="px-3 py-1.5">{r.name}</td>
                <td className="px-3 py-1.5 text-neutral-700">{r.job_role ?? '—'}</td>
                <td className="px-3 py-1.5 text-right tabular-nums">{r.accepted} / {r.target ?? '—'}</td>
                <td className="px-3 py-1.5 text-right tabular-nums">{r.achievement_pct === null ? 'No target' : `${r.achievement_pct}%`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Text({ text }: { text: string }) {
  return text.trim()
    ? <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{text}</p>
    : <p className="text-sm italic text-neutral-600">Nothing recorded.</p>;
}

/** The six sections, read-only (an approved snapshot). */
export function ReportBody({ narrative, data, baselines }: { narrative: Narrative; data: Computed; baselines: Baselines }) {
  return (
    <div className="space-y-6">
      <section className="space-y-2"><SectionTitle n={1} id="s1" title="Executive summary" /><Text text={narrative.executive_summary} /></section>
      <section className="space-y-2">
        <SectionTitle n={2} id="s2" title="Statistics" note="Computed from the records. Baselines use approved reports only (months counted in brackets)." />
        <Statistics data={data} baselines={baselines} />
      </section>
      <section className="space-y-2"><SectionTitle n={3} id="s3" title="Activities" /><Text text={narrative.activities} /></section>
      <section className="space-y-2"><SectionTitle n={4} id="s4" title="Resource needs" /><Text text={narrative.resource_needs} /></section>
      <section className="space-y-2"><SectionTitle n={5} id="s5" title="PI league" /><League league={data.league} /></section>
      <section className="space-y-2"><SectionTitle n={6} id="s6" title="Next month" /><Text text={narrative.next_month} /></section>
    </div>
  );
}

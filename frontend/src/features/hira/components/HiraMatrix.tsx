import { cn } from '@/lib/utils';
import type { MatrixData } from '@/features/context/types';
import { EFFECT_LABELS, PROBABILITY_LABELS } from '@/features/context/types';

/** Solid cell fills of the GPS 5 × 5 matrix sheet. */
const FILL: Record<string, string> = { low: 'bg-[#00B050]', medium: 'bg-[#FFFF00]', high: 'bg-[#FF0000]' };

function scoreRange(matrix: MatrixData, band: string): string {
  const scores = matrix.cells.filter((c) => c.band === band).map((c) => c.probability * c.effect);
  return scores.length ? `${Math.min(...scores)}–${Math.max(...scores)}` : '';
}

/**
 * The GPS OH&S 5 × 5 matrix, coloured as in the workbook. Each cell shows its
 * score and how many hazards sit there (initial or residual rating); clicking
 * a cell filters the register to it.
 */
export default function HiraMatrix({ matrix, counts, unscored, which, onWhich, selected, onSelect }: {
  matrix: MatrixData;
  counts: Record<string, number>;
  unscored: number;
  which: 'initial' | 'residual';
  onWhich: (w: 'initial' | 'residual') => void;
  selected: string | null;
  onSelect: (cell: string | null) => void;
}) {
  const bandOf = (p: number, e: number) => {
    const code = matrix.cells.find((c) => c.probability === p && c.effect === e)?.band;
    return matrix.bands.find((b) => b.code === code);
  };
  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-labelledby="matrix-heading">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="matrix-heading" className="font-heading text-lg font-semibold text-ink">GPS OH&S risk matrix (5 × 5)</h2>
        <div className="flex rounded border border-divider text-xs" role="group" aria-label="Count hazards by">
          {(['initial', 'residual'] as const).map((w) => (
            <button key={w} type="button" aria-pressed={which === w} onClick={() => onWhich(w)}
                    className={cn('px-2.5 py-1', which === w ? 'bg-accent text-white' : 'text-ink hover:bg-accent-100')}>
              {w === 'initial' ? 'Initial rating' : 'Residual rating'}
            </button>
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-4 lg:flex-row">
        <div className="overflow-x-auto">
          <table className="border-separate border-spacing-1 text-xs">
            <thead>
              <tr>
                <th className="w-28 p-1 text-left align-bottom font-normal text-neutral-600">Likely effect ↓<br />Probability →</th>
                {[1, 2, 3, 4, 5].map((p) => (
                  <th key={p} scope="col" className="w-[4.5rem] bg-[#244C70] p-1.5 font-semibold text-white">
                    {p}<span className="block font-normal opacity-80">{PROBABILITY_LABELS[p]}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[5, 4, 3, 2, 1].map((e) => (
                <tr key={e}>
                  <th scope="row" className="p-1 text-left font-normal text-neutral-700"><b>{e}</b> {EFFECT_LABELS[e]}</th>
                  {[1, 2, 3, 4, 5].map((p) => {
                    const band = bandOf(p, e);
                    const key = `${p}-${e}`;
                    const n = counts[key] ?? 0;
                    const active = selected === key;
                    return (
                      <td key={p} className="p-0">
                        <button type="button" onClick={() => onSelect(active ? null : key)}
                                aria-pressed={active}
                                aria-label={`Probability ${p}, effect ${e}: score ${p * e}, ${band?.label}; ${n} hazards`}
                                className={cn('flex h-14 w-full flex-col items-center justify-center text-black',
                                  FILL[band?.tone ?? ''] ?? 'bg-neutral-200',
                                  active ? 'outline outline-[3px] outline-offset-1 outline-ink' : 'hover:outline hover:outline-2 hover:outline-ink/50')}>
                          <span className="text-base font-semibold tabular-nums lining-nums">{p * e}</span>
                          <span className={cn('text-[11px] tabular-nums', n ? 'font-semibold' : 'opacity-50')}>
                            {n ? `${n} ${n === 1 ? 'hazard' : 'hazards'}` : '—'}
                          </span>
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="min-w-0 flex-1 space-y-2 text-xs">
          <table className="w-full border-collapse">
            <thead>
              <tr className="bg-[#244C70] text-left text-white">
                <th className="p-1.5 font-semibold">Rating</th><th className="p-1.5 font-semibold">Classification</th>
                <th className="p-1.5 font-semibold">Action guidance</th>
              </tr>
            </thead>
            <tbody>
              {matrix.bands.map((b) => (
                <tr key={b.code} className={cn(FILL[b.tone], 'text-black')}>
                  <td className="border border-white p-1.5 tabular-nums">{scoreRange(matrix, b.code)}</td>
                  <td className="border border-white p-1.5 font-semibold">{b.label}</td>
                  <td className="border border-white p-1.5">{b.guidance}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-neutral-600">
            Probability × likely effect, human injury and ill health only. Missing ratings mean unassessed, never zero
            {unscored ? <> — <b>{unscored} not scored</b></> : null}. A High residual risk means no uncontrolled work: put
            controls in place and reassess before work starts (HSP-612 §7).
          </p>
          {selected && (
            <button type="button" className="link" onClick={() => onSelect(null)}>
              Showing {which} rating {selected.replace('-', ' × ')} — show all
            </button>
          )}
        </div>
      </div>
    </section>
  );
}

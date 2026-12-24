import { Link } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { CELL, compactNotes } from '../format';
import type { CompactCell, EmployeeStub, Matrix, RequirementStub } from '../types';

/**
 * The Live Assessment: employees down, competencies across in category groups.
 * Each cell shows the workbook code as a symbol (✓ ✕ — ○ ?) with its role level; the word is in the label.
 */
export default function MatrixGrid({ data, employees, requirements, onCell }: {
  data: Matrix; employees: EmployeeStub[]; requirements: RequirementStub[];
  onCell: (employee: EmployeeStub, requirement: RequirementStub) => void;
}) {
  const groups: { label: string; reqs: RequirementStub[] }[] = [];
  for (const r of requirements) {
    const last = groups[groups.length - 1];
    if (last && last.label === r.category_display) last.reqs.push(r);
    else groups.push({ label: r.category_display, reqs: [r] });
  }
  if (!employees.length || !requirements.length) return <p className="text-sm text-neutral-600">Nothing here matches.</p>;
  return (
    <div className="max-h-[calc(100vh-15rem)] overflow-auto rounded border border-divider bg-paper">
      <table className="border-separate border-spacing-0 text-xs">
        <thead className="sticky top-0 z-20 bg-paper">
          <tr>
            <th rowSpan={2} className="sticky left-0 z-30 min-w-[200px] border-b border-r border-divider bg-neutral-50 px-3 py-2 text-left font-semibold text-neutral-700">
              Employee
            </th>
            {groups.map((g) => (
              <th key={g.label} colSpan={g.reqs.length} className="border-b border-r border-divider bg-neutral-50 px-2 py-1 text-left font-semibold uppercase tracking-wide text-neutral-600">
                {g.label}
              </th>
            ))}
          </tr>
          <tr>
            {requirements.map((r) => (
              <th key={r.id} scope="col" title={`${r.code} ${r.name}${r.critical ? ' (critical)' : ''}`}
                  className="h-36 w-10 min-w-[40px] border-b border-r border-divider bg-paper align-bottom font-normal">
                <div className="mx-auto flex h-full w-6 items-end justify-center pb-1">
                  <span className="whitespace-nowrap text-left text-[11px] leading-none text-neutral-700 [writing-mode:vertical-rl] rotate-180">
                    <b className={cn('font-semibold', r.critical ? 'text-red-800' : 'text-ink')}>{r.code}</b> {r.name.length > 22 ? `${r.name.slice(0, 21)}…` : r.name}
                  </span>
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {employees.map((e) => (
            <tr key={e.id} className="group">
              <th scope="row" className="sticky left-0 z-10 border-b border-r border-divider bg-paper px-3 py-1.5 text-left font-normal group-hover:bg-accent-100">
                <Link to={`/training/employees/${e.id}`} className="block hover:underline">
                  <span className="font-mono text-[11px] text-neutral-500">{e.employee_id}</span> <span className="text-ink">{e.name}</span>
                </Link>
                <span className="block truncate text-[11px] text-neutral-500">{e.job_role_name || 'No role'}</span>
              </th>
              {requirements.map((r) => {
                const c: CompactCell = data.cells[e.id]?.[r.id] ?? { s: 'not_required', l: null, e: false, n: false };
                const look = CELL[c.s];
                const notes = compactNotes(c);
                const word = look.word || 'Not in role matrix';
                return (
                  <td key={r.id} className={cn('border-b border-r border-divider p-0 text-center', look.fill)}>
                    <button type="button" onClick={() => onCell(e, r)}
                            aria-label={`${e.name}, ${r.code} ${r.name}: ${word}${c.l ? `, level ${c.l}` : ''}${notes ? `, ${notes}` : ''}`}
                            title={`${r.code} ${r.name}\n${word}${c.l ? ` · level ${c.l}` : ''}${notes ? ` · ${notes}` : ''}`}
                            className={cn('relative flex h-9 w-full items-center justify-center text-sm font-semibold hover:ring-2 hover:ring-inset hover:ring-accent', look.tone)}>
                      {look.symbol}
                      {c.l && <span className="absolute right-0.5 top-0 text-[9px] font-normal text-neutral-500">{c.l}</span>}
                      {c.n && <span className="absolute bottom-0 left-0.5 text-[9px] font-normal text-amber-700" aria-hidden>●</span>}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function MatrixKey() {
  return (
    <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-600">
      {(['closed', 'gap', 'not_assessed', 'conditional', 'not_applicable'] as const).map((s) => (
        <span key={s}><b className={cn('font-semibold', CELL[s].tone)}>{CELL[s].symbol}</b> {CELL[s].word}</span>
      ))}
      <span><span className="text-amber-700">●</span> evidence date needed</span>
      <span>M / C / A role level</span>
    </p>
  );
}

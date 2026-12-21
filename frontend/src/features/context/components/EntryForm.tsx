import type { ReactNode } from 'react';
import { useDepartments } from '@/features/accounts/hooks/useTeam';
import { useOrgUsers } from '@/features/accounts/hooks/useOrgUsers';
import { cn, formatDate } from '@/lib/utils';
import { input, label as labelClass } from '../format';
import type { Field, Group, Values } from './fields';

function Display({ field, entry }: { field: Field; entry: Record<string, unknown> }) {
  const v = entry[field.name];
  let text: ReactNode = v as ReactNode;
  if (v === null || v === undefined || v === '' || (Array.isArray(v) && !v.length)) text = <span className="text-sm text-neutral-500">Not recorded</span>;
  else if (field.kind === 'user') text = (v as { full_name: string }).full_name;
  else if (field.kind === 'department') text = (v as { name: string }).name;
  else if (field.kind === 'departments') text = (v as { name: string }[]).map((d) => d.name).join(', ');
  else if (field.kind === 'date') text = formatDate(v as string);
  else if (field.kind === 'checkbox') text = v ? 'Yes' : 'No';
  else if (field.kind === 'select' || field.kind === 'score') text = field.options?.find(([k]) => k === String(v))?.[1] ?? String(v);
  return <dd className="mt-1 whitespace-pre-line text-[15px] leading-relaxed text-ink">{text}</dd>;
}

function Control({ field, value, onChange }: { field: Field; value: unknown; onChange: (v: unknown) => void }) {
  const { data: users = [] } = useOrgUsers();
  const { data: departments = [] } = useDepartments();
  const id = `f-${field.name}`;
  switch (field.kind) {
    case 'textarea':
      return <textarea id={id} rows={3} className={input} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} />;
    case 'date':
      return <input id={id} type="date" className={input} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} />;
    case 'checkbox':
      return <input id={id} type="checkbox" className="h-4 w-4" checked={!!value} onChange={(e) => onChange(e.target.checked)} />;
    case 'select':
    case 'score':
      return (
        <select id={id} className={input} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)}>
          {field.options?.map(([k, text]) => <option key={k} value={k}>{text}</option>)}
        </select>
      );
    case 'user':
      return (
        <select id={id} className={input} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)}>
          <option value="">Not assigned</option>
          {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
        </select>
      );
    case 'department':
      return (
        <select id={id} className={input} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)}>
          <option value="">None</option>
          {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      );
    case 'departments': {
      const chosen = (value as string[]) ?? [];
      return (
        <div className="flex flex-wrap gap-x-4 gap-y-1 rounded-md border border-divider bg-paper px-3 py-2 text-sm">
          {departments.length === 0 && <span className="text-neutral-500">No departments set up yet.</span>}
          {departments.map((d) => (
            <label key={d.id} className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={chosen.includes(d.id)}
                     onChange={(e) => onChange(e.target.checked ? [...chosen, d.id] : chosen.filter((x) => x !== d.id))} />
              {d.name}
            </label>
          ))}
        </div>
      );
    }
    default:
      return <input id={id} className={input} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} />;
  }
}

/**
 * Grouped register fields: read-only for readers, inputs while editing. ``place`` picks the
 * main column or the side panel (groups marked ``side``); without it every group is shown.
 * Groups marked ``editOnly`` are hidden when reading (their values are in the page header), and
 * ``hideEmpty`` ones while nothing in them is filled in.
 */
export function EntryFields({ groups, entry, values, onChange, editing, place }: {
  groups: Group[]; entry?: Record<string, unknown>; values: Values; onChange: (name: string, v: unknown) => void; editing: boolean;
  place?: 'main' | 'side';
}) {
  const filled = (g: Group) => g.fields.some((f) => !['', null, undefined].includes(entry?.[f.name] as string));
  const shown = groups.filter((g) => (editing || (!g.editOnly && (!g.hideEmpty || filled(g)))) && (!place || !!g.side === (place === 'side')));
  return (
    <>
      {shown.map((g) => {
        const narrow = place === 'side';
        return (
          <section key={g.title} className="card p-4 sm:p-5 space-y-4">
            <div>
              <p className="kicker">{g.title}</p>
              {g.note && <p className="mt-1 text-xs leading-relaxed text-neutral-600">{g.note}</p>}
            </div>
            <dl className={cn('grid gap-x-6 gap-y-4', !narrow && 'sm:grid-cols-2')}>
              {g.fields.filter((f) => editing || !f.title).map((f) => (
                <div key={f.name} className={cn(!narrow && f.wide && 'sm:col-span-2')}>
                  <dt className={editing ? undefined : 'text-xs text-neutral-600'}>
                    {editing ? <label htmlFor={`f-${f.name}`} className={labelClass}>{f.label}</label> : f.label}
                  </dt>
                  {editing
                    ? <Control field={f} value={values[f.name]} onChange={(v) => onChange(f.name, v)} />
                    : entry && <Display field={f} entry={entry} />}
                  {editing && f.help && <p className="mt-1 text-xs text-neutral-600">{f.help}</p>}
                </div>
              ))}
              {g.after?.(values)}
            </dl>
          </section>
        );
      })}
    </>
  );
}

import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import { input } from '../format';

/** Register sheets as underlined tabs: a count, or a dot when something in it is due. */
export function RegisterTabs({ name, tabs, tab, onTab }: {
  name: string; tab: string; onTab: (key: string) => void;
  tabs: { key: string; label: string; count?: number; due?: string | false }[];
}) {
  return (
    <nav aria-label={name} className="flex gap-x-6 overflow-x-auto border-b border-divider text-sm">
      {tabs.map((t) => (
        <button key={t.key} type="button" onClick={() => onTab(t.key)} aria-current={tab === t.key ? 'page' : undefined}
                className={cn('-mb-px whitespace-nowrap border-b-2 py-2', tab === t.key ? 'border-accent font-semibold text-ink' : 'border-transparent text-neutral-600 hover:text-ink')}>
          {t.label}
          {t.count !== undefined && <span className="ml-1.5 text-xs font-normal text-neutral-500">{t.count}</span>}
          {t.due && <span role="img" className="ml-1.5 inline-block h-1.5 w-1.5 rounded-full bg-amber-500 align-middle" aria-label={t.due} title={t.due} />}
        </button>
      ))}
    </nav>
  );
}

/** Search, the few filters given as children, and any filter a link brought in as a removable chip. */
export function RegisterToolbar({ placeholder, params, set, linked = {}, fullText = true, children }: {
  placeholder: string; params: URLSearchParams; set: (key: string, value: string) => void;
  linked?: Record<string, (value: string) => string>; fullText?: boolean; children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input className={cn(input, 'w-full sm:max-w-xs')} type="search" placeholder={placeholder} aria-label={placeholder}
             defaultValue={params.get('q') ?? ''} onChange={(e) => set('q', e.target.value)} />
      {children}
      {Object.keys(linked).filter((k) => params.get(k)).map((k) => (
        <button key={k} type="button" onClick={() => set(k, '')} className="rounded-sm bg-accent px-2.5 py-1 text-xs text-white">
          {linked[k](params.get(k)!)} ×
        </button>
      ))}
      {fullText && (
        <label className="ml-auto hidden items-center gap-1.5 text-xs text-neutral-700 sm:inline-flex">
          <input type="checkbox" checked={params.get('full') === '1'} onChange={(e) => set('full', e.target.checked ? '1' : '')} /> Full text
        </label>
      )}
    </div>
  );
}

import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { apiError } from '../format';

export const CHIP = 'inline-flex items-center rounded-sm border px-2 py-0.5 text-xs';

/** A register entry: header card, main column, side panel, history last; a sticky save bar while editing. */
export default function EntryLayout({ back, eyebrow, title, subtitle, chips, notice, missing, buttons, editing, hint, errors = [], main, side, history }: {
  back: [string, string]; eyebrow: ReactNode; title: string; subtitle?: ReactNode; chips?: ReactNode; notice?: ReactNode;
  missing?: string[]; buttons: ReactNode; editing: boolean; hint?: string; errors?: unknown[]; main: ReactNode; side?: ReactNode; history?: ReactNode;
}) {
  return (
    <div className="mx-auto max-w-6xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to={back[0]} className="link text-sm">← {back[1]}</Link>
      <div className="mt-4 space-y-3">
        <header className="card space-y-3 px-5 py-5 lg:px-7">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <p className="font-mono text-[12px] font-semibold text-neutral-600">{eyebrow}</p>
            <div className="flex gap-2">{buttons}</div>
          </div>
          <h1 className="font-heading text-[24px] font-medium leading-snug text-ink lg:text-[26px]">{title}</h1>
          {subtitle && <p className="-mt-2 text-sm text-neutral-700">{subtitle}</p>}
          {chips && <div className="flex flex-wrap items-center gap-2 text-xs">{chips}</div>}
          {notice && <p className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">{notice}</p>}
          {!!missing?.length && (
            <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">Still to complete: {missing.join(', ')}.</p>
          )}
        </header>
        {errors.filter(Boolean).map((e, i) => (
          <p key={i} role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{apiError(e)}</p>
        ))}
      </div>
      <div className={side ? 'mt-5 grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]' : 'mt-5'}>
        <div className="min-w-0 space-y-5">
          {main}
          {editing && (
            <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center justify-end gap-2 border-t border-divider bg-canvas/95 px-4 py-3 backdrop-blur lg:mx-0 lg:rounded lg:border lg:bg-paper">
              {hint && <span className="mr-auto text-xs text-neutral-600">{hint}</span>}
              {buttons}
            </div>
          )}
          {history && <div className={side ? 'hidden lg:block' : undefined}>{history}</div>}
        </div>
        {side && <aside className="min-w-0 space-y-5">{side}</aside>}
        {/* On phones the history comes after the side panel. */}
        {side && history && <div className="min-w-0 lg:hidden">{history}</div>}
      </div>
    </div>
  );
}

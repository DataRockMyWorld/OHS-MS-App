import type { ReactNode } from 'react';
import BrandMark from '@/components/layout/BrandMark';

/** The sign-in layout: the brand panel on desktop, one narrow column for the form. */
export default function AuthShell({ title, intro, children }: { title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-screen bg-canvas">
      {/* ── Brand panel (desktop) — the prototype sidebar's gradient ─────── */}
      <div className="hidden w-[420px] shrink-0 flex-col border-r border-accent-300 bg-gps-sidebar lg:flex">
        <div className="flex justify-center bg-gps-sidebar-halo px-10 pb-10 pt-16">
          <BrandMark className="h-[120px] w-[224px]" />
        </div>
        <div className="mt-auto px-10 pb-12 text-accent-900">
          <p className="font-heading text-[30px] font-medium leading-[1.1]">GPS OHS Management</p>
          <p className="mt-3 text-sm leading-relaxed">
            Report observations, follow up actions and keep HSE records in one place.
          </p>
        </div>
      </div>

      {/* ── Form ─────────────────────────────────────────────────────────── */}
      <div className="flex flex-1 items-center justify-center bg-gps-mobile px-6 py-12 lg:bg-none">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex justify-center lg:hidden">
            <BrandMark className="h-[60px] w-[112px]" />
          </div>
          <div className="mb-8">
            <h1 className="text-[30px] font-medium">{title}</h1>
            {intro && <p className="mt-1.5 text-sm text-neutral-700">{intro}</p>}
          </div>
          {children}
        </div>
      </div>
    </div>
  );
}

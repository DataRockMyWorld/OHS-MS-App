import { Suspense, useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { XMarkIcon } from '@heroicons/react/24/outline';
import { cn } from '@/lib/utils';
import Sidebar, { SidebarContent } from './Sidebar';
import NotificationBell from './NotificationBell';
import BrandMark from './BrandMark';
import { MOBILE_TABS, pageTitle, visibleItems } from './navigation';
import OutboxIndicator from '@/features/observations/components/OutboxIndicator';
import { useAuth } from '@/contexts/AuthContext';

/**
 * GPS application shell.
 *
 * Desktop (lg+): gradient sidebar, gradient header with the section title.
 * Phones and tablets: compact top bar, bottom tab bar and a menu drawer that
 * carries the full navigation. Pages render unchanged inside <Outlet />.
 */
export default function AppShell() {
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const title = pageTitle(pathname);

  useEffect(() => setMenuOpen(false), [pathname]);

  useEffect(() => {
    document.title = `${title} · GPS OHS`;
  }, [title]);

  // Fetch the pages used most in the field in the background, so they still
  // open if the connection drops later.
  useEffect(() => {
    const prefetch = () => {
      void import('@/features/dashboard/pages/HomePage');
      void import('@/features/corrective_actions/pages/CAListPage');
      void import('@/features/corrective_actions/pages/CADetailPage');
      void import('@/features/observations/pages/LeaguePage');
    };
    const idle = window.requestIdleCallback ?? ((cb: () => void) => window.setTimeout(cb, 2000));
    idle(prefetch);
  }, []);

  return (
    <div className="flex min-h-screen bg-canvas">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Desktop header */}
        <header className="hidden items-center gap-3.5 border-b border-divider bg-gps-header px-8 py-[18px] lg:flex">
          <p className="flex-1 font-heading text-[30px] font-medium leading-[1.1] text-ink">{title}</p>
          <OutboxIndicator />
          <NotificationBell />
        </header>

        {/* Mobile top bar */}
        <header className="sticky top-0 z-20 flex items-center gap-2 border-b border-divider bg-gps-header px-3 pt-[env(safe-area-inset-top)] lg:hidden">
          <BrandMark className="h-9 w-[67px]" />
          <p className="min-w-0 flex-1 truncate py-3 font-heading text-[22px] font-medium leading-tight text-ink">
            {title}
          </p>
          <OutboxIndicator />
          <NotificationBell />
        </header>

        {/* Phones use the prototype's white screen; desktop sits on the warm ground. */}
        <main className="min-w-0 flex-1 bg-paper pb-20 lg:bg-transparent lg:pb-0">
          <Suspense fallback={<p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>}>
            <Outlet />
          </Suspense>
        </main>
      </div>

      <MobileTabBar onMore={() => setMenuOpen(true)} menuOpen={menuOpen} />
      {menuOpen && <MobileMenu onClose={() => setMenuOpen(false)} />}
    </div>
  );
}

function MobileTabBar({ onMore, menuOpen }: { onMore: () => void; menuOpen: boolean }) {
  const { user } = useAuth();
  const tabClass = (active: boolean) =>
    cn(
      'flex min-h-[44px] min-w-[56px] items-center justify-center px-2 text-[11px]',
      active ? 'font-semibold text-accent-700' : 'text-neutral-600',
    );

  return (
    <nav
      aria-label="Primary"
      className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-divider bg-paper pb-safe lg:hidden"
    >
      <div className="flex w-full justify-around pb-3 pt-2.5">
        {visibleItems(MOBILE_TABS, user).map((tab) => (
          <NavLink
            key={tab.href}
            to={tab.href}
            end={tab.href === '/potential-incidents/new'}
            className={({ isActive }) => tabClass(isActive && !menuOpen)}
          >
            {tab.label}
          </NavLink>
        ))}
        <button type="button" onClick={onMore} className={tabClass(menuOpen)} aria-expanded={menuOpen}>
          More
        </button>
      </div>
    </nav>
  );
}

function MobileMenu({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
      <div className="absolute inset-0 bg-neutral-900/50" onClick={onClose} />
      <div className="absolute inset-y-0 left-0 w-[min(280px,85vw)] animate-gps-in overflow-y-auto border-r border-accent-300 bg-gps-sidebar pt-[env(safe-area-inset-top)] shadow-lg">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close menu"
          className="absolute right-2 top-2 z-10 rounded-md p-2 text-accent-900 hover:bg-white/50"
        >
          <XMarkIcon className="h-5 w-5" />
        </button>
        <SidebarContent onNavigate={onClose} />
      </div>
    </div>
  );
}

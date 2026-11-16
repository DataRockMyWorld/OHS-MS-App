import { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { ChevronDownIcon } from '@heroicons/react/24/outline';
import { cn } from '@/lib/utils';
import { useAuth } from '@/contexts/AuthContext';
import { ACCESS_PROFILE_LABELS, ROLE_LABELS } from '@/lib/permissions';
import BrandMark from './BrandMark';
import {
  NAV_GROUPS, OVERVIEW_ITEM, REFERENCE_ITEMS, activeItem, visibleGroups, type NavGroup, type NavItem,
} from './navigation';

function SidebarLink({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  return (
    <NavLink
      to={item.href}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          // Desktop matches the prototype's compact rows; the phone drawer keeps larger touch targets.
          'flex items-center justify-between rounded-md px-2.5 py-2.5 text-left text-[15px] leading-[normal] text-accent-900',
          'lg:py-[7px] lg:text-[13px]',
          'transition-colors duration-100',
          isActive ? 'bg-white/75 font-semibold' : 'hover:bg-white/40',
        )
      }
    >
      {item.label}
    </NavLink>
  );
}

const COLLAPSED_KEY = 'nav-collapsed';

function loadCollapsed(): string[] {
  try {
    const raw = localStorage.getItem(COLLAPSED_KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function NavSection({ group, open, onToggle, onNavigate }: {
  group: NavGroup; open: boolean; onToggle: () => void; onNavigate?: () => void;
}) {
  const listId = `nav-group-${group.id}`;
  return (
    // A rule above each group and an indented, left-ruled item list keep the
    // PDCA headings visibly separate from the module links beneath them.
    <div className="mt-2.5 border-t border-accent-900/10 pt-2.5">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={listId}
        className="flex w-full items-center gap-1.5 rounded-md px-2.5 py-1 text-left text-[10.5px] font-bold uppercase tracking-[0.12em] text-accent-700 hover:bg-white/40"
      >
        <span className="min-w-0 flex-1">
          {group.label}
          {group.clauses && (
            <span className="ml-1.5 font-normal normal-case tracking-normal text-accent-700/70" title="ISO 45001 clauses">
              · {group.clauses}
            </span>
          )}
        </span>
        <ChevronDownIcon className={cn('h-3.5 w-3.5 flex-none transition-transform', !open && '-rotate-90')} aria-hidden />
      </button>
      <ul id={listId} hidden={!open} className="ml-2.5 mt-1 flex flex-col gap-1 border-l border-accent-900/15 pl-1.5">
        {group.items.map((item) => (
          <li key={item.href}><SidebarLink item={item} onNavigate={onNavigate} /></li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Logo, module navigation and the signed-in user, on the prototype's blue
 * gradient. Used by the desktop sidebar and the mobile menu drawer.
 */
export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();
  const [collapsed, setCollapsed] = useState<string[]>(loadCollapsed);
  const [seenPath, setSeenPath] = useState<string | null>(null);
  const groups = visibleGroups(NAV_GROUPS, user);

  function save(next: string[]) {
    setCollapsed(next);
    try {
      localStorage.setItem(COLLAPSED_KEY, JSON.stringify(next));
    } catch {
      /* storage blocked: the choice lasts for this page only */
    }
  }
  const toggle = (id: string) =>
    save(collapsed.includes(id) ? collapsed.filter((x) => x !== id) : [...collapsed, id]);

  // On arriving at a page, open its group so the current page is never hidden.
  if (pathname !== seenPath) {
    setSeenPath(pathname);
    const current = groups.find((g) => activeItem(pathname, g.items));
    if (current && collapsed.includes(current.id)) save(collapsed.filter((x) => x !== current.id));
  }
  const accessLabel = user?.access_profile
    ? ACCESS_PROFILE_LABELS[user.access_profile]
    : user?.role && ROLE_LABELS[user.role];

  return (
    <div className="flex h-full flex-col gap-1 px-3.5 py-5">
      <div className="-mx-3.5 -mt-5 mb-2.5 flex justify-center bg-gps-sidebar-halo px-[18px] pb-4 pt-[22px]">
        <BrandMark className="h-[60px] w-[112px]" />
      </div>

      <nav aria-label="Modules" className="flex flex-col">
        <SidebarLink item={OVERVIEW_ITEM} onNavigate={onNavigate} />
        {groups.map((group) => (
          <NavSection
            key={group.id}
            group={group}
            open={!collapsed.includes(group.id)}
            onToggle={() => toggle(group.id)}
            onNavigate={onNavigate}
          />
        ))}
      </nav>

      <nav aria-label="Reference" className="mt-3 flex flex-col gap-1 border-t border-accent-300 pt-3">
        {REFERENCE_ITEMS.map((item) => (
          <SidebarLink key={item.href} item={item} onNavigate={onNavigate} />
        ))}
      </nav>

      <div className="mt-auto border-t border-accent-400 p-2.5 text-xs text-accent-900">
        <Link to="/profile" onClick={onNavigate} className="block hover:underline underline-offset-2">
          <b className="font-semibold">{user?.full_name ?? 'Signed in'}</b>
          <br />
          {user?.job_role ? `${user.job_role.name} · ${accessLabel}` : accessLabel}
        </Link>
        <button
          type="button"
          onClick={logout}
          className="mt-2 text-accent-700 underline underline-offset-2 hover:text-accent-900"
        >
          Sign out
        </button>
      </div>
    </div>
  );
}

export default function Sidebar() {
  return (
    <aside className="sticky top-0 hidden h-screen w-[232px] flex-none overflow-y-auto border-r border-accent-300 bg-gps-sidebar scrollbar-hide lg:block">
      <SidebarContent />
    </aside>
  );
}

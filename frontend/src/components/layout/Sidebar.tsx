import { Link, NavLink } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { useAuth } from '@/contexts/AuthContext';
import { ACCESS_PROFILE_LABELS, ROLE_LABELS } from '@/lib/permissions';
import BrandMark from './BrandMark';
import { NAV_ITEMS, REFERENCE_ITEMS, visibleItems, type NavItem } from './navigation';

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

/**
 * Logo, module navigation and the signed-in user, on the prototype's blue
 * gradient. Used by the desktop sidebar and the mobile menu drawer.
 */
export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const accessLabel = user?.access_profile
    ? ACCESS_PROFILE_LABELS[user.access_profile]
    : user?.role && ROLE_LABELS[user.role];

  return (
    <div className="flex h-full flex-col gap-1 px-3.5 py-5">
      <div className="-mx-3.5 -mt-5 mb-2.5 flex justify-center bg-gps-sidebar-halo px-[18px] pb-4 pt-[22px]">
        <BrandMark className="h-[60px] w-[112px]" />
      </div>

      <nav aria-label="Modules" className="flex flex-col gap-1">
        {visibleItems(NAV_ITEMS, user).map((item) => (
          <SidebarLink key={item.href} item={item} onNavigate={onNavigate} />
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

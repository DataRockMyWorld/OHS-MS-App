import { hasMinRole } from '@/lib/permissions';

export interface NavItem {
  label: string;
  href: string;
  /** Mirrors the <RequireRole> guard on the route in router.tsx. */
  minRole?: string;
}

/**
 * Sidebar / mobile menu, in the GPS prototype's order. Only modules with a
 * working route are listed; prototype modules that don't exist yet (potential
 * incidents, training, PPE, documents, monthly reports) are added here when
 * their routes ship, never as placeholders.
 */
export const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', href: '/dashboard' },
  { label: 'Incidents', href: '/incidents' },
  { label: 'Investigations', href: '/investigations' },
  { label: 'Actions', href: '/corrective-actions' },
  { label: 'Planning', href: '/context', minRole: 'supervisor' },
  { label: 'Objectives', href: '/objectives' },
  { label: 'HIRA', href: '/risk-assessments', minRole: 'supervisor' },
  { label: 'Legal & other requirements', href: '/legal', minRole: 'supervisor' },
  { label: 'Audits', href: '/audits', minRole: 'supervisor' },
  { label: 'Reports', href: '/reports', minRole: 'supervisor' },
  { label: 'Team', href: '/team', minRole: 'supervisor' },
];

export const REFERENCE_ITEMS: NavItem[] = [
  { label: 'ISO 45001 reference', href: '/standard' },
];

/** Bottom tab bar on phones. "More" (the full menu) is appended by the shell. */
export const MOBILE_TABS: NavItem[] = [
  { label: 'Home', href: '/dashboard' },
  { label: 'Report', href: '/incidents/new' },
  { label: 'Actions', href: '/corrective-actions' },
];

const OTHER_TITLES: Record<string, string> = {
  '/profile': 'Profile',
  '/incidents/new': 'Report incident',
};

export function visibleItems(items: NavItem[], role: string | undefined): NavItem[] {
  return items.filter((item) => !item.minRole || hasMinRole(role, item.minRole));
}

/** The nav item a path belongs to: the longest href that prefixes it. */
export function activeItem(pathname: string, items: NavItem[]): NavItem | undefined {
  return items
    .filter((item) => pathname === item.href || pathname.startsWith(`${item.href}/`))
    .sort((a, b) => b.href.length - a.href.length)[0];
}

export function pageTitle(pathname: string): string {
  if (OTHER_TITLES[pathname]) return OTHER_TITLES[pathname];
  return activeItem(pathname, [...NAV_ITEMS, ...REFERENCE_ITEMS])?.label ?? 'GPS OHS';
}

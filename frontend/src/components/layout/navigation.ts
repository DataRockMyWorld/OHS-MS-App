import { hasCapability, type Capability } from '@/lib/permissions';

export interface NavItem {
  label: string;
  href: string;
  /** Mirrors the <RequireCapability> guard on the route in router.tsx. */
  capability?: Capability;
}

/**
 * Sidebar / mobile menu, in the GPS prototype's order. Only modules with a
 * working route are listed; prototype modules that don't exist yet (potential
 * incidents, training, PPE, monthly reports) are added here when
 * their routes ship, never as placeholders.
 */
export const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', href: '/dashboard' },
  { label: 'Potential incidents', href: '/potential-incidents', capability: 'incidents.report' },
  { label: 'Issues', href: '/issues', capability: 'records.view_all' },
  { label: 'Incidents', href: '/incidents' },
  { label: 'Investigations', href: '/investigations' },
  { label: 'Actions', href: '/corrective-actions' },
  { label: 'Planning', href: '/context', capability: 'registers.view' },
  { label: 'Objectives', href: '/objectives', capability: 'registers.view' },
  { label: 'HIRA', href: '/risk-assessments', capability: 'registers.view' },
  { label: 'Legal & other requirements', href: '/legal', capability: 'registers.view' },
  { label: 'Audits', href: '/audits', capability: 'registers.view' },
  { label: 'Documents', href: '/documents' },
  { label: 'Reports', href: '/reports', capability: 'reports.view' },
  { label: 'Team', href: '/team', capability: 'team.view' },
  { label: 'PI league', href: '/pi-league' },
];

export const REFERENCE_ITEMS: NavItem[] = [
  { label: 'ISO 45001 reference', href: '/standard' },
];

/** Bottom tab bar on phones. "More" (the full menu) is appended by the shell. */
export const MOBILE_TABS: NavItem[] = [
  { label: 'Home', href: '/dashboard' },
  { label: 'Report', href: '/potential-incidents/new', capability: 'incidents.report' },
  { label: 'Actions', href: '/corrective-actions' },
];

const OTHER_TITLES: Record<string, string> = {
  '/profile': 'Profile',
  '/incidents/new': 'Report incident',
  '/potential-incidents/new': 'Report a PI',
  '/pi-targets': 'PI targets',
  '/documents/new': 'Register document',
};

export function visibleItems(items: NavItem[], user: { capabilities?: string[] } | null | undefined): NavItem[] {
  return items.filter((item) => !item.capability || hasCapability(user, item.capability));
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

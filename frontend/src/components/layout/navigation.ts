import { hasCapability, type Capability } from '@/lib/permissions';

export interface NavItem {
  label: string;
  href: string;
  /** Mirrors the <RequireCapability> guard on the route in router.tsx. */
  capability?: Capability;
}

export interface NavGroup {
  id: string;
  label: string;
  /** ISO 45001 clauses the group mainly serves; shown as a hint for auditors. */
  clauses?: string;
  items: NavItem[];
}

/**
 * Sidebar / mobile menu. Grouped by the work people do, in Plan–Do–Check–Act
 * order, with ISO 45001 clauses as a secondary hint (connected work, such as
 * PI → issue → action, stays in one group). Only modules with a working route
 * are listed; new modules (PPE) join a group when
 * their routes ship, never as placeholders.
 */
export const OVERVIEW_ITEM: NavItem = { label: 'Overview', href: '/dashboard' };

export const NAV_GROUPS: NavGroup[] = [
  {
    id: 'respond',
    label: 'Report & respond',
    clauses: '8, 10',
    items: [
      { label: 'Potential incidents', href: '/potential-incidents', capability: 'incidents.report' },
      { label: 'Issues', href: '/issues', capability: 'records.view_all' },
      { label: 'Incidents', href: '/incidents' },
      { label: 'Investigations', href: '/investigations' },
      { label: 'Actions', href: '/corrective-actions' },
    ],
  },
  {
    id: 'plan',
    label: 'Plan',
    clauses: '4–6',
    items: [
      { label: 'Context & interested parties', href: '/context', capability: 'registers.view' },
      { label: 'Risks & opportunities', href: '/context/risks', capability: 'registers.view' },
      { label: 'HIRA', href: '/risk-assessments', capability: 'registers.view' },
      { label: 'Legal & other requirements', href: '/legal', capability: 'registers.view' },
      { label: 'Objectives', href: '/objectives', capability: 'registers.view' },
    ],
  },
  {
    id: 'support',
    label: 'Support',
    clauses: '7',
    items: [
      { label: 'Documents', href: '/documents' },
      { label: 'Training & competence', href: '/training' },
      { label: 'Team', href: '/team', capability: 'team.view' },
    ],
  },
  {
    id: 'check',
    label: 'Check & improve',
    clauses: '9–10',
    items: [
      { label: 'Audits', href: '/audits', capability: 'registers.view' },
      { label: 'Monthly reports', href: '/monthly-reports', capability: 'reports.view' },
      { label: 'Safety analytics', href: '/reports', capability: 'reports.view' },
      { label: 'PI league', href: '/pi-league' },
    ],
  },
];

/** Every module, flat (page titles, active item, the ISO reference's module links). */
export const NAV_ITEMS: NavItem[] = [OVERVIEW_ITEM, ...NAV_GROUPS.flatMap((g) => g.items)];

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
  '/training/me': 'My training',
};

/** Groups with only the items the member can open; empty groups are dropped. */
export function visibleGroups(groups: NavGroup[], user: { capabilities?: string[] } | null | undefined): NavGroup[] {
  return groups
    .map((group) => ({ ...group, items: visibleItems(group.items, user) }))
    .filter((group) => group.items.length > 0);
}

/**
 * Whether a module linked from elsewhere (e.g. the ISO reference) can be
 * opened by this member, exists but is restricted, or isn't built yet.
 */
export function moduleStatus(href: string, user: { capabilities?: string[] } | null | undefined): 'open' | 'restricted' | 'planned' {
  const item = NAV_ITEMS.find((i) => i.href === href);
  if (!item) return 'planned';
  return !item.capability || hasCapability(user, item.capability) ? 'open' : 'restricted';
}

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

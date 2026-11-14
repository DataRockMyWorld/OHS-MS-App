/**
 * Application permissions — mirror of backend/apps/accounts/capabilities.py.
 *
 * The backend sends each member's effective capabilities (profile defaults +
 * explicit grants, implications expanded) on /auth/me/. The UI only hides what
 * the backend would refuse; the backend is the enforcement point.
 */

export const CAPABILITIES = {
  report: 'incidents.report',
  recordsViewAll: 'records.view_all',
  investigationsContribute: 'investigations.contribute',
  actionsRaise: 'actions.raise',
  registersView: 'registers.view',
  dashboardView: 'dashboard.view',
  reportsView: 'reports.view',
  teamView: 'team.view',
  documentsMaintain: 'documents.maintain',
  trainingMaintain: 'training.maintain',
  ohsManage: 'ohs.manage',
  orgAdminister: 'org.administer',
} as const;

export type Capability = (typeof CAPABILITIES)[keyof typeof CAPABILITIES];

export const CAPABILITY_LABELS: Record<Capability, string> = {
  'incidents.report': 'Report incidents',
  'records.view_all': 'View all incidents, investigations and actions',
  'investigations.contribute': 'Open and work on investigations',
  'actions.raise': 'Raise corrective actions',
  'registers.view': 'View planning registers, HIRA, legal and audits',
  'dashboard.view': 'View organization dashboards',
  'reports.view': 'View reports',
  'team.view': 'View the team directory',
  'documents.maintain': 'Maintain the document register and distribution',
  'training.maintain': 'Keep training, assessment and authorization records',
  'ohs.manage': 'Manage OHS (HSE Manager)',
  'org.administer': 'Administer members and access',
};

export type AccessProfile = 'hse_manager' | 'staff' | 'management_observer';

export const ACCESS_PROFILE_LABELS: Record<AccessProfile, string> = {
  hse_manager: 'HSE Manager',
  staff: 'Staff',
  management_observer: 'Management Observer',
};

/** Defaults per profile, before implications — mirrors PROFILE_CAPABILITIES. */
export const PROFILE_CAPABILITIES: Record<AccessProfile, Capability[]> = {
  hse_manager: ['ohs.manage'],
  staff: ['incidents.report'],
  management_observer: ['incidents.report', 'dashboard.view', 'reports.view'],
};

/** ohs.manage implies everything except org.administer — mirrors IMPLIED. */
export const OHS_MANAGE_IMPLIES: Capability[] = [
  'incidents.report', 'records.view_all', 'investigations.contribute', 'actions.raise',
  'registers.view', 'dashboard.view', 'reports.view', 'team.view', 'documents.maintain', 'training.maintain',
];

export function profileCapabilities(profile: AccessProfile | '' | undefined): Set<Capability> {
  const base = profile ? PROFILE_CAPABILITIES[profile] : [];
  const caps = new Set<Capability>(base);
  if (caps.has('ohs.manage')) OHS_MANAGE_IMPLIES.forEach((c) => caps.add(c));
  return caps;
}

interface HasCapabilities {
  capabilities?: string[];
}

export function hasCapability(user: HasCapabilities | null | undefined, capability: Capability): boolean {
  return Boolean(user?.capabilities?.includes(capability));
}

/** Legacy role labels, still shown where only `role` is available (e.g. user stubs). */
export const ROLE_LABELS: Record<string, string> = {
  employee:    'Employee',
  auditor:     'Auditor',
  supervisor:  'Supervisor',
  hse_manager: 'HSE Manager',
  org_admin:   'Organization Admin',
  super_admin: 'Super Admin',
};

// Named capability checks — use these in components
export const can = {
  /** Triage, assign and transition incidents */
  manageIncidents:      (u?: HasCapabilities | null) => hasCapability(u, 'ohs.manage'),
  /** Open investigations and work on those you lead */
  manageInvestigations: (u?: HasCapabilities | null) => hasCapability(u, 'investigations.contribute'),
  /** Raise corrective actions */
  manageCAs:            (u?: HasCapabilities | null) => hasCapability(u, 'actions.raise'),
  /** View the context register */
  viewContext:          (u?: HasCapabilities | null) => hasCapability(u, 'registers.view'),
  /** Create/edit context issues, R&Os, parties and the scope */
  manageContext:        (u?: HasCapabilities | null) => hasCapability(u, 'ohs.manage'),
  /** Log KPI measurements */
  logMeasurements:      (u?: HasCapabilities | null) => hasCapability(u, 'ohs.manage'),
  /** Create/edit objectives */
  manageObjectives:     (u?: HasCapabilities | null) => hasCapability(u, 'ohs.manage'),
  /** Register documents, prepare drafts, record distribution and reviews (HSE Officer) */
  maintainDocuments:    (u?: HasCapabilities | null) => hasCapability(u, 'documents.maintain'),
  /** See the whole document register, not only documents in effect */
  viewDocumentRegister: (u?: HasCapabilities | null) =>
    hasCapability(u, 'registers.view') || hasCapability(u, 'documents.maintain'),
  /** Record training, assessments, authorizations and sessions (HR / senior technicians) */
  maintainTraining:     (u?: HasCapabilities | null) => hasCapability(u, 'training.maintain'),
  /** See the whole training matrix, not only your own record */
  viewTrainingMatrix:   (u?: HasCapabilities | null) =>
    hasCapability(u, 'team.view') || hasCapability(u, 'training.maintain'),
  /** Invite and edit members, grant access */
  administerMembers:    (u?: HasCapabilities | null) => hasCapability(u, 'org.administer'),
};

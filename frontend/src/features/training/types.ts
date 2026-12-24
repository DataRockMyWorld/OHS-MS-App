export type CompetenceState = 'not_assessed' | 'gap' | 'supervised' | 'verified';
export type CellStatus = 'not_required' | 'not_applicable' | 'conditional' | 'not_assessed' | 'gap' | 'expired' | 'closed';
export type Level = 'M' | 'C' | 'A';
export type Category = 'general' | 'operational' | 'technical' | 'management' | 'reserved';
export type SessionStatus = 'not_scheduled' | 'planned' | 'in_progress' | 'held' | 'deferred' | 'cancelled';
export type LoginState = 'none' | 'invited' | 'active' | 'deactivated';

export const LEVEL_LABELS: Record<Level, string> = { M: 'Mandatory', C: 'Conditional', A: 'Awareness' };
export const CATEGORY_LABELS: Record<Category, string> = {
  general: 'General', operational: 'Operational', technical: 'Technical', management: 'Management', reserved: 'Reserved',
};
export const COMPETENCE_LABELS: Record<CompetenceState, string> = {
  not_assessed: 'Not assessed',
  gap: 'Gap identified',
  supervised: 'Development under supervision (stays a Gap)',
  verified: 'Competence verified (Closed)',
};
export const METHOD_LABELS: Record<string, string> = {
  written: 'Written or oral questions',
  practical: 'Practical demonstration',
  observation: 'Workplace observation',
  recognition: 'Existing qualification or evidence recognised',
};
export const SESSION_STATUS_LABELS: Record<SessionStatus, string> = {
  not_scheduled: 'Not scheduled', planned: 'Planned', in_progress: 'In progress', held: 'Completed',
  deferred: 'Deferred', cancelled: 'Cancelled',
};
export const LOGIN_LABELS: Record<LoginState, string> = { none: '—', invited: 'Invited', active: 'Active', deactivated: 'Deactivated' };

export interface RequirementStub {
  id: string;
  code: string;
  name: string;
  category: Category;
  category_display: string;
  critical: boolean;
  validity_months: number | null;
  in_programme: boolean;
}

export interface Requirement extends RequirementStub {
  criteria: string;
  basis: string;
  is_active: boolean;
  /** job role id → level; roles left out are N/A. */
  levels: Record<string, Level>;
}

export interface EmployeeStub {
  id: string;
  employee_id: string;
  name: string;
  job_role: string | null;
  job_role_name: string;
}

export interface Employee extends EmployeeStub {
  previous_role: string;
  roster_status: 'active' | 'inactive';
  roster_status_display: string;
  duties_location: string;
  email: string;
  login: LoginState;
  invited_at: string | null;
  invited_by: string | null;
  gaps: number | null;
}

export interface Cell {
  status: CellStatus;
  level: Level | null;
  competence: CompetenceState | null;
  compliant: boolean | null;
  expiring: boolean;
  evidence_needed: boolean;
  valid_until: string | null;
  completed_on: string | null;
  assessed_on: string | null;
  restrictions: string;
  reason: string;
}

/** A matrix cell as the matrix endpoint sends it. */
export interface CompactCell { s: CellStatus; l: Level | null; e: boolean; n: boolean }

export interface Matrix {
  requirements: RequirementStub[];
  employees: EmployeeStub[];
  cells: Record<string, Record<string, CompactCell>>;
}

export interface Summary {
  employees: number;
  gaps: number;
  critical_gaps: number;
  expired: number;
  closed: number;
  not_applicable: number;
  not_assessed: number;
  conditional: number;
  evidence_needed: number;
  expiring: number;
  assessments_pending: number;
  sessions_overdue: number;
  evaluations_due: number;
  authorizations_hold: number;
}

export interface Overview {
  summary: Summary;
  counts: { employees: number; competencies: number; plan: number; authorizations: number };
  year: number;
  control: import('@/features/context/types').RegisterControl;
}

export interface Authorization {
  id: string;
  employee: EmployeeStub;
  task: { id: string; code: string; task: string; technical_criteria?: string; critical_criteria?: string };
  scope: string;
  assessment_ref: string;
  assessment_date: string | null;
  assessor: string;
  rating: '' | '0' | '1' | '2' | '3' | 'NA' | 'NE';
  critical_result: '' | 'Passed' | 'Failed' | 'Pending' | 'N/A';
  hse_verification: '' | 'Passed' | 'Failed' | 'Pending';
  hse_reviewer: string;
  hse_date: string | null;
  decision: 'Authorized' | 'Supervised only' | 'Restricted' | 'Pending';
  approver: string;
  authorization_date: string | null;
  authorization_ref: string;
  reassessment_due: string | null;
  annual_review_due: string | null;
  credential_expiry: string | null;
  evidence_ref: string;
  has_file: boolean;
  file_name: string;
  restrictions: string;
  is_superseded: boolean;
  status: AuthorizationStatus;
  editable: boolean;
  missing: string[];
  events?: { id: string; kind: string; summary: string; actor: string; created_at: string }[];
}

export type AuthorizationStatus = 'Authorized' | 'Supervised only' | 'Restricted' | 'Hold / verify' | 'Review overdue'
  | 'Pending' | 'Superseded';

export interface Task { id: string; code: string; task: string; technical_criteria: string; critical_criteria: string }

export interface Profile {
  employee: Employee | null;
  requirements: { requirement: RequirementStub; cell: Cell; action_due: string | null; gap_action: string }[];
  authorizations: Authorization[];
}

export interface RecordEvent {
  id: string;
  kind: string;
  kind_display: string;
  summary: string;
  file_name: string;
  has_file: boolean;
  actor: string;
  created_at: string;
}

export interface CompetenceRecord {
  completed_on: string | null;
  provider: string;
  evidence_reference: string;
  completion_session: string | null;
  valid_until: string | null;
  competence_state: CompetenceState;
  competence_state_display: string;
  assessed_on: string | null;
  assessor_name: string;
  assessment_method: string;
  assessment_method_display: string;
  assessment_notes: string;
  gap_action: string;
  action_owner: string;
  action_due: string | null;
  restrictions: string;
  source: string;
  workbook_ref: string;
  updated_by: string | null;
  updated_at: string;
  events: RecordEvent[];
}

export interface RecordDetail {
  employee: EmployeeStub;
  requirement: RequirementStub & { criteria: string; basis: string };
  cell: Cell;
  override: { applies: 'applies' | 'not_applicable'; reason: string } | null;
  record: CompetenceRecord | null;
}

export interface SessionSummary {
  id: string;
  reference_number: string;
  title: string;
  plan_ref: string;
  programme_year: number | null;
  planned_date: string | null;
  date_is_month: boolean;
  actual_date: string | null;
  status: SessionStatus;
  status_display: string;
  target_group: string;
  baseline_gaps: number | null;
  budget: string | null;
  evidence: string;
  requirements: RequirementStub[];
  invited: number | null;
  attended: number | null;
  attendance_by_count: boolean;
  effectiveness: 'pending' | 'effective' | 'not_effective';
  effectiveness_display: string;
  follow_up_date: string | null;
  trainer_name: string;
}

export interface SessionDetail extends SessionSummary {
  intended_outcome: string;
  location: string;
  method: string;
  trainer_competence: string;
  effectiveness_note: string;
  evaluated_on: string | null;
  cancel_reason: string;
  created_by: string;
  attendees: { employee: EmployeeStub; attendance: 'invited' | 'attended' | 'absent'; note: string }[];
}

export interface ImportResult {
  applied: boolean;
  file_name: string;
  parts: { key: string; label: string; new: number; changed: number; unchanged: number }[];
  changes: { part: string; ref: string; outcome: 'new' | 'changed'; detail: string }[];
  messages: string[];
  total_changes: number;
}

export interface InviteResult { invite_link: string; email_sent: boolean }

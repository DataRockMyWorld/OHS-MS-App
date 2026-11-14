export type RequirementKind = 'induction' | 'awareness' | 'course' | 'practical' | 'licence';
export type CompetenceState = 'not_assessed' | 'gap' | 'supervised' | 'verified';
export type CellStatus = 'not_required' | 'not_applicable' | 'not_done' | 'expired' | 'current';

export const KIND_LABELS: Record<RequirementKind, string> = {
  induction: 'Induction',
  awareness: 'Awareness',
  course: 'Training course',
  practical: 'Practical task competence',
  licence: 'Licence or certificate',
};

export const COMPETENCE_LABELS: Record<CompetenceState, string> = {
  not_assessed: 'Not assessed',
  gap: 'Gap identified',
  supervised: 'Development under supervision',
  verified: 'Competence verified',
};

export const METHOD_LABELS: Record<string, string> = {
  written: 'Written or oral questions',
  practical: 'Practical demonstration',
  observation: 'Workplace observation',
  recognition: 'Existing qualification or evidence recognised',
};

export interface Person { id: string; full_name: string }

export interface RequirementStub {
  id: string;
  name: string;
  kind: RequirementKind;
  kind_display: string;
  requires_assessment: boolean;
  requires_authorization: boolean;
  critical: boolean;
  validity_months: number | null;
}

export interface Requirement extends RequirementStub {
  criteria: string;
  source: string;
  job_roles: string[];
  is_active: boolean;
}

export interface Cell {
  status: CellStatus;
  competence: CompetenceState | null;
  authorization: 'authorized' | 'not_authorized' | null;
  compliant: boolean | null;
  expiring: boolean;
  valid_until: string | null;
  completed_on: string | null;
  restrictions: string;
  reason: string;
}

export interface Matrix {
  job_role: { id: string; name: string };
  requirements: RequirementStub[];
  workers: Person[];
  cells: Record<string, Record<string, Cell>>;
}

export interface WorkerProfile {
  worker: Person;
  job_role: string | null;
  requirements: { requirement: RequirementStub; cell: Cell; authorization_scope: string; action_due: string | null }[];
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
  evidence_reference: string;
  completion_session: string | null;
  valid_until: string | null;
  competence_state: CompetenceState;
  competence_state_display: string;
  assessed_on: string | null;
  assessor_name: string;
  assessment_method: string;
  assessment_notes: string;
  gap_action: string;
  action_owner: string;
  action_due: string | null;
  restrictions: string;
  authorized_on: string | null;
  authorized_by_name: string;
  authorization_scope: string;
  updated_by: string | null;
  updated_at: string;
  events: RecordEvent[];
}

export interface RecordDetail {
  worker: Person;
  requirement: RequirementStub & { criteria: string; source: string };
  cell: Cell;
  override: { applies: 'applies' | 'not_applicable'; reason: string } | null;
  record: CompetenceRecord | null;
}

export interface Attention {
  gaps: number;
  critical_gaps: number;
  expired: number;
  expiring: number;
  assessments_pending: number;
  sessions_overdue: number;
  evaluations_due: number;
}

export interface SessionSummary {
  id: string;
  reference_number: string;
  title: string;
  planned_date: string;
  actual_date: string | null;
  status: 'planned' | 'held' | 'cancelled';
  status_display: string;
  requirements: RequirementStub[];
  invited: number;
  attended: number;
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
  attendees: { user: Person; attendance: 'invited' | 'attended' | 'absent'; note: string }[];
}

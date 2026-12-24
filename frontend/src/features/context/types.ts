/** Context (GPS-HSP-400) and risks & opportunities (GPS-HSP-610) — mirrors apps/context. */

export type Scope = 'internal' | 'external';
export type Swot = 'strength' | 'weakness' | 'opportunity' | 'threat';
export type EntryStatus = 'open' | 'closed' | 'na';
export type EngagementPriority = 'manage_closely' | 'keep_satisfied' | 'keep_informed' | 'monitor';
export type OpportunityPriority = 'high' | 'medium' | 'low';
export type OpportunityDecision = 'pursue' | 'defer' | 'decline';
export type Effectiveness = 'effective' | 'partially_effective' | 'not_effective';
export type ContextRegister = 'issues' | 'parties' | 'risks';
/** Registers that import and export as Excel (the context registers, HIRA, legal register and objectives). */
export type Register = ContextRegister | 'hira' | 'legal' | 'objectives';

export interface Ref { id: string; name: string }
export interface Person { id: string; full_name: string }

interface Common {
  id: string;
  ref: string;
  owner: Person | null;
  monitoring_method: string;
  review_due: string | null;
  /** HSP-400 details still to be completed. */
  missing: string[];
  updated_at: string;
  updated_by: string | null;
}

interface Responsibility {
  lead_department: Ref | null;
  supporting_departments: Ref[];
  responsibility_note: string;
}

export interface Issue extends Common, Responsibility {
  scope: Scope;
  swot: Swot | '';
  swot_display: string;
  recorded_on: string | null;
  description: string;
  effect_on_ohsms: string;
  action: string;
  expected_result: string;
  status: EntryStatus;
  status_display: string;
  source_evidence: string;
  affected_process: string;
}

export interface Party extends Common {
  scope: Scope;
  name: string;
  needs_expectations: string;
  related_issues: string;
  risk_or_opportunity: string;
  legal_requirements: string;
  legal_verified: boolean;
  other_requirements: string;
  priority: EngagementPriority | '';
  priority_display: string;
  source: string;
  applicability: string;
  disposition: string;
}

export interface Rating {
  probability: number;
  effect: number;
  score: number;
  band: string;
  label: string;
  tone: 'low' | 'medium' | 'high' | string;
}

export interface QuarterReview {
  year: number;
  quarter: number;
  rating: Effectiveness;
  rating_display: string;
  evidence: string;
  reviewed_on: string | null;
  reviewed_by: string;
}

export interface Risk extends Common, Responsibility {
  title: string;
  type: 'risk' | 'opportunity';
  source: { kind: 'issue' | 'party'; id: string; ref: string; label: string; scope: Scope } | null;
  risk: string;
  probability: number | null;
  effect: number | null;
  rating: Rating | null;
  risk_actions: string;
  predicted_probability: number | null;
  predicted_effect: number | null;
  predicted: Rating | null;
  residual: Rating | null;
  residual_assessed_on: string | null;
  residual_basis: string;
  residual_assessed_by: string | null;
  opportunity: string;
  opportunity_actions: string;
  opportunity_priority: OpportunityPriority | '';
  opportunity_decision: OpportunityDecision | '';
  decision_reason: string;
  last_reviewed: string | null;
  comments: string;
  performance_criteria: string;
  expected_results: string;
  evidence_reference: string;
  ineffectiveness_action: string;
  status: EntryStatus;
  status_display: string;
  quarters: QuarterReview[];
  latest_quarter: QuarterReview | null;
}

export interface HistoryEvent {
  id: string;
  kind: string;
  kind_display: string;
  changes: Record<string, [unknown, unknown]>;
  note: string;
  actor: string;
  created_at: string;
  import_file: string | null;
}

export type WithHistory<T> = T & {
  history: HistoryEvent[];
  risk_entry?: { id: string; ref: string } | null;
  actions?: { id: string; reference_number: string; title: string; status: string; status_display: string; target_date: string | null }[];
};

export interface Band { code: string; label: string; tone: string; guidance: string }
export interface MatrixData {
  bands: Band[];
  cells: { probability: number; effect: number; band: string }[];
}

export interface ContextReview {
  id: string;
  held_on: string;
  participants: string;
  worker_input: string;
  outcomes: string;
  climate_relevant: boolean | null;
  climate_reasons: string;
  climate_evidence: string;
  next_review_due: string | null;
  recorded_by: string;
  created_at: string;
}

export interface ScopeStatement {
  scope_statement: string;
  boundaries_and_applicability: string;
  activities_products_services: string;
  exclusions: string;
  approved_on: string | null;
  approved_by_name: string;
  approval_reference: string;
  updated_at?: string;
  updated_by?: string | null;
}

/** Registers with document control from their cover page (GPS-HSF-410/420/610/612). */
export type ControlledRegister = ContextRegister | 'hira' | 'training';

/** Document control of a register, from its cover page. */
export interface RegisterControl {
  register: ControlledRegister;
  recorded: boolean;
  document_number: string;
  revision: string;
  revision_date?: string | null;
  revision_reason?: string;
  status: 'draft' | 'approved';
  status_display: string;
  prepared_by?: string;
  prepared_function?: string;
  checked_by?: string;
  checked_function?: string;
  approved_by_name?: string;
  approver_function?: string;
  approved_on?: string | null;
  approval_note?: string;
  revisions?: { rev: string; reason: string; date: string; prepared: string; checked: string; approved: string }[];
  updated_at?: string;
  updated_by?: string | null;
}

export interface Summary {
  issues: number;
  parties: number;
  risks: number;
  open_risks: number;
  attention: {
    reviews_due: number;
    reviews_overdue: number;
    incomplete: number;
    quarter_reviews_due: number;
    quarter: string;
    context_review_due: boolean;
    context_review_next: string | null;
  };
  last_review: ContextReview | null;
  controls: Record<ControlledRegister, RegisterControl>;
}

export interface ImportRow {
  sheet: string;
  row: number;
  ref: string;
  file_ref: string;
  title: string;
  status: 'new' | 'changed' | 'unchanged' | 'error';
  changes: { field: string; label: string; before: unknown; after: unknown }[];
  messages: string[];
}

export interface ImportPlan {
  year: number;
  sheets: string[];
  create_departments: boolean;
  meta?: Record<string, unknown>;
  rows: ImportRow[];
  counts: Record<'new' | 'changed' | 'unchanged' | 'error', number>;
  unmatched_departments: string[];
  departments_added: string[];
  sources_added: string[];
  not_in_file: string[];
  /** The cover page: document control (context registers only). */
  control?: ImportRow | null;
  /** HIRA: the VALIDATION ACTIONS sheet. */
  validation?: ImportRow[];
}

export interface ImportBatch {
  id: string;
  register: Register;
  register_display: string;
  file_name: string;
  document_number: string;
  revision: string;
  status: 'previewed' | 'applied' | 'discarded';
  preview: ImportPlan;
  result: ImportPlan | null;
  uploaded_by: string;
  created_at: string;
  applied_at: string | null;
  applied_by: string | null;
}

export const SWOT_LABELS: Record<Swot, string> = {
  strength: 'Strength', weakness: 'Weakness', opportunity: 'Opportunity', threat: 'Threat',
};
export const STATUS_LABELS: Record<EntryStatus, string> = { open: 'Open', closed: 'Closed', na: 'NA' };
export const PRIORITY_LABELS: Record<EngagementPriority, string> = {
  manage_closely: 'Manage closely', keep_satisfied: 'Keep satisfied', keep_informed: 'Keep informed', monitor: 'Monitor',
};
export const OPP_PRIORITY_LABELS: Record<OpportunityPriority, string> = { high: 'High', medium: 'Medium', low: 'Low' };
export const DECISION_LABELS: Record<OpportunityDecision, string> = { pursue: 'Pursue', defer: 'Defer', decline: 'Decline' };
export const EFFECTIVENESS_LABELS: Record<Effectiveness, string> = {
  effective: 'Effective', partially_effective: 'Partially effective', not_effective: 'Not effective',
};
export const REGISTER_LABELS: Record<Register, { title: string; number: string }> = {
  issues: { title: 'Internal & external issues', number: 'GPS-HSF-410-001' },
  parties: { title: 'Interested parties', number: 'GPS-HSF-420-001' },
  risks: { title: 'Risks & opportunities', number: 'GPS-HSF-610-001' },
  hira: { title: 'HIRA (hazard identification and risk assessment)', number: 'GPS HIRA' },
  legal: { title: 'Legal and other requirements', number: 'GPS-HSF-615-01' },
  objectives: { title: 'Objectives, targets and programmes', number: 'GPS-HSF-620' },
};
export const PROBABILITY_LABELS = ['', 'Rare', 'Unlikely', 'Possible', 'Likely', 'Almost certain'];
export const EFFECT_LABELS = ['', 'Insignificant', 'Minor', 'Moderate', 'Major', 'Catastrophic'];

/** Legal and other requirements (GPS-HSP-613) — mirrors apps/legal. */
import type { HistoryEvent, Person } from '@/features/context/types';

export type Kind = 'legal' | 'other';
export type Applicability = 'to_validate' | 'direct' | 'conditional' | 'contractual' | 'not_applicable';
export type Status = 'not_assessed' | 'compliant' | 'partially_compliant' | 'non_compliant' | 'not_applicable';
export type Priority = 'to_prioritise' | 'critical' | 'high' | 'medium' | 'low';
export type Alert = 'not_assessed' | 'date_missing' | 'expired' | 'due_30' | 'due_60' | 'current';

export interface SourceBrief { id: string; code: string; title: string; citation: string }

export interface Source extends SourceBrief {
  topic: string;
  status: string;
  note: string;
  legacy_location: string;
  url: string;
  verification: string;
  checked_on: string | null;
  position: number;
  superseded_by: SourceBrief | null;
  superseded: boolean;
  requirements: number | null;
  updated_at: string;
}

export interface Requirement {
  id: string;
  ref: string;
  kind: Kind;
  position: number;
  source: SourceBrief | null;
  party: string;
  source_type: string;
  theme: string;
  clause: string;
  requirement: string;
  trigger: string;
  sites: string;
  accountable: string;
  supporting: string;
  proposed_applicability: Applicability | '';
  proposed_applicability_display: string;
  applicability: Applicability;
  applicability_display: string;
  applicability_reason: string;
  required_evidence: string;
  cadence: string;
  regulator: string;
  document_version: string;
  priority: Priority;
  priority_display: string;
  caution: string;
  source_url: string;
  action_refs: string;
  status: Status;
  status_display: string;
  last_assessed: string | null;
  evidence_reference: string;
  evidence_verified_by: string;
  owner: Person | null;
  monitoring_method: string;
  review_due: string | null;
  missing: string[];
  updated_at: string;
  updated_by: string | null;
}

export interface Evaluation {
  id: string;
  number: string;
  status: Status;
  status_display: string;
  evaluated_on: string;
  evaluator: string;
  recorded_by: string;
  from_import: boolean;
  evidence_examined: string;
  coverage: string;
  finding: string;
  improvement: string;
  evidence_reference: string;
  next_review: string | null;
  created_at: string;
}

export interface Renewal {
  id: string;
  ref: string;
  position: number;
  requirement: { id: string; ref: string } | null;
  document_type: string;
  holder: string;
  asset: string;
  required: string;
  number: string;
  issue_date: string | null;
  expiry_date: string | null;
  internal_review_by: string | null;
  accountable: string;
  evidence_location: string;
  action_refs: string;
  notes: string;
  alert: Alert;
  alert_display: string;
  days_to_expiry: number | null;
  updated_at: string;
}

export interface Decision {
  id: string;
  ref: string;
  position: number;
  requirement_refs: string;
  requirements: { id: string; ref: string }[];
  question: string;
  evidence_required: string;
  proposed: string;
  outcome: string;
  reviewer: string;
  decided_on: string | null;
  reference: string;
  follow_up: string;
  updated_at: string;
}

export interface RequirementDetail extends Requirement {
  source_detail: Source | null;
  evaluations: Evaluation[];
  renewals: Renewal[];
  decisions: Decision[];
  history: HistoryEvent[];
  actions: { id: string; reference_number: string; title: string; status: string; status_display: string;
    target_date: string | null; source_reference: string }[];
}

export interface LegalReview {
  id: string;
  kind: 'quarterly' | 'evaluation';
  kind_display: string;
  held_on: string;
  participants: string;
  changes_found: string;
  outcome: string;
  next_due: string;
  recorded_by: string;
  created_at: string;
}

export interface LegalSummary {
  attention: {
    requirements: number; legal: number; other: number; compliant: number; not_assessed: number; to_validate: number;
    gaps: number; evaluations_due: number; renewals_expired: number; renewals_due: number;
    renewals_date_missing: number; open_actions: number; quarterly_due: boolean; quarterly_next: string | null;
    evaluation_due: boolean; evaluation_next: string | null;
  };
  by_status: Record<Status, number>;
  by_applicability: Record<Applicability, number>;
  by_priority: Record<Priority, number>;
  renewals: Record<Alert, number>;
  last_reviews: Record<'quarterly' | 'evaluation', LegalReview | null>;
  ai_enabled: boolean;
}

export interface Suggestion {
  action: 'update' | 'add_requirement' | 'add_source';
  ref: string;
  kind: Kind;
  source_code: string;
  changes: { field: string; value: string }[];
  reason: string;
  quote: string;
}

export interface AiRequest {
  id: string;
  kind: 'ask' | 'update';
  prompt: string;
  source_note: string;
  status: 'pending' | 'done' | 'failed';
  error: string;
  result: {
    answer?: string; refs?: string[]; caveats?: string;
    summary?: string; verify?: string; suggestions?: Suggestion[];
  };
  applied: number[];
  model: string;
  asked_by: string;
  created_at: string;
  saved_ref?: string;
}

export const APPLICABILITY_LABELS: Record<Applicability, string> = {
  to_validate: 'To validate', direct: 'Direct', conditional: 'Conditional', contractual: 'Client / contractual',
  not_applicable: 'Not applicable',
};
export const STATUS_LABELS: Record<Status, string> = {
  not_assessed: 'Not assessed', compliant: 'Compliant', partially_compliant: 'Partially compliant',
  non_compliant: 'Noncompliant', not_applicable: 'Not applicable',
};
export const PRIORITY_LABELS: Record<Priority, string> = {
  to_prioritise: 'To prioritise', critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low',
};

/**
 * The workbook's conditional-format fills: Compliant green, gaps red, Not
 * assessed yellow. Full class strings so Tailwind keeps them.
 */
export const STATUS_CELL: Partial<Record<Status, string>> = {
  compliant: 'bg-[#DDF1E3] group-hover:bg-[#DDF1E3] text-emerald-950',
  partially_compliant: 'bg-[#F6D7D7] group-hover:bg-[#F6D7D7] text-red-950',
  non_compliant: 'bg-[#F6D7D7] group-hover:bg-[#F6D7D7] text-red-950',
  not_assessed: 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC] text-amber-950',
};
/** Renewal alerts as on the 06 sheet: expired and ≤30 days red, current green. */
export const ALERT_CELL: Partial<Record<Alert, string>> = {
  expired: 'bg-[#F6D7D7] group-hover:bg-[#F6D7D7] text-red-950 font-semibold',
  due_30: 'bg-[#F6D7D7] group-hover:bg-[#F6D7D7] text-red-950',
  due_60: 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC] text-amber-950',
  current: 'bg-[#DDF1E3] group-hover:bg-[#DDF1E3] text-emerald-950',
};
export const APPLICABILITY_TONE: Record<Applicability, string> = {
  to_validate: 'border-amber-500 text-amber-900',
  direct: 'border-accent-400 bg-accent-100 text-accent-800',
  conditional: 'border-accent-300 text-accent-800',
  contractual: 'border-violet-400 bg-violet-50 text-violet-900',
  not_applicable: 'border-neutral-300 text-neutral-600',
};

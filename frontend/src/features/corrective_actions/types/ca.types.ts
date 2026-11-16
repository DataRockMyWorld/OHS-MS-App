// ─── Enums ────────────────────────────────────────────────────────────────────

/** 'implemented' = completed, awaiting HSE verification (stored value kept). */
export type CAStatus =
  | 'open'
  | 'in_progress'
  | 'implemented'
  | 'verified'
  | 'closed'
  | 'reopened';

export type Responsibility = 'internal' | 'external';
export type EffectivenessRequirement = 'required' | 'not_applicable';
export type NotificationMethod = 'email' | 'letter' | 'phone' | 'meeting' | 'other';
export type SiteVerificationOutcome = 'corrected' | 'not_corrected';

export type CAPriority = 'low' | 'medium' | 'high' | 'critical';
export type CAType = 'corrective' | 'preventive' | 'improvement';
export type CASource =
  | 'investigation'
  | 'incident'
  | 'audit'
  | 'risk_assessment'
  | 'legal_evaluation'
  | 'objective'
  | 'issue'
  | 'context_risk'
  | 'management_review'
  | 'other';

export type EffectivenessRating =
  | 'fully_effective'
  | 'partially_effective'
  | 'not_effective';

// ─── Reference data ───────────────────────────────────────────────────────────

export const CA_STATUS_LABELS: Record<CAStatus, string> = {
  open:        'Open',
  in_progress: 'In Progress',
  implemented: 'Completed — Awaiting Verification',
  verified:    'Verified — Awaiting Effectiveness Review',
  closed:      'Closed',
  reopened:    'Reopened',
};

export const CA_PRIORITY_LABELS: Record<CAPriority, string> = {
  low:      'Low',
  medium:   'Medium',
  high:     'High',
  critical: 'Critical',
};

export const CA_TYPE_LABELS: Record<CAType, string> = {
  corrective:  'Corrective',
  preventive:  'Preventive',
  improvement: 'Improvement Opportunity',
};

export const CA_SOURCE_LABELS: Record<CASource, string> = {
  investigation:     'Investigation',
  incident:          'Incident',
  audit:             'Audit Finding',
  risk_assessment:   'HIRA',
  legal_evaluation:  'Legal Compliance Evaluation',
  objective:         'Objective Programme',
  issue:             'Issue (from potential incidents)',
  context_risk:      'Risk & opportunity register',
  management_review: 'Management Review',
  other:             'Other',
};

/** Link field each source type must carry — mirrors backend SOURCE_LINK_FIELDS. */
export const CA_SOURCE_LINK_FIELDS: Partial<Record<CASource, keyof SourceLinks>> = {
  investigation:    'source_investigation',
  incident:         'source_incident',
  audit:            'source_audit_finding',
  risk_assessment:  'source_risk_assessment',
  legal_evaluation: 'source_legal_review',
  objective:        'source_objective',
  issue:            'source_issue',
  context_risk:     'source_context_risk',
};

export interface SourceLinks {
  source_investigation?: string | null;
  source_incident?: string | null;
  source_audit_finding?: string | null;
  source_risk_assessment?: string | null;
  source_legal_review?: string | null;
  source_objective?: string | null;
  source_issue?: string | null;
  source_context_risk?: string | null;
}

export const RESPONSIBILITY_LABELS: Record<Responsibility, string> = {
  internal: 'Internal (GPS)',
  external: 'External (client / site owner)',
};

export const NOTIFICATION_METHOD_LABELS: Record<NotificationMethod, string> = {
  email:   'Email',
  letter:  'Letter',
  phone:   'Phone call',
  meeting: 'Meeting / in person',
  other:   'Other',
};

export const SITE_VERIFICATION_OUTCOME_LABELS: Record<SiteVerificationOutcome, string> = {
  corrected:     'Correction confirmed on site',
  not_corrected: 'Not corrected',
};

export const EFFECTIVENESS_RATING_LABELS: Record<EffectivenessRating, string> = {
  fully_effective:    'Fully Effective',
  partially_effective: 'Partially Effective',
  not_effective:      'Not Effective',
};


// ─── Entities ─────────────────────────────────────────────────────────────────

export interface UserMinimal {
  id: string;
  full_name: string;
  email: string;
  job_title: string;
  role: string;
}

export interface InvestigationStub {
  id: string;
  reference_number: string;
  title: string;
}

export interface IncidentStub {
  id: string;
  reference_number: string;
  title: string;
}

export interface EffectivenessReview {
  id: string;
  reviewer: UserMinimal;
  review_date: string;
  rating: EffectivenessRating;
  rating_display: string;
  evidence_description: string;
  notes: string;
  next_review_date: string | null;
  created_at: string;
}

export interface ExternalNotification {
  id: string;
  notified_party: string;
  method: NotificationMethod;
  method_display: string;
  notified_on: string;
  notes: string;
  recorded_by: UserMinimal;
  created_at: string;
}

export interface SiteVerification {
  id: string;
  visited_on: string;
  outcome: SiteVerificationOutcome;
  outcome_display: string;
  notes: string;
  verified_by: UserMinimal;
  created_at: string;
}

export interface SourceRecord {
  type: CASource;
  id: string;
  label: string;
  path: string;
}

export interface CAStatusHistory {
  id: string;
  from_status: string;
  from_status_display: string;
  to_status: CAStatus;
  to_status_display: string;
  changed_by: UserMinimal;
  comment: string;
  created_at: string;
}

export interface CAListItem {
  id: string;
  reference_number: string;
  title: string;
  action_type: CAType;
  action_type_display: string;
  priority: CAPriority;
  priority_display: string;
  status: CAStatus;
  status_display: string;
  source_type: CASource;
  source_type_display: string;
  source_investigation_reference: string | null;
  source_incident_reference: string | null;
  assigned_to: UserMinimal | null;
  responsibility: Responsibility;
  external_party: string;
  target_date: string | null;
  implementation_date: string | null;
  /** Transitions the current user may attempt now (computed by the backend). */
  allowed_transitions: CAStatus[];
  is_overdue: boolean;
  effectiveness_review_count: number;
  created_at: string;
}

export interface CorrectiveAction extends CAListItem {
  description: string;
  planned_action: string;
  implementation_notes: string;
  implementation_evidence: string;
  source_investigation: InvestigationStub | null;
  source_incident: IncidentStub | null;
  source: SourceRecord | null;
  created_by: UserMinimal;
  responsibility_display: string;
  follow_up_owner: UserMinimal | null;
  completed_by: UserMinimal | null;
  completed_at: string | null;
  verified_by: UserMinimal | null;
  verified_at: string | null;
  verification_notes: string;
  effectiveness_requirement: EffectivenessRequirement;
  effectiveness_na_reason: string;
  closed_by: UserMinimal | null;
  closed_at: string | null;
  external_notifications: ExternalNotification[];
  site_verifications: SiteVerification[];
  effectiveness_reviews: EffectivenessReview[];
  status_history: CAStatusHistory[];
  updated_at: string;
}

// ─── Payloads ─────────────────────────────────────────────────────────────────

export interface CreateCAPayload extends SourceLinks {
  title: string;
  description?: string;
  action_type: CAType;
  priority: CAPriority;
  source_type: CASource;
  assigned_to?: string | null;
  planned_action?: string;
  target_date?: string | null;
  responsibility?: Responsibility;
  external_party?: string;
  follow_up_owner?: string | null;
  effectiveness_requirement?: EffectivenessRequirement;
  effectiveness_na_reason?: string;
}

export interface CreateExternalNotificationPayload {
  notified_party: string;
  method: NotificationMethod;
  notified_on: string;
  notes?: string;
}

export interface CreateSiteVerificationPayload {
  visited_on: string;
  outcome: SiteVerificationOutcome;
  notes?: string;
}

export interface UpdateCAPayload {
  title?: string;
  description?: string;
  action_type?: CAType;
  priority?: CAPriority;
  assigned_to?: string | null;
  planned_action?: string;
  implementation_notes?: string;
  implementation_evidence?: string;
  target_date?: string | null;
  implementation_date?: string | null;
  external_party?: string;
  follow_up_owner?: string | null;
  effectiveness_requirement?: EffectivenessRequirement;
  effectiveness_na_reason?: string;
}

export interface TransitionCAPayload {
  new_status: CAStatus;
  comment?: string;
}

export interface CreateEffectivenessReviewPayload {
  review_date: string;
  rating: EffectivenessRating;
  evidence_description?: string;
  notes?: string;
  next_review_date?: string | null;
}

// ─── Stats ────────────────────────────────────────────────────────────────────

export interface CAStats {
  total: number;
  this_month: number;
  open_count: number;
  pending_review_count: number;
  closed_count: number;
  overdue_count: number;
}

// ─── Filters / pagination ─────────────────────────────────────────────────────

export interface CAFilters {
  status?: CAStatus[];
  priority?: CAPriority[];
  action_type?: CAType[];
  source_type?: CASource[];
  assigned_to?: string;
  source_investigation?: string;
  source_incident?: string;
  overdue?: boolean;
  search?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

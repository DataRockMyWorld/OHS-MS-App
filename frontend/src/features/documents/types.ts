export type DocumentCategory =
  | 'policy' | 'manual' | 'system_procedure' | 'operational_sop' | 'work_instruction'
  | 'functional_sop' | 'form' | 'temporary_instruction' | 'other' | 'external';

export type RevisionState =
  | 'draft' | 'approved' | 'scheduled' | 'current' | 'superseded' | 'expired' | 'withdrawn' | 'cancelled';

export type ChangeType = 'new' | 'substantive' | 'editorial';
export type ReviewOutcome = 'no_change' | 'revision_required';
export type ChangeRequestStatus = 'submitted' | 'accepted' | 'declined' | 'implemented';

export const CATEGORY_LABELS: Record<DocumentCategory, string> = {
  policy: 'Policy',
  manual: 'System manual',
  system_procedure: 'OHS system procedure',
  operational_sop: 'Operational SOP',
  work_instruction: 'Operational work instruction',
  functional_sop: 'OHS functional SOP',
  form: 'Form / checklist',
  temporary_instruction: 'Temporary instruction',
  other: 'Other controlled document',
  external: 'External document',
};

/** Mirrors DEFAULT_APPROVAL_AUTHORITY (HSP-750 §3). */
export const DEFAULT_APPROVAL_AUTHORITY: Partial<Record<DocumentCategory, string>> = {
  policy: 'Managing Director',
  manual: 'Managing Director',
  system_procedure: 'Managing Director',
  operational_sop: 'Operations Manager',
  work_instruction: 'Operations Manager',
  form: 'HSE Manager',
};

export const STATE_LABELS: Record<RevisionState, string> = {
  draft: 'Draft',
  approved: 'Approval recorded',
  scheduled: 'Scheduled',
  current: 'Current',
  superseded: 'Superseded',
  expired: 'Expired',
  withdrawn: 'Withdrawn',
  cancelled: 'Cancelled',
};

export const REVIEW_TRIGGER_LABELS: Record<string, string> = {
  periodic: 'Scheduled review',
  law: 'Change in law',
  iso: 'Change in ISO requirements',
  customer: 'Customer rules',
  equipment: 'Equipment or manufacturer instructions',
  work_method: 'Work method',
  hazard: 'New or changed hazard',
  incident: 'Incident',
  audit: 'Audit finding',
  organization: 'Organization or responsibilities',
  other: 'Other',
};

export interface Person {
  id: string;
  full_name: string;
}

export interface DocumentStub {
  id: string;
  doc_number: string;
  title: string;
  category: DocumentCategory;
}

export interface RevisionSummary {
  id: string;
  revision_number: number;
  edition: string;
  state: RevisionState;
  effective_date: string | null;
  review_due?: string | null;
  valid_until?: string | null;
  has_file?: boolean;
}

export interface DocumentListItem {
  id: string;
  doc_number: string;
  title: string;
  category: DocumentCategory;
  category_display: string;
  legacy_id: string;
  parent: DocumentStub | null;
  owner_role: string;
  owner: Person | null;
  approval_authority: string;
  issuer: string;
  site_name: string | null;
  customer_project: string;
  audience_all: boolean;
  audience: string[];
  is_withdrawn: boolean;
  current: RevisionSummary | null;
  /** The next revision in preparation or scheduled; register viewers only. */
  pending: RevisionSummary | null;
  review_status: 'overdue' | 'due_soon' | null;
  updated_at: string;
}

export interface Revision {
  id: string;
  document: string;
  revision_number: number;
  edition: string;
  status: 'draft' | 'approved' | 'released' | 'cancelled';
  state: RevisionState;
  state_display: string;
  superseded_on: string | null;
  change_type: ChangeType;
  change_type_display: string;
  change_summary: string;
  change_request_reference: string | null;
  author_name: string;
  author_role: string;
  prepared_on: string | null;
  /** Written in the app: the PDF is generated from the text. */
  has_content: boolean;
  has_file: boolean;
  file_name: string;
  file_size: number | null;
  file_sha256: string;
  technical_reviewer_name: string;
  technical_reviewer_role: string;
  technical_reviewed_on: string | null;
  ohs_reviewer: Person | null;
  ohs_reviewed_on: string | null;
  approver_name: string;
  approver_role: string;
  approved_on: string | null;
  delegation_reference: string;
  effective_date: string | null;
  review_due: string | null;
  valid_until: string | null;
  released_by: Person | null;
  released_at: string | null;
  created_at: string;
  // Document controllers only
  source_file_name?: string;
  approval_evidence_name?: string;
  approval_recorded_by?: Person | null;
  approval_recorded_at?: string | null;
  cancel_reason?: string;
  distribution_count?: number;
}

export interface DocumentReview {
  id: string;
  revision_number: number;
  reviewed_on: string;
  reviewer_name: string;
  trigger: string;
  trigger_display: string;
  outcome: ReviewOutcome;
  outcome_display: string;
  note: string;
  next_review_due: string | null;
  recorded_by: Person;
  created_at: string;
}

export interface ControlledCopy {
  id: string;
  copy_number: number;
  revision: string;
  revision_number: number;
  medium: 'printed' | 'offline';
  medium_display: string;
  holder_name: string;
  holder: string | null;
  location: string;
  issued_on: string;
  replacement_arrangement: string;
  authorized_by: Person;
  withdrawn_on: string | null;
  withdrawal_note: string;
  needs_replacing: boolean;
}

export interface HistoryEntry {
  id: string;
  event: string;
  event_display: string;
  actor: Person;
  comment: string;
  created_at: string;
}

export interface ChangeRequest {
  id: string;
  reference_number: string;
  document: DocumentStub | null;
  proposed_title: string;
  proposed_category: DocumentCategory | '';
  proposed_category_display: string;
  description: string;
  status: ChangeRequestStatus;
  status_display: string;
  requested_by: Person;
  created_at: string;
  decided_by: Person | null;
  decided_at: string | null;
  decision_note: string;
}

export interface DocumentDetail extends DocumentListItem {
  review_period_months: number;
  master_location: string;
  record_class: { id: string; name: string; retention_rule: string } | null;
  external_url: string;
  site: string | null;
  audience_job_roles: string[];
  withdrawn_at: string | null;
  withdrawn_by: Person | null;
  withdrawal_reason: string;
  created_at: string;
  children: DocumentStub[];
  revisions: Revision[];
  reviews: DocumentReview[];
  /** Document controllers only (null otherwise). */
  copies: ControlledCopy[] | null;
  change_requests: ChangeRequest[] | null;
  history: HistoryEntry[] | null;
  /** Revision history rows from before the app (read from the Word cover). */
  history_entries: { revision: string; date: string | null; description: string; prepared_by: string; reviewed_by: string; approved_by: string }[];
  technical_review_label: string;
}

export interface DocumentWrite {
  doc_number: string;
  title: string;
  category: DocumentCategory;
  legacy_id?: string;
  parent?: string | null;
  owner_role: string;
  owner?: string | null;
  approval_authority?: string;
  review_period_months?: number;
  master_location?: string;
  record_class?: string | null;
  audience_all?: boolean;
  audience_job_roles?: string[];
  issuer?: string;
  external_url?: string;
  site?: string | null;
  customer_project?: string;
  change_request?: string | null;
}

export interface NumberSuggestion {
  suggestion: string | null;
  pattern: string | null;
  note: string;
}

export interface Attention {
  reviews_due: number;
  reviews_overdue: number;
  awaiting_release: number;
  scheduled: number;
  drafts: number;
  expired_temporary: number;
  copies_to_replace: number;
  change_requests: number;
  records_due_disposal: number;
}

export interface DocumentSettings {
  id_prefix: string;
  review_period_months: number;
  has_logo: boolean;
  updated_at: string;
}

// ── Documents written in the app ──────────────────────────────────────────────

export type Block =
  | { type: 'paragraph'; text: string }
  | { type: 'subheading'; text: string }
  | { type: 'bullets'; items: string[] }
  | { type: 'table'; rows: string[][]; widths?: number[] };

export interface DocSection {
  heading: string;
  /** Printed unnumbered under its own heading, e.g. "Appendix A — Decision guide". */
  appendix?: boolean;
  blocks: Block[];
}

/** Sections are numbered when printed; **bold** marks bold text. */
export interface DocContent {
  sections: DocSection[];
}

export interface ContentResponse {
  content: DocContent | null;
  editable: boolean;
}

export interface ImportPerson {
  name: string;
  role: string;
  date: string | null;
}

export interface ImportPreview {
  /** Read from the Word file or, when the Word source is gone, the approved PDF. */
  source: 'docx' | 'pdf';
  title: string;
  suggested_title: string;
  doc_number: string;
  type_text: string;
  revision_label: string;
  effective_date: string | null;
  prepared: ImportPerson;
  reviewed: ImportPerson;
  approved: ImportPerson;
  history: { revision: string; date: string | null; description: string; prepared: string; reviewed: string; approved: string }[];
  content: DocContent;
  has_logo: boolean;
  warnings: string[];
  already_registered: boolean;
}

export interface RecordClass {
  id: string;
  name: string;
  description: string;
  owner_role: string;
  storage_location: string;
  retention_months: number | null;
  retention_rule: string;
  basis: string;
  disposal_method: string;
  is_active: boolean;
  record_count: number;
  updated_at: string;
}

export interface RecordFile {
  id: string;
  file_name: string;
  content_type: string;
  size: number;
  sha256: string;
  corrects: string | null;
  correction_note: string;
  uploaded_by: Person;
  created_at: string;
  available: boolean;
}

export interface RetainedRecord {
  id: string;
  reference_number: string;
  record_class: string;
  record_class_name: string;
  form: DocumentStub | null;
  title: string;
  record_date: string;
  site: string | null;
  site_name: string | null;
  job_reference: string;
  responsible_name: string;
  retain_until: string | null;
  created_by: Person;
  created_at: string;
  disposed_at: string | null;
  disposed_by: Person | null;
  disposal_authorized_by: string;
  disposal_note: string;
  files: RecordFile[];
}

export interface Distribution {
  id: string;
  recipient: string | null;
  recipient_name: string;
  method: 'app' | 'email' | 'briefing' | 'other';
  method_display: string;
  note: string;
  recorded_by: Person;
  created_at: string;
}

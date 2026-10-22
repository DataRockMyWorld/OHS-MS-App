export type ObservationType = 'unsafe_act' | 'unsafe_condition' | 'near_miss' | 'quality';
export type Impact = 'safety' | 'environment' | 'quality' | 'assets' | 'reputation';
export type PIStatus = 'submitted' | 'info_requested' | 'accepted' | 'rejected';
export type IssueStatus = 'open' | 'closed';

export const OBSERVATION_TYPE_LABELS: Record<ObservationType, string> = {
  unsafe_act: 'Unsafe act',
  unsafe_condition: 'Unsafe condition',
  near_miss: 'Near miss',
  quality: 'Quality',
};

export const IMPACT_LABELS: Record<Impact, string> = {
  safety: 'Safety',
  environment: 'Environment',
  quality: 'Quality',
  assets: 'Assets',
  reputation: 'Reputation',
};

export const PI_STATUS_LABELS: Record<PIStatus, string> = {
  submitted: 'Pending review',
  info_requested: 'Info requested',
  accepted: 'Accepted',
  rejected: 'Not accepted',
};

export interface Person {
  id: string;
  full_name: string;
}

export interface IssueStub {
  id: string;
  reference_number: string;
  title: string;
  status: IssueStatus;
}

export interface PIPhoto {
  id: string;
  client_upload_id: string;
  url: string;
  content_type: string;
  size: number;
  created_at: string;
}

export interface PIHistory {
  id: string;
  from_status: string;
  to_status: PIStatus;
  changed_by: Person;
  comment: string;
  created_at: string;
}

export interface PIListItem {
  id: string;
  reference_number: string;
  client_submission_id: string;
  title: string;
  observation_type: ObservationType;
  observation_type_display: string;
  impacts: Impact[];
  status: PIStatus;
  status_display: string;
  reported_by: Person;
  site_name: string | null;
  location_detail: string;
  occurred_at: string;
  submitted_at: string;
  /** First day of the month the report earns credit in (YYYY-MM-DD). */
  credit_month: string;
  issue: IssueStub | null;
  is_duplicate: boolean;
  photo_count: number;
}

export interface PotentialIncident extends PIListItem {
  description: string;
  immediate_action: string;
  site: string | null;
  reviewed_by: Person | null;
  reviewed_at: string | null;
  /** Info request or rejection reason; shown to the reporter. */
  review_note: string;
  photos: PIPhoto[];
  status_history: PIHistory[];
  updated_at: string;
}

export interface PISubmission {
  client_submission_id: string;
  observation_type: ObservationType;
  impacts: Impact[];
  title: string;
  description: string;
  immediate_action: string;
  site: string | null;
  location_detail: string;
  occurred_at: string;
}

export interface IssueListItem {
  id: string;
  reference_number: string;
  title: string;
  observation_type: ObservationType;
  observation_type_display: string;
  site_name: string | null;
  location_detail: string;
  status: IssueStatus;
  status_display: string;
  report_count: number;
  open_action_count: number;
  created_at: string;
}

export interface Issue extends IssueListItem {
  description: string;
  created_by: Person;
  closed_by: Person | null;
  closed_at: string | null;
  closure_note: string;
  reports: { id: string; reference_number: string; title: string; reported_by: string; submitted_at: string; is_duplicate: boolean }[];
  actions: {
    id: string; reference_number: string; title: string; status: string; status_display: string;
    responsibility: 'internal' | 'external'; external_party: string; assigned_to: string | null;
    follow_up_owner: string | null; target_date: string | null; is_overdue: boolean;
  }[];
}

export interface LeagueRow {
  user_id: string;
  name: string;
  job_role: string | null;
  target: number | null;
  accepted: number;
  pending: number;
  achievement_pct: number | null;
  met: boolean;
  rank: number | null;
}

export interface League {
  summary: {
    month: string;
    members_with_target: number;
    members_meeting_target: number;
    total_target: number;
    accepted: number;
    unique_issues: number;
    participation_pct: number | null;
    awaiting_review: number;
  };
  rows: LeagueRow[];
  me: LeagueRow | null;
}

export interface PITarget {
  id: string;
  job_role: string | null;
  job_role_name: string | null;
  monthly_target: number;
  effective_from: string;
  effective_to: string | null;
  note: string;
  created_at: string;
}

export interface Site {
  id: string;
  name: string;
  city: string;
}

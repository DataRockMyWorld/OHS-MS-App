export type FigureGroup = 'pis' | 'incidents' | 'rates' | 'actions' | 'investigations' | 'documents' | 'training';
export type InputState = 'entered' | 'missing' | 'not_applicable';

export const GROUP_LABELS: Record<FigureGroup, string> = {
  pis: 'Potential incidents',
  incidents: 'Incidents',
  rates: 'Rates',
  actions: 'Actions',
  investigations: 'Investigations',
  documents: 'Documented information',
  training: 'Competence and training',
};

export interface Figure {
  key: string;
  group: FigureGroup;
  label: string;
  value: number | null;
  unit: 'count' | 'percent' | 'rate' | 'hours';
  note: string;
}

export interface InputRow {
  definition: string;
  code: string;
  label: string;
  unit: string;
  help_text: string;
  state: InputState;
  value: number | null;
  na_reason: string;
  entered_by: string | null;
  updated_at: string | null;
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

export interface LeagueSummary {
  month: string;
  members_with_target: number;
  members_meeting_target: number;
  total_target: number;
  accepted: number;
  unique_issues: number;
  participation_pct: number | null;
  awaiting_review: number;
}

export interface Computed {
  month: string;
  figures: Figure[];
  inputs: InputRow[];
  league: { summary: LeagueSummary; rows: LeagueRow[] };
}

export interface Narrative {
  executive_summary: string;
  activities: string;
  resource_needs: string;
  next_month: string;
}

export type Baselines = Record<string, { previous: number | null; average: number | null; months: number }>;

export interface ReadinessCheck {
  key: string;
  label: string;
  ok: boolean;
  detail: string;
}

/** What an approved revision froze. */
export interface SnapshotData extends Computed {
  organization: string;
  narrative: Narrative;
  readiness: ReadinessCheck[];
  baselines: Baselines;
  approved_by: string;
  approved_at: string;
  revision: number;
  correction_reason: string;
}

export interface SnapshotSummary {
  id: string;
  revision_number: number;
  approved_by: string;
  approved_at: string;
  correction_reason: string;
  pdf_status: 'pending' | 'ready' | 'failed';
  pdf_sha256: string;
}

export interface ReportMonth {
  month: string;
  snapshots: SnapshotSummary[];
  approved: SnapshotData | null;
  // HSE Manager only
  report?: (Narrative & {
    status: 'draft' | 'approved';
    revision_number: number;
    correction_reason: string;
    updated_at: string;
    history: { event: string; actor: string; comment: string; created_at: string }[];
  }) | null;
  live?: Computed;
  readiness?: ReadinessCheck[];
  baselines?: Baselines;
  changes_since_approval?: { label: string; approved: number | string | null; now: number | string | null }[];
}

export interface ReportListRow {
  month: string;
  status: 'draft' | 'approved' | null;
  revision_number: number | null;
  latest_approved: SnapshotSummary | null;
}

export interface InputDefinition {
  id: string;
  code: string;
  label: string;
  unit: string;
  help_text: string;
  order: number;
  is_active: boolean;
}

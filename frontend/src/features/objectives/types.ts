/** Objectives, targets and programmes (GPS-HSF-620) — mirrors apps/objectives. */
import type { HistoryEvent, Person } from '@/features/context/types';

export type YearStatus = 'proposed' | 'approved' | 'closed';
export type ResultCode = 'not_scored' | 'insufficient' | 'achieved' | 'not_achieved';
export type StepStatus = 'not_started' | 'in_progress' | 'completed' | 'reported_completed' | 'incomplete' | 'not_completed';
export type Quarter = '1' | '2' | '3' | '4';

export interface WeightedScore { percent: number | null; scored: number; weight_scored: number | null; objectives: number }

export interface ObjectiveYear {
  id: string;
  year: number;
  layout: 'register' | 'record';
  scored_quarterly: boolean;
  document_number: string;
  revision: string;
  prepared_by: string;
  checked_by: string;
  approver: string;
  reporting_note: string;
  status: YearStatus;
  status_display: string;
  approved_by_name: string;
  approved_on: string | null;
  approval_evidence: string;
  approval_recorded_by: string | null;
  closed_on: string | null;
  closed_by: string | null;
  closure_note: string;
  objectives: number;
  weight_total: number;
  quarters: Record<'Q1' | 'Q2' | 'Q3' | 'Q4', WeightedScore> | null;
  to_date: WeightedScore | null;
  /** Quarters that are over, so their scores and figures are due. */
  ended_quarters: number[];
  /** What still stands in the way of closing the year. */
  closing_gaps: string[];
}

export interface Measurement {
  id: string;
  period: string;
  as_of: string;
  value: number;
  evidence: string;
  note: string;
  result: ResultCode;
  result_display: string;
  recorded_by: string;
  updated_at: string;
  /** PI tracker figures only: what the tracker says now. */
  tracker_now?: number | null;
}

export interface Indicator {
  id: string;
  objective: string;
  number: number;
  name: string;
  target: number | null;
  unit: string;
  unit_display: string;
  rule: '>=' | '<=' | '<';
  source: 'manual' | 'pi_accepted';
  source_display: string;
  period_note: string;
  evidence_source: string;
  notes: string;
  reference_label: string;
  actual: Measurement | null;
  calculated: ResultCode;
  calculated_display: string;
  override: ResultCode | '';
  override_reason: string;
  result: ResultCode | 'reference';
  result_display: string;
  measurements: Measurement[];
}

export interface Step {
  id: string;
  objective: string;
  number: number;
  action: string;
  timing: string;
  due_date: string | null;
  responsible: string;
  status: StepStatus;
  status_display: string;
  progress: string;
  evidence: string;
  overdue: boolean;
}

export interface Score { score: number; meaning: string; evidence: string; scored_by: string; updated_at: string }

export interface Objective {
  id: string;
  ref: string;
  number: number;
  year: number;
  year_id: string;
  year_status: YearStatus;
  scored_quarterly: boolean;
  title: string;
  short_title: string;
  present_status: string;
  target: string;
  time_frame: string;
  derived_from: string;
  legal_refs: string;
  programme: string;
  responsibility: string;
  budget: string;
  remark: string;
  criteria: string;
  expected_results: string;
  overall_target: string;
  evidence_reference: string;
  monitoring_frequency: string;
  smart_assessment: string;
  assessment: string;
  assessment_display: string;
  evaluation: string;
  evidence_to_retrieve: string;
  review_owner: string;
  result: string;
  follow_up: string;
  weight: number | null;
  owner: Person | null;
  successor: { id: string; ref: string; year: number; title: string } | null;
  risk_or_opportunity: { id: string; title: string } | null;
  scores: Partial<Record<Quarter, Score>>;
  indicators: Indicator[];
  steps: Step[];
  updated_at: string;
  updated_by: string | null;
}

export interface ObjectiveDetail extends Objective {
  actions: { id: string; reference_number: string; title: string; status: string; status_display: string; target_date: string | null }[];
  history: HistoryEvent[];
}

export interface PiFigure { value: number; credited: number; target: number; to_date: boolean }

export const SCORE_MEANING = ['No action taken', 'Action taken but ineffective', 'Action taken and partially effective', 'Action taken and effective'];
export const ASSESSMENT_LABELS: Record<string, string> = {
  in_progress: 'In progress', achieved_to_date: 'Achieved to date', achieved: 'Achieved', partially_achieved: 'Partially achieved',
  not_achieved: 'Not achieved', insufficient: 'Insufficient evidence',
};
export const RESULT_LABELS: Record<ResultCode, string> = {
  achieved: 'Achieved to date', not_achieved: 'Not achieved', insufficient: 'Insufficient evidence', not_scored: 'Not scored',
};
export const STEP_LABELS: Record<StepStatus, string> = {
  not_started: 'Not started', in_progress: 'In progress', completed: 'Completed', reported_completed: 'Reported completed',
  incomplete: 'Incomplete', not_completed: 'Not completed',
};
export const UNIT_LABELS: Record<string, string> = { percent: 'Percent', count: 'Count', litres: 'Litres', days: 'Days', milestone: 'Milestone' };
export const RULE_LABELS: Record<string, string> = { '>=': '≥ at least', '<=': '≤ at most', '<': '< less than' };
export const SOURCE_LABELS: Record<string, string> = { manual: 'Entered with evidence', pi_accepted: 'PI tracker: accepted PIs ÷ target' };

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
/** [code, label, first month] of every period a figure can be recorded for. */
export const PERIODS: [string, string, number][] = [
  ['YTD', 'Year to date', 1],
  ...[1, 2, 3, 4].map((q): [string, string, number] => [`Q${q}`, `Q${q}`, 3 * q - 2]),
  ...MONTHS.map((m, i): [string, string, number] => [`M${String(i + 1).padStart(2, '0')}`, m, i + 1]),
];
export const periodLabel = (code: string) => PERIODS.find(([c]) => c === code)?.[1] ?? code;
/** Has this month of the year begun? */
export function started(year: number, month: number): boolean {
  const now = new Date();
  return now.getFullYear() > year || (now.getFullYear() === year && now.getMonth() + 1 >= month);
}

/** "95%", "50 litres"; null is never shown as 0. */
export function figure(value: number | null | undefined, unit: string): string {
  if (value === null || value === undefined) return '—';
  const n = value.toLocaleString(undefined, { maximumFractionDigits: 1 });
  return unit === 'percent' ? `${n}%` : unit === 'litres' || unit === 'days' ? `${n} ${unit}` : n;
}

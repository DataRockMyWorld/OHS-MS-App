/** HIRA register (GPS-HSP-612) — mirrors apps/risk_assessments. */
import type { HistoryEvent, Person, Rating } from '@/features/context/types';

export type Acceptance = 'accepted' | 'conditional' | 'not_accepted';

export interface Area { id: string; code: string; title: string; note: string; position: number; hazards: number | null }

export interface Hazard {
  id: string;
  ref: string;
  position: number;
  assessment: { id: string; code: string; title: string };
  source_ref: string;
  activity: string;
  hazard: string;
  hazardous_event: string;
  causes: string;
  consequences: string;
  persons_exposed: string;
  initial_probability: number | null;
  initial_effect: number | null;
  initial: Rating | null;
  preventive_controls: string;
  protective_controls: string;
  residual_probability: number | null;
  residual_effect: number | null;
  residual: Rating | null;
  severity_basis: string;
  further_controls: string;
  responsible_function: string;
  review_status: string;
  controls_verified_on: string | null;
  controls_verified_by: string | null;
  verification_evidence: string;
  acceptance: Acceptance | '';
  acceptance_display: string;
  acceptance_note: string;
  accepted_on: string | null;
  accepted_by: string | null;
  owner: Person | null;
  review_due: string | null;
  missing: string[];
  updated_at: string;
  updated_by: string | null;
}

export type HazardDetail = Hazard & {
  history: HistoryEvent[];
  actions: { id: string; reference_number: string; title: string; status: string; status_display: string; target_date: string | null }[];
};

export interface HiraReview {
  id: string;
  held_on: string;
  reviewers: string;
  worker_input: string;
  outcome: string;
  next_review_due: string;
  recorded_by: string;
}

export interface HiraSummary {
  attention: {
    hazards: number;
    unscored: number;
    high_residual: number;
    awaiting_acceptance: number;
    reviews_due: number;
    hira_review_due: boolean;
    hira_review_next: string | null;
  };
  /** Hazards per matrix cell ("4-5") and unscored, for the initial and residual ratings. */
  heat: { initial: Record<string, number>; residual: Record<string, number> };
  last_review: HiraReview | null;
}

export const ACCEPTANCE_LABELS: Record<Acceptance, string> = {
  accepted: 'Accepted — proceed within the assessment',
  conditional: 'Accepted with interim controls',
  not_accepted: 'Not accepted — work must not proceed',
};

/**
 * The workbook's fills: rating cells solid green / yellow / red, the Risk Band
 * column in lighter tints. Full class strings so Tailwind keeps them.
 */
export const RATING_CELL: Record<string, string> = {
  low: 'bg-[#00B050] group-hover:bg-[#00B050] text-black',
  medium: 'bg-[#FFFF00] group-hover:bg-[#FFFF00] text-black',
  high: 'bg-[#FF0000] group-hover:bg-[#FF0000] text-black',
};
export const BAND_CELL: Record<string, string> = {
  low: 'bg-[#D9EAD3] group-hover:bg-[#D9EAD3]',
  medium: 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC]',
  high: 'bg-[#F4CCCC] group-hover:bg-[#F4CCCC]',
};

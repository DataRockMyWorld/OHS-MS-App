import { SCORE_MEANING, type Score } from './types';

export const GREEN = 'bg-[#DDF1E3] group-hover:bg-[#DDF1E3]';
export const AMBER = 'bg-[#FFF2CC] group-hover:bg-[#FFF2CC]';
export const RED = 'bg-[#F6D7D7] group-hover:bg-[#F6D7D7]';

/** Cell and badge fills; the wording is always shown, never colour alone. */
export const RESULT_FILL: Record<string, string> = { achieved: GREEN, not_achieved: RED, insufficient: AMBER };
export const ASSESSMENT_FILL: Record<string, string> = {
  achieved: GREEN, achieved_to_date: GREEN, partially_achieved: AMBER, insufficient: AMBER, not_achieved: RED,
};
export const STEP_FILL: Record<string, string> = { completed: GREEN, reported_completed: GREEN, incomplete: AMBER, not_completed: RED };
export const scoreFill = (s?: Score) => (!s ? undefined : s.score === 3 ? GREEN : s.score === 2 ? AMBER : RED);

export const scoreTitle = (s?: Score) => (s ? `${s.score}: ${SCORE_MEANING[s.score]}. ${s.evidence}` : 'Not scored');

/** The action form, linked to the objective. */
export const raiseAction = (objective: string, title = '') =>
  `/corrective-actions/new?${new URLSearchParams({ objective, ...(title && { title: title.slice(0, 250) }) })}`;

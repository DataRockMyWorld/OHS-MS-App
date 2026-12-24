import type { SessionDetail, SessionStatus } from './types';

export type SessionFields = {
  title: string; planned_date: string; status: SessionStatus; target_group: string; trainer_name: string; trainer_competence: string;
  location: string; method: string; budget: string; evidence: string; intended_outcome: string; requirements: string[]; invitees: string[];
};

export function sessionFields(s?: SessionDetail, requirement?: string | null): SessionFields {
  return {
    title: s?.title ?? '', planned_date: s?.planned_date ?? '', status: s?.status ?? 'planned', target_group: s?.target_group ?? '',
    trainer_name: s?.trainer_name ?? '', trainer_competence: s?.trainer_competence ?? '', location: s?.location ?? '',
    method: s?.method ?? '', budget: s?.budget ?? '', evidence: s?.evidence ?? '', intended_outcome: s?.intended_outcome ?? '',
    requirements: s ? s.requirements.map((r) => r.id) : requirement ? [requirement] : [],
    invitees: s ? s.attendees.map((a) => a.employee.id) : [],
  };
}

export function sessionBody(v: SessionFields): Record<string, unknown> {
  return { ...v, planned_date: v.planned_date || null, budget: v.budget || null };
}

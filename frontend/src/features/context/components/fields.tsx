import type { ReactNode } from 'react';
import {
  DECISION_LABELS, EFFECT_LABELS, OPP_PRIORITY_LABELS, PRIORITY_LABELS, PROBABILITY_LABELS, STATUS_LABELS, SWOT_LABELS,
} from '../types';

/** Register fields, grouped as in the GPS workbooks; drives both the read-only view and the form. */
export type Values = Record<string, unknown>;

type Kind = 'text' | 'textarea' | 'select' | 'date' | 'user' | 'department' | 'departments' | 'checkbox' | 'score';

export interface Field {
  name: string;
  label: string;
  kind: Kind;
  options?: [string, string][];
  help?: string;
  wide?: boolean;
  /** The page header shows it as the title, so it is listed only while editing. */
  title?: boolean;
}

export interface Group {
  title: string;
  note?: string;
  fields: Field[];
  after?: (v: Values) => ReactNode;
  /** Shown in the side panel of the entry page. */
  side?: boolean;
  /** Shown only while editing; when reading, the page header carries these values. */
  editOnly?: boolean;
  /** Left out when reading while none of its fields is filled in. */
  hideEmpty?: boolean;
}

const opts = (labels: Record<string, string>, blank?: string): [string, string][] =>
  [...(blank !== undefined ? [['', blank] as [string, string]] : []), ...Object.entries(labels)];
const SCOPE: [string, string][] = [['internal', 'Internal'], ['external', 'External']];
const REVIEW: Field[] = [
  { name: 'owner', label: 'Owner', kind: 'user' },
  { name: 'monitoring_method', label: 'Monitoring method', kind: 'textarea' },
  { name: 'review_due', label: 'Next review', kind: 'date' },
];
const RESPONSIBILITY: Field[] = [
  { name: 'lead_department', label: 'Lead department', kind: 'department' },
  { name: 'supporting_departments', label: 'Supporting departments', kind: 'departments' },
  { name: 'responsibility_note', label: 'Other responsible (not a department)', kind: 'text',
    help: 'Names from the workbook that are not departments, e.g. “All functions”.' },
];

export const ISSUE_GROUPS: Group[] = [
  {
    title: 'Issue — GPS-HSF-410-001',
    fields: [
      { name: 'description', label: 'Issue (the actual condition)', kind: 'textarea', wide: true, title: true },
      { name: 'effect_on_ohsms', label: 'Effect on OHSMS', kind: 'textarea', wide: true },
      { name: 'action', label: 'Action', kind: 'textarea', wide: true },
      { name: 'expected_result', label: 'Expected result / effectiveness evidence', kind: 'textarea', wide: true },
    ],
  },
  {
    title: 'Classification',
    side: true,
    editOnly: true,
    fields: [
      { name: 'ref', label: 'Ref', kind: 'text', help: 'Leave blank for the next INT- / EXT- number. Never reused.' },
      { name: 'scope', label: 'Internal or external', kind: 'select', options: SCOPE },
      { name: 'swot', label: 'SWOT', kind: 'select', options: opts(SWOT_LABELS, 'Not classified') },
      { name: 'recorded_on', label: 'Date', kind: 'date' },
      { name: 'status', label: 'Final status', kind: 'select', options: opts(STATUS_LABELS) },
    ],
  },
  { title: 'Responsibility', side: true, fields: RESPONSIBILITY },
  {
    title: 'Source, process and review',
    side: true,
    note: 'GPS-HSP-400 §5: each issue states its source or evidence, affected process, owner, monitoring method and review date.',
    fields: [
      { name: 'source_evidence', label: 'Source or evidence', kind: 'textarea', help: 'Inspections, PIs, incidents, worker feedback, audits …' },
      { name: 'affected_process', label: 'Affected process', kind: 'text' },
      ...REVIEW,
    ],
  },
];

export const PARTY_GROUPS: Group[] = [
  {
    title: 'Interested party — GPS-HSF-420-001',
    fields: [
      { name: 'name', label: 'Interested party', kind: 'text', wide: true, title: true },
      { name: 'needs_expectations', label: 'Needs & expectations (OH&S)', kind: 'textarea', wide: true },
      { name: 'related_issues', label: 'Issues related to the needs & expectations', kind: 'textarea', wide: true },
      { name: 'risk_or_opportunity', label: 'Possible OH&S risk or opportunity', kind: 'textarea', wide: true },
    ],
  },
  {
    title: 'Requirements',
    fields: [
      { name: 'legal_requirements', label: 'Legal requirements (to verify)', kind: 'textarea', wide: true },
      { name: 'legal_verified', label: 'Legal applicability verified', kind: 'checkbox' },
      { name: 'other_requirements', label: 'Other requirements / commitments', kind: 'textarea', wide: true },
    ],
  },
  {
    title: 'Classification',
    side: true,
    editOnly: true,
    fields: [
      { name: 'ref', label: 'Ref', kind: 'text', help: 'Leave blank for the next IP-I- / IP-E- number. Never reused.' },
      { name: 'scope', label: 'Internal or external', kind: 'select', options: SCOPE },
      { name: 'priority', label: 'Priority (power / interest)', kind: 'select', options: opts(PRIORITY_LABELS, 'Not ranked'),
        help: 'Supports engagement planning only; it never overrides exposure or mandatory obligations (HSP-400 §7).' },
    ],
  },
  {
    title: 'Source, applicability and disposition',
    side: true,
    note: 'GPS-HSP-400 §7: each entry identifies the source, applicability, owner, monitoring method and disposition.',
    fields: [
      { name: 'source', label: 'Source', kind: 'textarea', help: 'Confirmed with the party, or an authoritative source.' },
      { name: 'applicability', label: 'Applicability', kind: 'textarea' },
      { name: 'disposition', label: 'Disposition', kind: 'textarea', help: 'What GPS decided to do about it.' },
      ...REVIEW,
    ],
  },
];

const scoreField = (name: string, text: string, labels: string[]): Field =>
  ({ name, label: text, kind: 'score', options: [['', '—'], ...[1, 2, 3, 4, 5].map((n) => [String(n), `${n} ${labels[n]}`] as [string, string])] });

export function riskGroups(ratingChip: (p: unknown, e: unknown) => ReactNode): Group[] {
  return [
    {
      title: 'Risk',
      fields: [
        { name: 'risk', label: 'Risk', kind: 'textarea', wide: true },
        scoreField('probability', 'Probability', PROBABILITY_LABELS),
        scoreField('effect', 'Likely effect', EFFECT_LABELS),
        { name: 'risk_actions', label: 'Actions to address the risk', kind: 'textarea', wide: true },
        scoreField('predicted_probability', 'Predicted probability after actions', PROBABILITY_LABELS),
        scoreField('predicted_effect', 'Predicted effect after actions', EFFECT_LABELS),
      ],
      after: (v) => (
        <div className="flex flex-wrap items-center gap-3 text-sm sm:col-span-2">
          <span>Current {ratingChip(v.probability, v.effect)}</span>
          <span>Predicted {ratingChip(v.predicted_probability, v.predicted_effect)}</span>
          <span className="text-xs text-neutral-600">A prediction is not a verified residual rating (HSP-610 §7).</span>
        </div>
      ),
    },
    {
      title: 'Opportunity',
      note: 'HSP-610 §8: evaluate separately by benefit, feasibility and resources; record the decision and why.',
      fields: [
        { name: 'opportunity', label: 'Opportunity', kind: 'textarea', wide: true },
        { name: 'opportunity_actions', label: 'Actions to achieve the opportunity', kind: 'textarea', wide: true },
        { name: 'opportunity_priority', label: 'Priority', kind: 'select', options: opts(OPP_PRIORITY_LABELS, 'Not evaluated') },
        { name: 'opportunity_decision', label: 'Decision', kind: 'select', options: opts(DECISION_LABELS, 'Not decided') },
        { name: 'decision_reason', label: 'Reason for the decision', kind: 'textarea', wide: true },
      ],
    },
    {
      title: 'Classification',
      side: true,
      editOnly: true,
      fields: [
        { name: 'ref', label: 'Ref', kind: 'text', help: 'Takes the source’s ref; RO-nn without a source.' },
        { name: 'status', label: 'Status', kind: 'select', options: opts(STATUS_LABELS),
          help: 'Closed only after the latest quarterly review found the actions effective.' },
      ],
    },
    {
      title: 'Responsibility and review',
      side: true,
      fields: [
        ...RESPONSIBILITY, ...REVIEW,
        { name: 'last_reviewed', label: 'Date last reviewed', kind: 'date' },
        { name: 'comments', label: 'Comments', kind: 'textarea', wide: true },
      ],
    },
    {
      title: 'Evaluation for effectiveness',
      fields: [
        { name: 'performance_criteria', label: 'Key performance criteria', kind: 'textarea', wide: true },
        { name: 'expected_results', label: 'Expected results', kind: 'textarea', wide: true },
        { name: 'evidence_reference', label: 'Referenced evidence of review', kind: 'textarea', wide: true },
        { name: 'ineffectiveness_action', label: 'Required action for ineffectiveness', kind: 'textarea', wide: true },
      ],
    },
  ];
}

/** Form values (ids, strings) from an entry as the API returns it. */
export function toValues(entry: Record<string, unknown>, groups: Group[]): Values {
  const values: Values = {};
  for (const f of groups.flatMap((g) => g.fields)) {
    const v = entry[f.name];
    if (f.kind === 'user' || f.kind === 'department') values[f.name] = (v as { id: string } | null)?.id ?? '';
    else if (f.kind === 'departments') values[f.name] = ((v as { id: string }[]) ?? []).map((d) => d.id);
    else if (f.kind === 'score') values[f.name] = v == null ? '' : String(v);
    else if (f.kind === 'checkbox') values[f.name] = !!v;
    else values[f.name] = v ?? '';
  }
  return values;
}

/** API payload: blanks become null for dates, people, departments and scores. */
export function toPayload(values: Values, groups: Group[]): Values {
  const out: Values = {};
  for (const f of groups.flatMap((g) => g.fields)) {
    const v = values[f.name];
    if (['date', 'user', 'department'].includes(f.kind)) out[f.name] = v || null;
    else if (f.kind === 'score') out[f.name] = v ? Number(v) : null;
    else out[f.name] = v;
  }
  return out;
}


import type { Group } from '@/features/context/components/fields';
import { APPLICABILITY_LABELS, PRIORITY_LABELS, type Kind } from '../types';

const opts = (labels: Record<string, string>, blank?: string): [string, string][] =>
  [...(blank !== undefined ? [['', blank] as [string, string]] : []), ...Object.entries(labels)];

/** Requirement fields of the legal register (03) or other requirements (05): the text in the main column, who and when beside it. */
export function requirementGroups(kind: Kind, sources: [string, string][]): Group[] {
  const legal = kind === 'legal';
  return [
    {
      title: legal ? 'Obligation' : 'Requirement',
      fields: [
        ...(legal ? [{ name: 'theme', label: 'Theme', kind: 'text', title: true } as const,
          { name: 'clause', label: 'Exact section / clause', kind: 'text', title: true,
            help: 'Blank or “verify” means not yet checked against the legal text.' } as const]
          : [{ name: 'party', label: 'Source / party', kind: 'text', title: true, help: 'Client, company policy, ISO 45001 …' } as const]),
        { name: 'requirement', label: legal ? 'GPS-facing obligation / assessment question' : 'Requirement / expected practice', kind: 'textarea', wide: true },
        { name: 'trigger', label: legal ? 'Trigger / scope condition' : 'Applies when', kind: 'textarea', wide: true },
        { name: 'required_evidence', label: 'Required evidence', kind: 'textarea', wide: true },
        ...(legal ? [{ name: 'caution', label: 'Legal validation / caution', kind: 'textarea', wide: true } as const] : []),
      ],
    },
    {
      title: 'Applicability',
      note: 'Separate GPS duties from a client’s, station owner’s or transporter’s. Conditional and not applicable need the reason.',
      fields: [
        { name: 'proposed_applicability', label: 'Initial applicability proposal', kind: 'select', options: opts(APPLICABILITY_LABELS, 'None') },
        { name: 'applicability', label: 'Validated applicability', kind: 'select', options: opts(APPLICABILITY_LABELS) },
        { name: 'applicability_reason', label: 'Applicability justification / legal interpretation', kind: 'textarea',
          wide: true, help: 'The trigger, boundary or rationale, e.g. “only premises GPS occupies”.' },
      ],
    },
    {
      title: 'Classification',
      side: true,
      editOnly: true,
      fields: [
        { name: 'ref', label: legal ? 'Obligation ID' : 'Other Req ID', kind: 'text', help: `Leave blank for the next ${legal ? 'GPS-LR' : 'OR'} number. Never reused.` },
        ...(legal ? [{ name: 'source', label: 'Instrument', kind: 'select', options: [['', 'Choose…'], ...sources] as [string, string][] } as const] : []),
        { name: 'priority', label: 'Risk / priority', kind: 'select', options: opts(PRIORITY_LABELS) },
      ],
    },
    {
      title: 'Responsibility and evaluation',
      side: true,
      fields: [
        { name: 'accountable', label: 'Accountable owner (function)', kind: 'text' },
        { name: 'supporting', label: 'Supporting functions', kind: 'text' },
        { name: 'owner', label: 'Named owner', kind: 'user' },
        { name: 'cadence', label: 'Evaluation cadence', kind: 'text' },
        { name: 'monitoring_method', label: 'Evaluation method', kind: 'textarea' },
        { name: 'review_due', label: 'Next review / due', kind: 'date', help: 'Set by each evaluation, six months by default; can be brought forward.' },
        { name: 'action_refs', label: 'Gap / corrective action IDs (workbook)', kind: 'text' },
      ],
    },
    {
      title: 'Scope and source',
      side: true,
      fields: legal ? [
        { name: 'sites', label: 'Site / operation', kind: 'text' },
        { name: 'regulator', label: 'Regulator / authority', kind: 'text' },
        { name: 'source_url', label: 'Source URL', kind: 'text' },
      ] : [
        { name: 'source_type', label: 'Source type', kind: 'text' },
        { name: 'document_version', label: 'Document / clause version', kind: 'text' },
        { name: 'source_url', label: 'Source link / record location', kind: 'text' },
      ],
    },
  ];
}

export function sourceGroups(sources: [string, string][]): Group[] {
  return [{
    title: 'Legal source',
    note: 'Keep the official text and its access date (HSP-613). Superseded instruments stay, linked to their replacement.',
    fields: [
      { name: 'code', label: 'Source ID', kind: 'text', help: 'Leave blank for the next LAW number.' },
      { name: 'title', label: 'Legislation / instrument', kind: 'text' },
      { name: 'citation', label: 'Citation', kind: 'text' },
      { name: 'topic', label: 'Topic', kind: 'text' },
      { name: 'status', label: 'Source status', kind: 'text' },
      { name: 'verification', label: 'Verification', kind: 'text', help: 'Reviewed, Verify, Conditional, Superseded' },
      { name: 'url', label: 'Public source URL', kind: 'text' },
      { name: 'checked_on', label: 'Last checked', kind: 'date' },
      { name: 'superseded_by', label: 'Superseded by', kind: 'select', options: [['', 'Not superseded'], ...sources] },
      { name: 'legacy_location', label: 'Legacy location', kind: 'text' },
      { name: 'note', label: 'Research / applicability note', kind: 'textarea', wide: true },
    ],
  }];
}

export function renewalGroups(requirements: [string, string][]): Group[] {
  return [{
    title: 'Renewal, licence or permit',
    note: 'One row per asset, certificate and cycle. Leave dates blank until the actual certificate is verified; label '
      + 'client-held permits as such.',
    fields: [
      { name: 'ref', label: 'Renewal ID', kind: 'text', help: 'Leave blank for the next REN number.' },
      { name: 'requirement', label: 'Obligation / other ID', kind: 'select', options: [['', 'None'], ...requirements] },
      { name: 'document_type', label: 'Document / approval type', kind: 'text' },
      { name: 'holder', label: 'GPS legal holder / responsible party', kind: 'text' },
      { name: 'asset', label: 'Asset / premises / vehicle', kind: 'text' },
      { name: 'required', label: 'Required?', kind: 'text', help: 'Blank shows NOT ASSESSED, as in the workbook.' },
      { name: 'number', label: 'Certificate / licence no.', kind: 'text' },
      { name: 'issue_date', label: 'Issue date', kind: 'date' },
      { name: 'expiry_date', label: 'Expiry date', kind: 'date' },
      { name: 'internal_review_by', label: 'Internal review by', kind: 'date' },
      { name: 'accountable', label: 'Accountable owner', kind: 'text' },
      { name: 'action_refs', label: 'Action ID', kind: 'text' },
      { name: 'evidence_location', label: 'Latest evidence location', kind: 'textarea' },
      { name: 'notes', label: 'Notes / applicability', kind: 'textarea' },
    ],
  }];
}

export const DECISION_GROUPS: Group[] = [{
  title: 'Applicability decision',
  note: 'Formal decisions on conditional obligations, exemptions, client-operator duties and legal interpretation.',
  fields: [
    { name: 'ref', label: 'Decision ID', kind: 'text', help: 'Leave blank for the next APR number.' },
    { name: 'requirement_refs', label: 'Obligation IDs', kind: 'text', help: 'e.g. GPS-LR-005, GPS-LR-013 or GPS-LR-029 to GPS-LR-032' },
    { name: 'question', label: 'Question / trigger', kind: 'textarea', wide: true },
    { name: 'evidence_required', label: 'Evidence or legal opinion required', kind: 'textarea' },
    { name: 'proposed', label: 'Proposed classification', kind: 'textarea' },
    { name: 'outcome', label: 'Validated outcome', kind: 'textarea' },
    { name: 'reviewer', label: 'Responsible reviewer', kind: 'text' },
    { name: 'decided_on', label: 'Decision date', kind: 'date' },
    { name: 'reference', label: 'Reference / evidence', kind: 'text' },
    { name: 'follow_up', label: 'Change impact / follow-up', kind: 'textarea', wide: true },
  ],
}];

import type { Group } from '@/features/context/components/fields';
import { ASSESSMENT_LABELS } from '../types';

/** Objective fields: the plan in the main column, who, when and with what beside it. Successor and risk options come from other registers. */
export function objectiveGroups(successors: [string, string][], risks: [string, string][]): Group[] {
  return [
    {
      title: 'Objective and target',
      fields: [
        { name: 'title', label: 'Description of objective', kind: 'textarea', wide: true },
        { name: 'target', label: 'Set target', kind: 'textarea' },
        { name: 'overall_target', label: 'Overall target', kind: 'textarea' },
        { name: 'present_status', label: 'Present status / baseline', kind: 'textarea' },
        { name: 'expected_results', label: 'Expected results', kind: 'textarea' },
        { name: 'criteria', label: 'Key performance criteria', kind: 'textarea' },
        { name: 'smart_assessment', label: 'SMART assessment', kind: 'textarea' },
        { name: 'programme', label: 'Planned programme (when not listed as steps)', kind: 'textarea', wide: true },
      ],
    },
    {
      title: 'Year review',
      note: 'The conclusion for the year. Anything short of Achieved also needs what happens next before the year can be closed.',
      hideEmpty: true,
      fields: [
        { name: 'assessment', label: 'Target assessment', kind: 'select', options: [['', 'Not assessed yet'], ...Object.entries(ASSESSMENT_LABELS)] },
        { name: 'review_owner', label: 'Review owner', kind: 'text' },
        { name: 'evaluation', label: 'Management evaluation', kind: 'textarea', wide: true },
        { name: 'evidence_to_retrieve', label: 'Evidence to retrieve', kind: 'textarea' },
        { name: 'result', label: 'Result', kind: 'textarea' },
        { name: 'follow_up', label: 'What happens next', kind: 'textarea', help: 'Carried forward, changed or stopped, and why.' },
        { name: 'successor', label: 'Continued by', kind: 'select', options: [['', 'No later objective'], ...successors] },
      ],
    },
    {
      title: 'Classification',
      side: true,
      editOnly: true,
      fields: [
        { name: 'short_title', label: 'Short title', kind: 'text', help: 'Optional; used in lists and the year review.' },
        { name: 'weight', label: 'Weight (%)', kind: 'text', help: 'The weights of a year must total 100% before approval.' },
      ],
    },
    {
      title: 'Responsibility and resources',
      side: true,
      fields: [
        { name: 'responsibility', label: 'Responsibility', kind: 'text' },
        { name: 'owner', label: 'Named owner', kind: 'user' },
        { name: 'time_frame', label: 'Time frame', kind: 'text' },
        { name: 'monitoring_frequency', label: 'Monitoring frequency', kind: 'text' },
        { name: 'budget', label: 'Budget / resources', kind: 'textarea' },
      ],
    },
    {
      title: 'Basis and evidence',
      side: true,
      fields: [
        { name: 'derived_from', label: 'Derived from', kind: 'textarea', help: 'The issue (4.1), interested party need (4.2), risk or policy behind it.' },
        { name: 'legal_refs', label: 'Legal and other objectives', kind: 'textarea' },
        { name: 'risk_or_opportunity', label: 'Linked risk or opportunity', kind: 'select', options: [['', 'None'], ...risks] },
        { name: 'evidence_reference', label: 'Referenced documented evidence of review', kind: 'textarea' },
        { name: 'remark', label: 'Remark', kind: 'textarea' },
      ],
    },
  ];
}

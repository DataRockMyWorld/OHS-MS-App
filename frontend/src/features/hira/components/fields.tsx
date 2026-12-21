import type { ReactNode } from 'react';
import type { Group } from '@/features/context/components/fields';
import { EFFECT_LABELS, PROBABILITY_LABELS } from '@/features/context/types';
import { ACCEPTANCE_LABELS } from '../types';

const score = (name: string, text: string, labels: string[]) => ({
  name, label: text, kind: 'score' as const,
  options: [['', '— not scored'], ...[1, 2, 3, 4, 5].map((n) => [String(n), `${n} ${labels[n]}`])] as [string, string][],
});

/** HIRA fields as in GPS-HSF-612-001, grouped: the assessment in the main column, source and responsibility beside it. */
export function hazardGroups(areas: [string, string][], rating: (p: unknown, e: unknown) => ReactNode): Group[] {
  return [
    {
      title: 'Hazard and exposure',
      fields: [
        { name: 'activity', label: 'Activity / location', kind: 'textarea', wide: true },
        { name: 'hazard', label: 'Hazard', kind: 'textarea', wide: true, title: true },
        { name: 'hazardous_event', label: 'Event / exposure', kind: 'textarea', wide: true },
        { name: 'causes', label: 'Causes / triggers', kind: 'textarea' },
        { name: 'consequences', label: 'Human consequences', kind: 'textarea',
          help: 'The most severe credible outcome, including delayed or cumulative ill health (HSP-612 §6).' },
        { name: 'persons_exposed', label: 'Persons / functions exposed', kind: 'textarea', wide: true,
          help: 'Technicians, contractors, station attendants, customers, public … (HSP-612 §5).' },
      ],
    },
    {
      title: 'Initial risk — before the listed controls',
      fields: [score('initial_probability', 'Initial probability', PROBABILITY_LABELS), score('initial_effect', 'Initial effect', EFFECT_LABELS)],
      after: (v) => <div className="flex items-center gap-2 text-sm sm:col-span-2">Initial rating {rating(v.initial_probability, v.initial_effect)}</div>,
    },
    {
      title: 'Existing controls (reported)',
      note: 'Reported controls need verification; proposed controls do not count as implemented.',
      fields: [
        { name: 'preventive_controls', label: 'Preventive controls', kind: 'textarea', wide: true },
        { name: 'protective_controls', label: 'Protective controls', kind: 'textarea', wide: true },
      ],
    },
    {
      title: 'Residual risk — current or forecast',
      note: 'Indicative until the controls are verified. Controls usually reduce likelihood; lowering the effect needs a stated basis.',
      fields: [
        score('residual_probability', 'Residual probability', PROBABILITY_LABELS),
        score('residual_effect', 'Residual effect', EFFECT_LABELS),
        { name: 'severity_basis', label: 'Basis for a lower residual effect', kind: 'textarea', wide: true },
      ],
      after: (v) => <div className="flex items-center gap-2 text-sm sm:col-span-2">Residual rating {rating(v.residual_probability, v.residual_effect)}</div>,
    },
    {
      title: 'Additional controls / actions',
      fields: [{ name: 'further_controls', label: 'Additional controls / actions', kind: 'textarea', wide: true }],
    },
    {
      title: 'Acceptance of the residual risk (HSP-612 §7)',
      note: 'High: work must not start or continue until controls reduce it. Medium: HSE and Operations accept with interim controls. Acceptable: proceed within the assessment and SOP.',
      fields: [
        { name: 'acceptance', label: 'Decision', kind: 'select', options: [['', 'Not decided'], ...Object.entries(ACCEPTANCE_LABELS)] },
        { name: 'acceptance_note', label: 'Interim controls / conditions', kind: 'textarea' },
      ],
    },
    {
      title: 'Classification',
      side: true,
      editOnly: true,
      fields: [
        { name: 'assessment', label: 'Activity tab', kind: 'select', options: [['', 'Choose…'], ...areas] },
        { name: 'ref', label: 'Master ID', kind: 'text', help: 'Leave blank for the next GPS-HIRA number. Never reused.' },
      ],
    },
    {
      title: 'Source',
      side: true,
      fields: [
        { name: 'category', label: 'Category', kind: 'text' },
        { name: 'source_area', label: 'Source area', kind: 'text' },
        { name: 'source_ref', label: 'Source reference', kind: 'text', help: 'Location / activity code of the original assessment, e.g. S-02.' },
        { name: 'original_source', label: 'Original source', kind: 'text' },
        { name: 'previous_ref', label: 'Previous ID', kind: 'text', help: 'Entry ID before the consolidated register.' },
      ],
    },
    {
      title: 'Responsibility and review',
      side: true,
      fields: [
        { name: 'responsible_function', label: 'Action owner', kind: 'text' },
        { name: 'review_status', label: 'Status / verification', kind: 'textarea' },
        { name: 'owner', label: 'Owner (named person)', kind: 'user' },
        { name: 'review_due', label: 'Next review', kind: 'date' },
      ],
    },
  ];
}

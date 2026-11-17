import type { ReactNode } from 'react';
import type { Group } from '@/features/context/components/fields';
import { EFFECT_LABELS, PROBABILITY_LABELS } from '@/features/context/types';
import { ACCEPTANCE_LABELS } from '../types';

const score = (name: string, text: string, labels: string[]) => ({
  name, label: text, kind: 'score' as const,
  options: [['', '— not scored'], ...[1, 2, 3, 4, 5].map((n) => [String(n), `${n} ${labels[n]}`])] as [string, string][],
});

/** HIRA fields in the workbook's column order, grouped; app fields after. */
export function hazardGroups(areas: [string, string][], rating: (p: unknown, e: unknown) => ReactNode): Group[] {
  return [
    {
      title: 'Hazard',
      fields: [
        { name: 'assessment', label: 'Assessment area', kind: 'select', options: [['', 'Choose…'], ...areas] },
        { name: 'ref', label: 'Entry ID', kind: 'text', help: 'Leave blank for the next ID in the area (e.g. HO-022). Never reused.' },
        { name: 'source_ref', label: 'Ref (source)', kind: 'text', help: 'The location / activity code from the workbook, e.g. S-02.' },
        { name: 'activity', label: 'Location / activity', kind: 'textarea' },
        { name: 'hazard', label: 'Hazard', kind: 'textarea' },
        { name: 'hazardous_event', label: 'Hazardous event / exposure', kind: 'textarea' },
        { name: 'causes', label: 'Causes / triggers', kind: 'textarea' },
        { name: 'consequences', label: 'Human injury or ill-health consequences', kind: 'textarea',
          help: 'The most severe credible outcome, including delayed or cumulative ill health (HSP-612 §6).' },
        { name: 'persons_exposed', label: 'Persons exposed', kind: 'textarea',
          help: 'Technicians, contractors, station attendants, customers, public … (HSP-612 §5).' },
      ],
    },
    {
      title: 'Initial risk — before the listed controls',
      fields: [score('initial_probability', 'Initial probability', PROBABILITY_LABELS), score('initial_effect', 'Initial effect', EFFECT_LABELS)],
      after: (v) => <div className="flex items-center gap-2 text-sm sm:col-span-2">Initial rating {rating(v.initial_probability, v.initial_effect)}</div>,
    },
    {
      title: 'Existing controls',
      fields: [
        { name: 'preventive_controls', label: 'Existing preventive controls', kind: 'textarea' },
        { name: 'protective_controls', label: 'Existing protective controls', kind: 'textarea' },
      ],
    },
    {
      title: 'Residual risk — with the existing controls working',
      note: 'Indicative until the controls are verified. Proposed actions are not credited. Controls usually reduce likelihood; lowering the effect needs a stated basis.',
      fields: [
        score('residual_probability', 'Residual probability', PROBABILITY_LABELS),
        score('residual_effect', 'Residual effect', EFFECT_LABELS),
        { name: 'severity_basis', label: 'Basis for a lower residual effect', kind: 'textarea', wide: true },
      ],
      after: (v) => <div className="flex items-center gap-2 text-sm sm:col-span-2">Residual rating {rating(v.residual_probability, v.residual_effect)}</div>,
    },
    {
      title: 'Further controls and responsibility',
      fields: [
        { name: 'further_controls', label: 'Further controls / action', kind: 'textarea', wide: true },
        { name: 'responsible_function', label: 'Responsible function', kind: 'text' },
        { name: 'review_status', label: 'Review status', kind: 'textarea' },
        { name: 'owner', label: 'Owner', kind: 'user' },
        { name: 'review_due', label: 'Next review', kind: 'date' },
      ],
    },
    {
      title: 'Acceptance of the residual risk (HSP-612 §7)',
      note: 'High: work must not start or continue until controls reduce it. Medium: HSE and Operations accept with interim controls. Acceptable: proceed within the assessment and SOP.',
      fields: [
        { name: 'acceptance', label: 'Decision', kind: 'select', options: [['', 'Not decided'], ...Object.entries(ACCEPTANCE_LABELS)] },
        { name: 'acceptance_note', label: 'Interim controls / conditions', kind: 'textarea' },
      ],
    },
  ];
}

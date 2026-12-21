import { useNavigate, useSearchParams, Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowLeftIcon, CheckCircleIcon } from '@heroicons/react/24/outline';
import Button from '@/components/ui/Button';
import Input from '@/components/ui/Input';
import Select from '@/components/ui/Select';
import Textarea from '@/components/ui/Textarea';
import { Card } from '@/components/ui/Card';
import { useAuth } from '@/contexts/AuthContext';
import { useOrgUsers } from '@/features/accounts/hooks/useOrgUsers';
import { useCreateCA } from '../hooks/useCorrectiveActionMutations';
import {
  CA_SOURCE_LABELS,
  CA_SOURCE_LINK_FIELDS,
  type CAType,
  type CAPriority,
  type CASource,
  type CreateCAPayload,
  type SourceLinks,
} from '../types/ca.types';

/** Query parameters a source page passes to link the new action to its record. */
const SOURCE_PARAMS: [string, CASource][] = [
  ['investigation', 'investigation'],
  ['incident', 'incident'],
  ['risk_assessment', 'risk_assessment'],
  ['legal_review', 'legal_evaluation'],
  ['objective', 'objective'],
  ['issue', 'issue'],
  ['context_risk', 'context_risk'],
];

// ─── Schema ───────────────────────────────────────────────────────────────────

const schema = z.object({
  title: z.string().min(3, 'Title must be at least 3 characters').max(255),
  action_type: z.string().min(1, 'Please select an action type') as z.ZodType<CAType>,
  priority: z.string().min(1, 'Please select a priority') as z.ZodType<CAPriority>,
  source_type: z.string().min(1, 'Please select a source') as z.ZodType<CASource>,
  description: z.string().optional(),
  planned_action: z.string().optional(),
  target_date: z.string().optional(),
  assigned_to: z.string().optional(),
  responsibility: z.enum(['internal', 'external']),
  external_party: z.string().optional(),
  follow_up_owner: z.string().optional(),
  effectiveness_not_applicable: z.boolean(),
  effectiveness_na_reason: z.string().optional(),
}).superRefine((v, ctx) => {
  if (v.responsibility === 'external') {
    if (!v.external_party?.trim()) {
      ctx.addIssue({ code: 'custom', path: ['external_party'], message: 'Name the client or site owner responsible' });
    }
    if (!v.follow_up_owner) {
      ctx.addIssue({ code: 'custom', path: ['follow_up_owner'], message: 'Choose the GPS follow-up owner' });
    }
  }
  if (v.effectiveness_not_applicable && !v.effectiveness_na_reason?.trim()) {
    ctx.addIssue({ code: 'custom', path: ['effectiveness_na_reason'], message: 'Explain why no effectiveness review is needed' });
  }
});

type FormValues = z.infer<typeof schema>;

function SectionCard({
  step,
  title,
  description,
  children,
}: {
  step: number;
  title: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <Card>
      <div className="flex items-start gap-4 mb-6">
        <div className="flex items-center justify-center w-7 h-7 rounded-full bg-primary-50 border border-primary-100 shrink-0 mt-0.5">
          <span className="text-xs font-bold text-primary-700">{step}</span>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          {description && <p className="mt-0.5 text-xs text-slate-500">{description}</p>}
        </div>
      </div>
      {children}
    </Card>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function OpenCAPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const investigationId = searchParams.get('investigation');
  const incidentId = searchParams.get('incident');
  const { user } = useAuth();
  const { data: members = [] } = useOrgUsers();

  const createCA = useCreateCA();

  // The record this action comes from, when opened from a source page.
  const linked = SOURCE_PARAMS
    .map(([param, type]) => ({ type, id: searchParams.get(param) }))
    .find((l): l is { type: CASource; id: string } => Boolean(l.id));
  // Without a linked record only unlinked sources can be chosen; audit-finding
  // actions are raised from the finding itself.
  const sourceOptions: CASource[] = linked
    ? [linked.type]
    : ['management_review', 'other'];

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: searchParams.get('title') ?? '',
      action_type: 'corrective',
      priority: 'medium',
      source_type: linked?.type ?? 'other',
      assigned_to: user?.id ?? '',
      responsibility: 'internal',
      effectiveness_not_applicable: false,
    },
  });
  const responsibility = watch('responsibility');
  const effectivenessNA = watch('effectiveness_not_applicable');

  async function onSubmit(values: FormValues) {
    const links: SourceLinks = {};
    const linkField = CA_SOURCE_LINK_FIELDS[values.source_type];
    if (linked && linkField && linked.type === values.source_type) links[linkField] = linked.id;

    const external = values.responsibility === 'external';
    const payload: CreateCAPayload = {
      title: values.title,
      action_type: values.action_type,
      priority: values.priority,
      source_type: values.source_type,
      ...links,
      description: values.description || undefined,
      planned_action: values.planned_action || undefined,
      target_date: values.target_date || undefined,
      assigned_to: values.assigned_to || null,
      responsibility: values.responsibility,
      external_party: external ? values.external_party : '',
      follow_up_owner: external ? values.follow_up_owner || null : null,
      effectiveness_requirement: values.effectiveness_not_applicable ? 'not_applicable' : 'required',
      effectiveness_na_reason: values.effectiveness_not_applicable ? values.effectiveness_na_reason : '',
    };

    const created = await createCA.mutateAsync(payload);
    navigate(`/corrective-actions/${created.id}`);
  }

  const serverErrors = (createCA.error as { response?: { data?: Record<string, string[] | string> } } | null)
    ?.response?.data;

  const backHref = investigationId
    ? `/investigations/${investigationId}`
    : incidentId
    ? `/incidents/${incidentId}`
    : '/corrective-actions';

  const backLabel = investigationId
    ? 'Investigation'
    : incidentId
    ? 'Incident'
    : 'Corrective Actions';

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="max-w-[860px] mx-auto px-8 py-8">

        {/* Breadcrumb */}
        <div className="flex items-center gap-2 mb-6 text-sm">
          <Link
            to={backHref}
            className="flex items-center gap-1.5 text-slate-500 hover:text-slate-900 transition-colors font-medium"
          >
            <ArrowLeftIcon className="w-3.5 h-3.5" />
            {backLabel}
          </Link>
          <span className="text-slate-300">/</span>
          <span className="text-slate-400 text-xs">New Action</span>
        </div>

        {/* Page header */}
        <div className="mb-8">
          <div className="flex items-center gap-3 mb-2">
            <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-primary-700 shrink-0">
              <CheckCircleIcon className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-semibold text-slate-900 tracking-tight">Raise Corrective Action</h1>
              <p className="text-sm text-slate-500 mt-0.5">
                Completion, HSE verification and the effectiveness review are recorded as separate steps.
              </p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">

          {/* Section 1: Classification */}
          <SectionCard
            step={1}
            title="Classification"
            description="Categorise this action by type, priority, and source."
          >
            <div className="space-y-4">
              <Input
                id="title"
                label="Action Title"
                placeholder="e.g. Install machine guarding on conveyor belt"
                required
                error={errors.title?.message}
                {...register('title')}
              />

              <div className="grid grid-cols-2 gap-4">
                <Select
                  id="action_type"
                  label="Action Type"
                  required
                  error={errors.action_type?.message}
                  {...register('action_type')}
                >
                  <option value="corrective">Corrective</option>
                  <option value="preventive">Preventive</option>
                  <option value="improvement">Improvement Opportunity</option>
                </Select>

                <Select
                  id="priority"
                  label="Priority"
                  required
                  error={errors.priority?.message}
                  {...register('priority')}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </Select>
              </div>

              <Select
                id="source_type"
                label="Source"
                required
                hint={linked ? 'Linked to the record you came from.' : 'Actions from investigations, incidents, HIRA, legal evaluations and objectives are raised from that record.'}
                error={errors.source_type?.message}
                {...register('source_type')}
              >
                {sourceOptions.map((value) => (
                  <option key={value} value={value}>{CA_SOURCE_LABELS[value]}</option>
                ))}
              </Select>
            </div>
          </SectionCard>

          {/* Section 2: Description */}
          <SectionCard
            step={2}
            title="Description"
            description="Describe the nonconformity or problem this action addresses."
          >
            <Textarea
              id="description"
              label="Problem Description"
              placeholder="Describe the issue, nonconformity, or opportunity that this action addresses…"
              rows={4}
              {...register('description')}
            />
          </SectionCard>

          {/* Section 3: Planned Action */}
          <SectionCard
            step={3}
            title="Planned Action"
            description="Describe what will be done to address the problem."
          >
            <Textarea
              id="planned_action"
              label="Planned Action"
              placeholder="Describe the specific steps that will be taken to resolve this issue…"
              rows={4}
              hint="Be specific — this becomes the implementation checklist for the assignee."
              {...register('planned_action')}
            />
          </SectionCard>

          {/* Section 4: Responsibility */}
          <SectionCard
            step={4}
            title="Responsibility"
            description="Who does the work, and who at GPS follows it up."
          >
            <div className="space-y-4">
              <Select id="responsibility" label="Responsible party" required {...register('responsibility')}>
                <option value="internal">Internal (GPS)</option>
                <option value="external">External (client / site owner)</option>
              </Select>

              {responsibility === 'external' && (
                <>
                  <Input
                    id="external_party"
                    label="Client or site owner"
                    required
                    error={errors.external_party?.message}
                    {...register('external_party')}
                  />
                  <Select
                    id="follow_up_owner"
                    label="GPS follow-up owner"
                    required
                    hint="Records notifications and verifies the correction on site. Notifying the owner does not close the action."
                    error={errors.follow_up_owner?.message}
                    {...register('follow_up_owner')}
                  >
                    <option value="">Select…</option>
                    {members.map((m) => (
                      <option key={m.id} value={m.id}>{m.full_name}</option>
                    ))}
                  </Select>
                </>
              )}

              <Select id="assigned_to" label="Assigned to" {...register('assigned_to')}>
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.id} value={m.id}>{m.full_name}</option>
                ))}
              </Select>

              <Input
                id="target_date"
                label="Target Completion Date"
                type="date"
                {...register('target_date')}
              />
            </div>
          </SectionCard>

          {/* Section 5: Effectiveness */}
          <SectionCard
            step={5}
            title="Effectiveness review"
            description="After HSE verification, a review confirms the action worked."
          >
            <div className="space-y-4">
              <label className="flex items-start gap-2 text-sm text-slate-700">
                <input type="checkbox" className="mt-0.5" {...register('effectiveness_not_applicable')} />
                An effectiveness review is not applicable to this action
              </label>
              {effectivenessNA && (
                <Textarea
                  id="effectiveness_na_reason"
                  label="Why not applicable"
                  rows={2}
                  required
                  error={errors.effectiveness_na_reason?.message}
                  {...register('effectiveness_na_reason')}
                />
              )}
            </div>
          </SectionCard>

          {serverErrors && (
            <p className="text-sm text-red-700">
              {Object.values(serverErrors).flat().join(' ')}
            </p>
          )}

          {/* Actions */}
          <div className="flex items-center justify-between pt-2 pb-4">
            <Link to={backHref}>
              <Button variant="ghost" type="button" size="md">Cancel</Button>
            </Link>
            <Button
              type="submit"
              size="md"
              loading={isSubmitting || createCA.isPending}
            >
              Raise Corrective Action
            </Button>
          </div>

        </form>
      </div>
    </div>
  );
}

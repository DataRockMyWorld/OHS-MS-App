import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useJobRoles } from '@/features/accounts/hooks/useTeam';
import { useSites } from '@/features/observations/hooks/useObservations';
import { cn } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import DocumentTabs from '../components/DocumentTabs';
import { apiError, ghost, input, label, primary } from '../format';
import { useDocumentMutation, useDocuments, useDocumentSettings, useRecordClasses } from '../hooks/useDocuments';
import { CATEGORY_LABELS, DEFAULT_APPROVAL_AUTHORITY, type DocumentCategory, type DocumentWrite } from '../types';

function Field({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className={label}>{title}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-neutral-600">{hint}</span>}
    </label>
  );
}

/**
 * Register a controlled or external document. The document controller assigns
 * the permanent ID (suggested by the HSP-750 pattern) and its first draft
 * opens straight away.
 */
export default function NewDocumentPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const changeRequestId = params.get('change_request');
  const initialCategory = (params.get('category') as DocumentCategory | null) ?? 'system_procedure';
  const [form, setForm] = useState<DocumentWrite>({
    doc_number: '', title: params.get('title') ?? '', category: initialCategory, owner_role: 'HSE Manager',
    approval_authority: DEFAULT_APPROVAL_AUTHORITY[initialCategory] ?? '', audience_all: true, audience_job_roles: [],
    legacy_id: '', master_location: '', issuer: '', external_url: '', customer_project: '', parent: null, site: null,
    record_class: null,
  });
  const [clause, setClause] = useState('');
  const set = <K extends keyof DocumentWrite>(key: K, value: DocumentWrite[K]) => setForm((f) => ({ ...f, [key]: value }));
  const external = form.category === 'external';

  const { data: settings } = useDocumentSettings(true);
  const { data: jobRoles = [] } = useJobRoles();
  const { data: sites = [] } = useSites();
  const { data: recordClasses = [] } = useRecordClasses();
  const { data: parents = [] } = useDocuments({ external: '0' });
  const suggestion = useQuery({
    queryKey: ['documents', 'suggest', form.category, form.parent, clause],
    queryFn: () => documentsApi.suggestNumber({
      category: form.category, parent: form.parent ?? undefined, clause: clause || undefined,
    }),
    enabled: !external,
  });

  useEffect(() => {
    if (settings) setForm((f) => (f.review_period_months ? f : { ...f, review_period_months: settings.review_period_months }));
  }, [settings]);

  function changeCategory(category: DocumentCategory) {
    setForm((f) => ({
      ...f, category, approval_authority: DEFAULT_APPROVAL_AUTHORITY[category] ?? '',
      parent: category === 'form' ? f.parent : null,
    }));
  }

  const create = useDocumentMutation(() => documentsApi.create({
    ...form,
    change_request: changeRequestId,
    audience_job_roles: form.audience_all ? [] : form.audience_job_roles,
  }));

  function submit(e: React.FormEvent) {
    e.preventDefault();
    create.mutate(undefined, { onSuccess: (doc) => navigate(`/documents/${doc.id}`) });
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div>
        <h1 className="font-heading text-[26px] font-medium text-ink">
          {external ? 'Register external document' : 'Register document'}
        </h1>
        <p className="text-sm text-neutral-600">
          {changeRequestId
            ? 'Registering the document accepts the change request and starts the first draft.'
            : 'The ID is permanent and stays the same across revisions. The first draft (Rev 0) opens straight away.'}
        </p>
      </div>
      <DocumentTabs />

      <form onSubmit={submit} className="card p-4 sm:p-5 space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field title="Type">
            <select className={input} value={form.category} onChange={(e) => changeCategory(e.target.value as DocumentCategory)}>
              {(Object.keys(CATEGORY_LABELS) as DocumentCategory[]).map((c) => (
                <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>
              ))}
            </select>
          </Field>
          {form.category === 'form' && (
            <Field title="Belongs to" hint="The procedure or SOP the form supports; its ID follows the parent's.">
              <select className={input} value={form.parent ?? ''} onChange={(e) => set('parent', e.target.value || null)}>
                <option value="">Choose…</option>
                {parents.filter((p) => p.category !== 'form' && !p.is_withdrawn).map((p) => (
                  <option key={p.id} value={p.id}>{p.doc_number} — {p.title}</option>
                ))}
              </select>
            </Field>
          )}
          {form.category === 'system_procedure' && (
            <Field title="ISO 45001 clause (NNN)" hint="e.g. 750 for clause 7.5">
              <input className={input} inputMode="numeric" maxLength={3} value={clause}
                     onChange={(e) => setClause(e.target.value.replace(/\D/g, ''))} />
            </Field>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field title={external ? 'Reference' : 'Document ID'}
                 hint={external ? "The issuer's reference, e.g. a standard or manual number." : suggestion.data?.note || (suggestion.data?.pattern ? `Pattern ${suggestion.data.pattern}` : undefined)}>
            <div className="flex gap-2">
              <input className={cn(input, !external && 'font-mono uppercase')} required value={form.doc_number}
                     onChange={(e) => set('doc_number', e.target.value)} />
              {!external && suggestion.data?.suggestion && form.doc_number !== suggestion.data.suggestion && (
                <button type="button" className={ghost} onClick={() => set('doc_number', suggestion.data!.suggestion!)}>
                  Use {suggestion.data.suggestion}
                </button>
              )}
            </div>
          </Field>
          <Field title="Existing ID (optional)" hint="Kept as a cross-reference during transition.">
            <input className={input} value={form.legacy_id} onChange={(e) => set('legacy_id', e.target.value)} />
          </Field>
        </div>

        <Field title="Title">
          <input className={input} required maxLength={255} value={form.title} onChange={(e) => set('title', e.target.value)} />
        </Field>

        {external ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field title="Issued by" hint="Authority, customer or manufacturer">
              <input className={input} required value={form.issuer} onChange={(e) => set('issuer', e.target.value)} />
            </Field>
            <Field title="Where the current edition is kept (link, optional)">
              <input className={input} type="url" value={form.external_url} onChange={(e) => set('external_url', e.target.value)} />
            </Field>
            <Field title="Customer station (if specific)">
              <select className={input} value={form.site ?? ''} onChange={(e) => set('site', e.target.value || null)}>
                <option value="">Not station-specific</option>
                {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </Field>
            <Field title="Customer / project">
              <input className={input} value={form.customer_project} onChange={(e) => set('customer_project', e.target.value)} />
            </Field>
          </div>
        ) : (
          <Field title="Approval authority" hint="From HSP-750 §3. A different approver later needs a recorded delegation.">
            <input className={input} required value={form.approval_authority}
                   placeholder={form.category === 'functional_sop' ? 'The relevant manager, or Managing Director' : ''}
                   onChange={(e) => set('approval_authority', e.target.value)} />
          </Field>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field title={external ? 'Process owner' : 'Document owner'}>
            <input className={input} required value={form.owner_role} onChange={(e) => set('owner_role', e.target.value)} />
          </Field>
          <Field title="Review period (months)">
            <input className={input} type="number" min={1} max={60} value={form.review_period_months ?? 24}
                   onChange={(e) => set('review_period_months', Number(e.target.value))} />
          </Field>
          <Field title="Approved master location (optional)" hint="Where the signed master is kept, if outside the app.">
            <input className={input} value={form.master_location} onChange={(e) => set('master_location', e.target.value)} />
          </Field>
          <Field title="Retention of superseded revisions">
            <select className={input} value={form.record_class ?? ''} onChange={(e) => set('record_class', e.target.value || null)}>
              <option value="">Not set</option>
              {recordClasses.filter((r) => r.is_active).map((r) => (
                <option key={r.id} value={r.id}>{r.name} · {r.retention_rule}</option>
              ))}
            </select>
          </Field>
        </div>

        <fieldset className="space-y-2">
          <legend className={label}>Who uses it</legend>
          <label className="flex items-center gap-2 text-sm">
            <input type="radio" checked={form.audience_all} onChange={() => set('audience_all', true)} /> All staff
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="radio" checked={!form.audience_all} onChange={() => set('audience_all', false)} /> Members with these job roles
          </label>
          {!form.audience_all && (
            <div className="flex flex-wrap gap-3 pl-6">
              {jobRoles.filter((r) => r.is_active).map((r) => (
                <label key={r.id} className="flex items-center gap-1.5 text-sm">
                  <input type="checkbox" checked={form.audience_job_roles?.includes(r.id)}
                         onChange={(e) => set('audience_job_roles', e.target.checked
                           ? [...(form.audience_job_roles ?? []), r.id]
                           : (form.audience_job_roles ?? []).filter((x) => x !== r.id))} />
                  {r.name}
                </label>
              ))}
              {jobRoles.length === 0 && <span className="text-xs text-neutral-600">No job roles are set up.</span>}
            </div>
          )}
          <p className="text-xs text-neutral-600">The audience is notified when a revision is released.</p>
        </fieldset>

        {create.error && <p role="alert" className="text-sm text-red-700">{apiError(create.error)}</p>}
        <div className="flex gap-2.5">
          <button type="submit" className={primary} disabled={create.isPending}>Register</button>
          <Link to={external ? '/documents/register?external=1' : '/documents/register'} className={ghost}>Cancel</Link>
        </div>
      </form>
    </div>
  );
}

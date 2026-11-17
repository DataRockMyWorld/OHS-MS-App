import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { History, Missing } from '@/features/context/components/parts';
import { apiError, input, label, primary, secondary, today } from '@/features/context/format';
import { requirementGroups } from '../components/fields';
import { ApplicabilityBadge, StatusBadge } from '../components/parts';
import { useEvaluate, useRemove, useRequirement, useSave, useSources } from '../hooks';
import { STATUS_LABELS, type Kind, type RequirementDetail, type Status } from '../types';

type EvalForm = { status: Status | ''; evaluated_on: string; evidence_examined: string; coverage: string; finding: string;
  improvement: string; evidence_reference: string; next_review: string };

const HELP: Partial<Record<Status, string>> = {
  compliant: 'All applicable elements assessed are supported by suitable current evidence. A title alone is not enough '
    + 'where validity or scope must be shown; do not infer fleet-wide or both-office compliance from one sample.',
  partially_compliant: 'Part of the obligation is not met: describe the gap and raise an action. It is never counted as met.',
  non_compliant: 'An applicable obligation is not met: describe the gap, contain it and raise an action.',
  not_applicable: 'Needs the applicability decision (not applicable, with the reason) recorded first.',
};

/** Compliance evaluation (HSP-613): a dated conclusion with evidence. Earlier ones are kept. */
function Evaluations({ r, manager }: { r: RequirementDetail; manager: boolean }) {
  const evaluate = useEvaluate(r.id);
  const [form, setForm] = useState<EvalForm | null>(null);
  const field = (k: keyof EvalForm, text: string, rows = 2, help?: string) => (
    <div className="sm:col-span-2"><label className={label} htmlFor={`ev-${k}`}>{text}</label>
      <textarea id={`ev-${k}`} rows={rows} className={input} value={form![k]} onChange={(e) => setForm({ ...form!, [k]: e.target.value })} />
      {help && <p className="mt-1 text-xs text-neutral-600">{help}</p>}</div>
  );
  return (
    <section className="card p-4 sm:p-5 space-y-3 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Compliance evaluations</p>
        {manager && !form && (
          <button type="button" className="link" onClick={() => setForm({ status: '', evaluated_on: today(), evidence_examined: '', coverage: '',
            finding: '', improvement: '', evidence_reference: '', next_review: '' })}>Record an evaluation</button>
        )}
      </div>
      {form && (
        <form className="grid gap-3 rounded border border-divider bg-canvas/50 p-3 sm:grid-cols-2" onSubmit={(e) => {
          e.preventDefault();
          evaluate.mutate({ ...form, next_review: form.next_review || null }, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor="ev-status">Conclusion</label>
            <select id="ev-status" className={input} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as Status })}>
              <option value="">Choose…</option>
              {(['compliant', 'partially_compliant', 'non_compliant', 'not_applicable'] as Status[]).map((s) => <option key={s} value={s}>{STATUS_LABELS[s]}</option>)}
            </select></div>
          <div><label className={label} htmlFor="ev-on">Evaluated on</label>
            <input id="ev-on" type="date" className={input} max={today()} value={form.evaluated_on} onChange={(e) => setForm({ ...form, evaluated_on: e.target.value })} /></div>
          {form.status && HELP[form.status] && <p className="text-xs text-neutral-700 sm:col-span-2">{HELP[form.status]}</p>}
          {field('evidence_examined', 'Evidence examined', 2, r.required_evidence ? `Required: ${r.required_evidence}` : undefined)}
          {field('coverage', 'Sample and locations covered', 1, 'e.g. 4 of 6 vehicles; Accra office only. State the limits.')}
          {field('finding', 'Finding / gap')}
          {field('improvement', 'Opportunity for improvement (never replaces Noncompliant)', 1)}
          <div><label className={label} htmlFor="ev-ref">Evidence reference</label>
            <input id="ev-ref" className={input} value={form.evidence_reference} onChange={(e) => setForm({ ...form, evidence_reference: e.target.value })} /></div>
          <div><label className={label} htmlFor="ev-next">Next review</label>
            <input id="ev-next" type="date" className={input} value={form.next_review} onChange={(e) => setForm({ ...form, next_review: e.target.value })} />
            <p className="mt-1 text-xs text-neutral-600">Blank: six months later. Bring forward for deadlines or prior gaps.</p></div>
          {evaluate.error && <p role="alert" className="text-red-700 sm:col-span-2">{apiError(evaluate.error)}</p>}
          <div className="flex gap-2 sm:col-span-2"><button className={primary} disabled={evaluate.isPending || !form.status}>Save evaluation</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      {r.evaluations.length === 0 ? (
        <p className="text-neutral-600">Not evaluated yet. A blank or unverified compliance field is never treated as compliant.</p>
      ) : (
        <ol className="space-y-2">
          {r.evaluations.map((e, i) => (
            <li key={e.id} className={i ? 'border-t border-divider pt-2 text-neutral-700' : ''}>
              <p className="flex flex-wrap items-center gap-2">
                <StatusBadge status={e.status} label={e.status_display} />
                <span>{formatDate(e.evaluated_on)} · {e.evaluator}</span>
                <span className="text-xs text-neutral-500">{e.number}{e.from_import && ' · from workbook import'}{i === 0 ? ' · latest' : ''}</span>
              </p>
              {e.evidence_examined && <p className="mt-1"><span className="text-neutral-500">Evidence:</span> {e.evidence_examined}</p>}
              {e.evidence_reference && <p><span className="text-neutral-500">Reference:</span> {e.evidence_reference}</p>}
              {e.coverage && <p><span className="text-neutral-500">Coverage:</span> {e.coverage}</p>}
              {e.finding && <p><span className="text-neutral-500">Finding:</span> {e.finding}</p>}
              {e.improvement && <p><span className="text-neutral-500">Improvement:</span> {e.improvement}</p>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/** One obligation or other requirement: the workbook row, its evaluations, renewals, decisions, actions and history. */
export default function RequirementPage() {
  const { id } = useParams();
  const [search] = useSearchParams();
  const creating = !id;
  const navigate = useNavigate();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data: r, isLoading } = useRequirement(id);
  const { data: sources = [] } = useSources();
  const save = useSave('requirements');
  const remove = useRemove('requirements');
  const kind: Kind = r?.kind ?? (search.get('kind') === 'other' ? 'other' : 'legal');
  const groups = useMemo(() => requirementGroups(kind, sources.map((s) => [s.id, `${s.code} · ${s.title}`])), [kind, sources]);
  const [editing, setEditing] = useState(creating);
  const [values, setValues] = useState<Values>({});

  useEffect(() => {
    if (creating) setValues({ ...toValues({ applicability: 'to_validate', priority: 'to_prioritise' }, groups), source: search.get('source') ?? '' });
    else if (r) setValues({ ...toValues(r as unknown as Record<string, unknown>, groups), source: r.source?.id ?? '' });
    // values come from the entry; groups only change their option labels
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [r, creating]);

  if (!creating && isLoading) return <p className="px-8 py-8 text-sm text-neutral-600">Loading…</p>;
  if (!creating && !r) return <p className="px-8 py-8 text-sm text-neutral-600">Not found.</p>;

  const submit = () => save.mutate({ id, data: { ...toPayload(values, groups), kind, source: values.source || null } }, {
    onSuccess: (saved) => {
      setEditing(false);
      if (creating) navigate(`/legal/${saved.id}`, { replace: true });
    },
  });
  const display = r ? { ...r, source: r.source?.id ?? '' } as unknown as Record<string, unknown> : undefined;
  const back = `/legal${kind === 'other' ? '?tab=other' : ''}`;

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={back} className="link text-sm">← Legal register</Link>
          <h1 className="mt-1 font-heading text-[26px] font-medium text-ink">
            {creating ? (kind === 'other' ? 'New other requirement' : 'New legal obligation') : `${r!.ref} · ${r!.theme || r!.party || r!.requirement.slice(0, 60)}`}
          </h1>
          {r && (
            <p className="text-sm text-neutral-600">
              {r.source ? <>{r.source.title}{r.source.citation && ` (${r.source.citation})`}{r.clause && ` · ${r.clause}`}</> : `${r.party}${r.source_type ? ` · ${r.source_type}` : ''}`}
            </p>
          )}
        </div>
        {manager && !editing && r && (
          <div className="flex gap-2">
            <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
            <button type="button" className={secondary} onClick={() => {
              if (window.confirm(`Delete ${r.ref}? It stays in the history and its ID is never reused.`)) {
                remove.mutate(r.id, { onSuccess: () => navigate(back) });
              }
            }}>Delete</button>
          </div>
        )}
      </div>
      {remove.error && <p role="alert" className="text-sm text-red-700">{apiError(remove.error)}</p>}
      {r && <Missing items={r.missing} procedure="GPS-HSP-613" />}

      {r && !editing && (
        <div className="card p-4 sm:p-5 flex flex-wrap gap-x-8 gap-y-3">
          <div><p className="text-xs text-neutral-600">Compliance status</p>
            <p className="mt-0.5"><StatusBadge status={r.status} label={r.status_display} /></p>
            {r.last_assessed && <p className="text-xs text-neutral-600">{formatDate(r.last_assessed)} · {r.evidence_verified_by}</p>}</div>
          <div><p className="text-xs text-neutral-600">Applicability</p>
            <p className="mt-0.5"><ApplicabilityBadge value={r.applicability} label={r.applicability_display} /></p>
            {r.proposed_applicability_display && <p className="text-xs text-neutral-600">proposed: {r.proposed_applicability_display}</p>}</div>
          <div><p className="text-xs text-neutral-600">Next review</p>
            <p className="text-sm">{r.review_due ? formatDate(r.review_due) : '—'}</p></div>
          <div><p className="text-xs text-neutral-600">Priority</p><p className="text-sm">{r.priority_display}</p></div>
          {['partially_compliant', 'non_compliant'].includes(r.status) && (
            <p className="w-full rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">
              Not met. Contain the exposure, raise an action, and stop or restrict affected work where mandatory controls or
              authorisation are missing (HSP-613). Open actions do not establish compliance.
            </p>
          )}
        </div>
      )}

      <EntryFields groups={groups} entry={display} values={values} editing={editing}
                   onChange={(name, v) => setValues((prev) => ({ ...prev, [name]: v }))} />

      {editing && (
        <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-2 border-t border-divider bg-canvas/95 px-4 py-3 lg:static lg:mx-0 lg:border-0 lg:bg-transparent lg:p-0">
          <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add to register' : 'Save changes'}</button>
          <button type="button" className={secondary} onClick={() => (creating ? navigate(back) : setEditing(false))}>Cancel</button>
          {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
        </div>
      )}

      {r && !editing && (
        <>
          <Evaluations r={r} manager={manager} />
          <section className="card p-4 sm:p-5 space-y-2 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <p className="kicker">Tracked actions</p>
              {hasCapability(user, 'actions.raise') && (
                <Link className="link" to={`/corrective-actions/new?legal_review=${r.id}`}>Raise an action</Link>
              )}
            </div>
            {r.actions.length ? (
              <ul className="divide-y divide-divider">
                {r.actions.map((x) => (
                  <li key={x.id} className="flex flex-wrap justify-between gap-2 py-2">
                    <Link className="link" to={`/corrective-actions/${x.id}`}>{x.reference_number} {x.title}</Link>
                    <span className="text-xs text-neutral-600">{x.source_reference && `${x.source_reference} · `}{x.status_display}{x.target_date && ` · due ${formatDate(x.target_date)}`}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-neutral-600">None yet. Close only after implementation and effectiveness are verified against the obligation.</p>}
          </section>
          {(r.renewals.length > 0 || r.decisions.length > 0) && (
            <section className="card p-4 sm:p-5 grid gap-4 text-sm sm:grid-cols-2">
              <div><p className="kicker mb-1">Renewals</p>
                {r.renewals.length ? r.renewals.map((x) => (
                  <p key={x.id}><Link className="link" to={`/legal/renewals/${x.id}`}>{x.ref}</Link> {x.document_type} · {x.asset}
                    <span className="ml-1 text-xs text-neutral-600">{x.alert_display}</span></p>
                )) : <p className="text-neutral-600">None.</p>}</div>
              <div><p className="kicker mb-1">Applicability decisions</p>
                {r.decisions.length ? r.decisions.map((d) => (
                  <p key={d.id}><Link className="link" to={`/legal/decisions/${d.id}`}>{d.ref}</Link> {d.question}
                    <span className="ml-1 text-xs text-neutral-600">{d.outcome || 'not decided'}</span></p>
                )) : <p className="text-neutral-600">None.</p>}</div>
            </section>
          )}
          {r.source_detail && (
            <section className="card p-4 sm:p-5 space-y-1 text-sm">
              <p className="kicker">Legal source</p>
              <p><Link className="link" to={`/legal/sources/${r.source_detail.id}`}>{r.source_detail.code}</Link> {r.source_detail.title}
                {r.source_detail.citation && ` (${r.source_detail.citation})`} · {r.source_detail.status} · {r.source_detail.verification}</p>
              {r.source_detail.note && <p className="text-neutral-700">{r.source_detail.note}</p>}
              {r.source_detail.url && <a className="link break-all" href={r.source_detail.url} target="_blank" rel="noreferrer">{r.source_detail.url}</a>}
            </section>
          )}
          <History events={r.history} />
        </>
      )}
    </div>
  );
}

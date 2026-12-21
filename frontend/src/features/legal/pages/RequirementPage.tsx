import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { History } from '@/features/context/components/parts';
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

  if (!creating && isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (!creating && !r) return <p className="px-4 py-8 text-sm text-neutral-700 lg:px-8">This entry isn’t available. <Link to="/legal" className="link">Back to the legal register</Link></p>;

  const submit = () => save.mutate({ id, data: { ...toPayload(values, groups), kind, source: values.source || null } }, {
    onSuccess: (saved) => {
      setEditing(false);
      if (creating) navigate(`/legal/${saved.id}`, { replace: true });
    },
  });
  const display = r ? { ...r, source: r.source?.id ?? '' } as unknown as Record<string, unknown> : undefined;
  const back = `/legal${kind === 'other' ? '?tab=other' : ''}`;

  const fields = { groups, entry: display, values, editing, onChange: (name: string, v: unknown) => setValues((prev) => ({ ...prev, [name]: v })) };
  const cancel = () => {
    save.reset();
    if (creating) { navigate(back); return; }
    setValues({ ...toValues(r as unknown as Record<string, unknown>, groups), source: r!.source?.id ?? '' });
    setEditing(false);
  };
  const buttons = editing ? (
    <>
      <button type="button" className={secondary} onClick={cancel}>Cancel</button>
      <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add to register' : 'Save changes'}</button>
    </>
  ) : manager && r ? (
    <>
      <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
      <button type="button" className={secondary} disabled={remove.isPending} onClick={() => {
        if (window.confirm(`Delete ${r.ref}? It stays in the history and its ID is never reused.`)) {
          remove.mutate(r.id, { onSuccess: () => navigate(back) });
        }
      }}>Delete</button>
    </>
  ) : null;

  return (
    <EntryLayout back={[back, 'Legal register']} editing={editing} buttons={buttons} errors={[remove.error, save.error]}
      eyebrow={r ? r.ref : 'New'} missing={r?.missing}
      hint={creating ? 'The ID is given when you add it, if left blank.' : 'Every change is kept in the history.'}
      title={r ? r.theme || r.party || r.ref : kind === 'other' ? 'New other requirement' : 'New legal obligation'}
      subtitle={r && (r.source
        ? <><Link className="link" to={`/legal/sources/${r.source.id}`}>{r.source.title}</Link>{r.source.citation && ` (${r.source.citation})`}{r.clause && ` · ${r.clause}`}</>
        : r.source_type)}
      chips={r && (
        <>
          <StatusBadge status={r.status} label={r.status_display} />
          {r.last_assessed && <span className="text-neutral-600">{formatDate(r.last_assessed)}{r.evidence_verified_by && ` · ${r.evidence_verified_by}`}</span>}
          <ApplicabilityBadge value={r.applicability} label={r.applicability_display} />
          <span className={`${CHIP} border-neutral-400 text-neutral-700`}>{r.priority === 'to_prioritise' ? r.priority_display : `Priority: ${r.priority_display}`}</span>
          {r.review_due && <span className="text-neutral-600">Next review {formatDate(r.review_due)}</span>}
        </>
      )}
      notice={r && ['partially_compliant', 'non_compliant'].includes(r.status)
        && 'Not met. Contain the exposure, raise an action, and stop or restrict affected work where mandatory controls or authorisation are missing (HSP-613). Open actions do not establish compliance.'}
      main={<>
        <EntryFields {...fields} place="main" />
        {r && !editing && <Evaluations r={r} manager={manager} />}
      </>}
      side={<>
        <EntryFields {...fields} place="side" />
        {r && !editing && (
          <>
            <section className="card space-y-3 p-4 text-sm sm:p-5">
              <div className="flex items-baseline justify-between gap-2">
                <p className="kicker">Tracked actions</p>
                {hasCapability(user, 'actions.raise') && <Link className="link" to={`/corrective-actions/new?legal_review=${r.id}`}>Raise an action</Link>}
              </div>
              {r.actions.length ? (
                <ul className="divide-y divide-divider">
                  {r.actions.map((x) => (
                    <li key={x.id} className="py-2">
                      <Link className="link" to={`/corrective-actions/${x.id}`}>{x.reference_number}</Link> {x.title}
                      <span className="block text-xs text-neutral-600">{x.source_reference && `${x.source_reference} · `}{x.status_display}{x.target_date && ` · due ${formatDate(x.target_date)}`}</span>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-neutral-600">None yet.</p>}
            </section>
            {(r.renewals.length > 0 || r.decisions.length > 0) && (
              <section className="card space-y-3 p-4 text-sm sm:p-5">
                <p className="kicker">Renewals and decisions</p>
                <ul className="space-y-2">
                  {r.renewals.map((x) => (
                    <li key={x.id}><Link className="link" to={`/legal/renewals/${x.id}`}>{x.ref}</Link> {[x.document_type, x.asset].filter(Boolean).join(' · ')}
                      <span className="block text-xs text-neutral-600">{x.alert_display}</span></li>
                  ))}
                  {r.decisions.map((d) => (
                    <li key={d.id}><Link className="link" to={`/legal/decisions/${d.id}`}>{d.ref}</Link> {d.question}
                      <span className="block text-xs text-neutral-600">{d.outcome || 'Not decided'}</span></li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </>}
      history={r && !editing && <History events={r.history} />}
    />
  );
}

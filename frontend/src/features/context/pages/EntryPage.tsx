import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn, formatDate } from '@/lib/utils';
import { apiError, input, label, primary, secondary, today } from '../format';
import {
  useDeleteEntry, useEntry, useMatrix, useRecordQuarter, useRecordResidual, useRegister, useSaveEntry,
} from '../hooks/useContext';
import { EntryFields } from '../components/EntryForm';
import { ISSUE_GROUPS, PARTY_GROUPS, riskGroups, toPayload, toValues, type Values } from '../components/fields';
import { History, RatingChip } from '../components/parts';
import { EFFECTIVENESS_LABELS, EFFECT_LABELS, PROBABILITY_LABELS, type Rating, type ContextRegister, type Risk } from '../types';

const TITLES: Record<ContextRegister, string> = { issues: 'Issue', parties: 'Interested party', risks: 'Risk & opportunity entry' };

/** Live band for a pair of scores, from the organization's matrix. */
function useRatingFor() {
  const { data } = useMatrix();
  return (p: unknown, e: unknown): Rating | null => {
    const pn = Number(p), en = Number(e);
    if (!data || !pn || !en) return null;
    const code = data.cells.find((c) => c.probability === pn && c.effect === en)?.band;
    const band = data.bands.find((b) => b.code === code);
    return band ? { probability: pn, effect: en, score: pn * en, band: band.code, label: band.label, tone: band.tone } : null;
  };
}

function SourcePicker({ values, onChange }: { values: Values; onChange: (name: string, v: unknown) => void }) {
  const { data: issues = [] } = useRegister('issues');
  const { data: parties = [] } = useRegister('parties');
  const kind = values.source_issue ? 'issue' : values.source_party ? 'party' : (values._source_kind as string) ?? '';
  return (
    <section className="card p-4 sm:p-5 grid gap-3 sm:grid-cols-2">
      <p className="kicker sm:col-span-2">Source (4.1 issue or 4.2 interested party)</p>
      <div>
        <label className={label} htmlFor="src-kind">Comes from</label>
        <select id="src-kind" className={input} value={kind} onChange={(e) => {
          onChange('_source_kind', e.target.value);
          onChange('source_issue', '');
          onChange('source_party', '');
        }}>
          <option value="">No source (other risk or opportunity)</option>
          <option value="issue">An internal or external issue</option>
          <option value="party">An interested party</option>
        </select>
      </div>
      {kind === 'issue' && (
        <div><label className={label} htmlFor="src-issue">Issue</label>
          <select id="src-issue" className={input} value={String(values.source_issue ?? '')} onChange={(e) => onChange('source_issue', e.target.value)}>
            <option value="">Choose…</option>
            {issues.map((i) => <option key={i.id} value={i.id}>{i.ref} {i.description.slice(0, 80)}</option>)}
          </select></div>
      )}
      {kind === 'party' && (
        <div><label className={label} htmlFor="src-party">Interested party</label>
          <select id="src-party" className={input} value={String(values.source_party ?? '')} onChange={(e) => onChange('source_party', e.target.value)}>
            <option value="">Choose…</option>
            {parties.map((p) => <option key={p.id} value={p.id}>{p.ref} {p.name.slice(0, 80)}</option>)}
          </select></div>
      )}
    </section>
  );
}

function Quarters({ entry, manager }: { entry: Risk; manager: boolean }) {
  const record = useRecordQuarter(entry.id);
  const thisYear = new Date().getFullYear();
  const thisQuarter = Math.floor(new Date().getMonth() / 3) + 1;
  const [year, setYear] = useState(thisYear);
  const [form, setForm] = useState<{ quarter: number; rating: string; evidence: string; reviewed_on: string } | null>(null);
  const byKey = new Map(entry.quarters.map((q) => [`${q.year}-${q.quarter}`, q]));
  return (
    <section className="card p-4 sm:p-5 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="kicker">Evaluation of actions for effectiveness (HSP-610 §10)</p>
        <select className={cn(input, 'w-auto py-1')} value={year} onChange={(e) => setYear(Number(e.target.value))} aria-label="Year">
          {[thisYear, thisYear - 1, thisYear - 2].map((y) => <option key={y}>{y}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[1, 2, 3, 4].map((q) => {
          const review = byKey.get(`${year}-${q}`);
          const future = year > thisYear || (year === thisYear && q > thisQuarter);
          return (
            <div key={q} className="rounded border border-divider p-2.5 text-sm">
              <p className="text-xs text-neutral-600">Q{q} {year}</p>
              {review ? (
                <>
                  <p className="font-semibold">{review.rating_display}</p>
                  {review.evidence && <p className="mt-0.5 line-clamp-3 text-xs text-neutral-700">{review.evidence}</p>}
                  <p className="mt-0.5 text-xs text-neutral-500">{review.reviewed_by}{review.reviewed_on ? `, ${formatDate(review.reviewed_on)}` : ''}</p>
                </>
              ) : <p className="text-neutral-500">{future ? 'Not started' : 'Not reviewed'}</p>}
              {manager && !future && (
                <button type="button" className="link mt-1 text-xs"
                        onClick={() => setForm({ quarter: q, rating: review?.rating ?? 'effective', evidence: review?.evidence ?? '', reviewed_on: today() })}>
                  {review ? 'Change' : 'Record'}
                </button>
              )}
            </div>
          );
        })}
      </div>
      {form && (
        <form className="grid gap-3 border-t border-divider pt-3 sm:grid-cols-3" onSubmit={(e) => {
          e.preventDefault();
          record.mutate({ year, ...form, reviewed_on: form.reviewed_on || null }, { onSuccess: () => setForm(null) });
        }}>
          <p className="text-sm font-semibold sm:col-span-3">Q{form.quarter} {year}</p>
          <div><label className={label} htmlFor="q-rating">Actions were</label>
            <select id="q-rating" className={input} value={form.rating} onChange={(e) => setForm({ ...form, rating: e.target.value })}>
              {Object.entries(EFFECTIVENESS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></div>
          <div><label className={label} htmlFor="q-date">Reviewed on</label>
            <input id="q-date" type="date" className={input} value={form.reviewed_on} max={today()} onChange={(e) => setForm({ ...form, reviewed_on: e.target.value })} /></div>
          <div className="sm:col-span-3"><label className={label} htmlFor="q-evidence">What was found (evidence)</label>
            <textarea id="q-evidence" rows={2} className={input} value={form.evidence} onChange={(e) => setForm({ ...form, evidence: e.target.value })} />
            <p className="mt-1 text-xs text-neutral-600">Attendance, a purchase or a warning shows an activity, not that the risk has reduced (HSP-610 §10).</p></div>
          {record.error && <p role="alert" className="text-sm text-red-700 sm:col-span-3">{apiError(record.error)}</p>}
          <div className="flex gap-2 sm:col-span-3"><button className={primary} disabled={record.isPending}>Save</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
    </section>
  );
}

function Residual({ entry, manager }: { entry: Risk; manager: boolean }) {
  const save = useRecordResidual(entry.id);
  const [form, setForm] = useState<{ probability: string; effect: string; basis: string; assessed_on: string } | null>(null);
  return (
    <section className="card p-4 sm:p-5 space-y-2 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Verified residual risk (HSP-610 §7)</p>
        {manager && !form && entry.risk && (
          <button type="button" className="link text-sm" disabled={!entry.quarters.length}
                  title={entry.quarters.length ? undefined : 'Record a quarterly effectiveness review first'}
                  onClick={() => setForm({ probability: '', effect: '', basis: '', assessed_on: today() })}>Reassess</button>
        )}
      </div>
      {entry.residual ? (
        <p><RatingChip rating={entry.residual} /> assessed {formatDate(entry.residual_assessed_on)} by {entry.residual_assessed_by}.
          <span className="block text-xs text-neutral-600">{entry.residual_basis}</span></p>
      ) : <p className="text-neutral-600">Not verified yet. Reassess only after implementation evidence and effectiveness are checked.</p>}
      {form && (
        <form className="grid gap-3 border-t border-divider pt-3 sm:grid-cols-3" onSubmit={(e) => {
          e.preventDefault();
          save.mutate({ ...form, probability: Number(form.probability), effect: Number(form.effect) }, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor="r-p">Probability</label>
            <select id="r-p" className={input} value={form.probability} onChange={(e) => setForm({ ...form, probability: e.target.value })} required>
              <option value="">—</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} {PROBABILITY_LABELS[n]}</option>)}
            </select></div>
          <div><label className={label} htmlFor="r-e">Likely effect</label>
            <select id="r-e" className={input} value={form.effect} onChange={(e) => setForm({ ...form, effect: e.target.value })} required>
              <option value="">—</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} {EFFECT_LABELS[n]}</option>)}
            </select></div>
          <div><label className={label} htmlFor="r-on">Assessed on</label>
            <input id="r-on" type="date" className={input} value={form.assessed_on} max={today()} onChange={(e) => setForm({ ...form, assessed_on: e.target.value })} /></div>
          <div className="sm:col-span-3"><label className={label} htmlFor="r-basis">Implementation and effectiveness evidence</label>
            <textarea id="r-basis" rows={2} className={input} value={form.basis} onChange={(e) => setForm({ ...form, basis: e.target.value })} /></div>
          {save.error && <p role="alert" className="text-sm text-red-700 sm:col-span-3">{apiError(save.error)}</p>}
          <div className="flex gap-2 sm:col-span-3"><button className={primary} disabled={save.isPending}>Save</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
    </section>
  );
}

/** One register entry: read, edit (HSE), and for risk entries the effectiveness reviews and actions. */
export default function EntryPage({ register }: { register: ContextRegister }) {
  const { id } = useParams();
  const [search] = useSearchParams();
  const creating = !id;
  const navigate = useNavigate();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data: entry, isLoading } = useEntry(register, id);
  const save = useSaveEntry(register);
  const remove = useDeleteEntry(register);
  const ratingFor = useRatingFor();
  const groups = useMemo(() => register === 'issues' ? ISSUE_GROUPS : register === 'parties' ? PARTY_GROUPS
    : riskGroups((p, e) => <RatingChip rating={ratingFor(p, e)} />), [register, ratingFor]);
  const [editing, setEditing] = useState(creating);
  const [values, setValues] = useState<Values>({});

  useEffect(() => {
    if (creating) {
      const v = toValues(register === 'risks' ? { status: 'open' } : { scope: 'internal', status: 'open' }, groups);
      // "Assess it (6.1)" from an issue or party opens with that source chosen.
      if (register === 'risks') {
        v.source_issue = search.get('issue') ?? '';
        v.source_party = search.get('party') ?? '';
      }
      setValues(v);
    } else if (entry) {
      const v = toValues(entry as unknown as Record<string, unknown>, groups);
      if (register === 'risks') {
        const src = (entry as unknown as Risk).source;
        v.source_issue = src?.kind === 'issue' ? src.id : '';
        v.source_party = src?.kind === 'party' ? src.id : '';
      }
      setValues(v);
    }
    // groups depends on the matrix only for display; values come from the entry
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entry, creating, register]);

  if (!creating && isLoading) return <p className="px-8 py-8 text-sm text-neutral-600">Loading…</p>;
  if (!creating && !entry) return <p className="px-8 py-8 text-sm text-neutral-600">Not found.</p>;

  const change = (name: string, v: unknown) => setValues((prev) => ({ ...prev, [name]: v }));
  const submit = () => {
    const payload = toPayload(values, groups);
    if (register === 'risks') {
      payload.source_issue = values.source_issue || null;
      payload.source_party = values.source_party || null;
    }
    save.mutate({ id, data: payload }, {
      onSuccess: (saved) => {
        setEditing(false);
        if (creating) navigate(`/context/${register}/${saved.id}`, { replace: true });
      },
    });
  };
  const back = register === 'risks' ? '/context/risks' : `/context?tab=${register}`;
  const risk = register === 'risks' && entry ? (entry as unknown as Risk) : null;
  const heading = creating ? `New ${TITLES[register].toLowerCase()}` : `${entry!.ref} · ${TITLES[register]}`;

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={back} className="link text-sm">← {register === 'issues' ? 'Issues' : register === 'parties' ? 'Interested parties' : 'Risks & opportunities'}</Link>
          <h1 className="mt-1 font-heading text-[26px] font-medium text-ink">{heading}</h1>
          {entry && entry.missing.length > 0 && (
            <p className="text-sm text-amber-800">Still to complete (GPS-HSP-400): {entry.missing.join(', ')}.</p>
          )}
          {risk?.source && (
            <p className="text-sm text-neutral-600">From {risk.source.kind === 'issue' ? 'issue' : 'interested party'}{' '}
              <Link className="link" to={`/context/${risk.source.kind === 'issue' ? 'issues' : 'parties'}/${risk.source.id}`}>{risk.source.ref}</Link>{' '}
              {risk.source.label.slice(0, 100)}</p>
          )}
          {entry && 'risk_entry' in entry && entry.risk_entry && (
            <p className="text-sm text-neutral-600">Risk & opportunity entry: <Link className="link" to={`/context/risks/${entry.risk_entry.id}`}>{entry.risk_entry.ref}</Link></p>
          )}
          {entry && 'risk_entry' in entry && !entry.risk_entry && manager && register !== 'risks' && (
            <p className="text-sm text-neutral-600">No risk & opportunity entry yet. <Link className="link" to={`/context/risks/new?${register === 'issues' ? 'issue' : 'party'}=${entry.id}`}>Assess it (6.1)</Link></p>
          )}
        </div>
        {manager && !editing && entry && (
          <div className="flex gap-2">
            <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
            <button type="button" className={secondary} onClick={() => {
              if (window.confirm(`Delete ${entry.ref}? It stays in the history and its ref is never reused.`)) {
                remove.mutate(entry.id, { onSuccess: () => navigate(back) });
              }
            }}>Delete</button>
          </div>
        )}
      </div>
      {remove.error && <p role="alert" className="text-sm text-red-700">{apiError(remove.error)}</p>}

      {risk && !editing && (
        <div className="flex flex-wrap gap-3 text-sm">
          <span>Current <RatingChip rating={risk.rating} /></span>
          <span>Predicted <RatingChip rating={risk.predicted} /></span>
          <span>Verified residual <RatingChip rating={risk.residual} /></span>
        </div>
      )}

      {register === 'risks' && editing && <SourcePicker values={values} onChange={change} />}
      <EntryFields groups={groups} entry={entry as unknown as Record<string, unknown>} values={values} onChange={change} editing={editing} />

      {editing && (
        <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-2 border-t border-divider bg-canvas/95 px-4 py-3 lg:static lg:mx-0 lg:border-0 lg:bg-transparent lg:p-0">
          <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add to register' : 'Save changes'}</button>
          <button type="button" className={secondary} onClick={() => (creating ? navigate(back) : setEditing(false))}>Cancel</button>
          {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
        </div>
      )}

      {risk && !editing && (
        <>
          <Quarters entry={risk} manager={manager} />
          <Residual entry={risk} manager={manager} />
          <section className="card p-4 sm:p-5 space-y-2 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <p className="kicker">Tracked actions</p>
              {hasCapability(user, 'actions.raise') && (
                <Link className="link" to={`/corrective-actions/new?context_risk=${risk.id}`}>Raise an action</Link>
              )}
            </div>
            <p className="text-xs text-neutral-600">Each action needs an owner, due date and effectiveness measure (HSP-610 §9).</p>
            {entry && 'actions' in entry && entry.actions?.length ? (
              <ul className="divide-y divide-divider">
                {entry.actions.map((a) => (
                  <li key={a.id} className="flex flex-wrap justify-between gap-2 py-2">
                    <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number} {a.title}</Link>
                    <span className="text-xs text-neutral-600">{a.status_display}{a.target_date && ` · due ${formatDate(a.target_date)}`}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-neutral-600">None yet. The planned actions above are text from the register until raised here.</p>}
          </section>
        </>
      )}
      {entry && !editing && <History events={entry.history} />}
    </div>
  );
}

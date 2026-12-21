import { useEffect, useMemo, useState, type ReactNode } from 'react';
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
import {
  EFFECTIVENESS_LABELS, EFFECT_LABELS, PROBABILITY_LABELS, type ContextRegister, type Issue, type Party, type Rating, type Risk,
  type WithHistory,
} from '../types';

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
    <section className="card p-4 sm:p-5 grid gap-3">
      <p className="kicker">Source (4.1 issue or 4.2 interested party)</p>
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

const CHIP = 'inline-flex items-center rounded-sm border px-2 py-0.5 text-xs';
const NEUTRAL_CHIP = `${CHIP} border-neutral-400 text-neutral-700`;
const STATUS_CHIP: Record<string, string> = {
  open: `${CHIP} border-accent-400 bg-accent-100 text-accent-800`,
  closed: `${CHIP} border-emerald-600 bg-emerald-50 text-emerald-900`,
  na: NEUTRAL_CHIP,
};
const REGISTER_DOC: Record<ContextRegister, string> = { issues: 'GPS-HSF-410-001', parties: 'GPS-HSF-420-001', risks: 'GPS-HSF-610-001' };
const LIST_NAME: Record<ContextRegister, string> = { issues: 'Issues', parties: 'Interested parties', risks: 'Risks & opportunities' };

type AnyEntry = WithHistory<Issue | Party | Risk>;

function headline(register: ContextRegister, entry: AnyEntry): string {
  if (register === 'issues') return (entry as Issue).description;
  if (register === 'parties') return (entry as Party).name;
  const r = entry as Risk;
  return r.risk || r.opportunity || 'Risk & opportunity entry';
}

/** Ref, the entry's own words as the title, and its classification as chips (documents detail pattern). */
function EntryHeader({ register, entry, actions }: { register: ContextRegister; entry: AnyEntry | null; actions: ReactNode }) {
  const issue = register === 'issues' && entry ? (entry as Issue) : null;
  const party = register === 'parties' && entry ? (entry as Party) : null;
  const risk = register === 'risks' && entry ? (entry as Risk) : null;
  const scope = issue?.scope ?? party?.scope ?? risk?.source?.scope;
  const status = issue ?? risk;
  return (
    <header className="card space-y-3 px-5 py-5 lg:px-7">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="font-mono text-[12px] font-semibold text-neutral-600">
          {entry ? entry.ref : 'New'}<span className="font-normal"> · {TITLES[register]} · {REGISTER_DOC[register]}</span>
        </p>
        <div className="flex gap-2">{actions}</div>
      </div>
      <h1 className="font-heading text-[24px] font-medium leading-snug text-ink lg:text-[26px]">
        {entry ? headline(register, entry) : `New ${TITLES[register].toLowerCase()}`}
      </h1>
      {entry && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {status && <span className={STATUS_CHIP[status.status] ?? NEUTRAL_CHIP}>{status.status_display}</span>}
          {scope && <span className={NEUTRAL_CHIP}>{scope === 'internal' ? 'Internal' : 'External'}</span>}
          {issue?.swot && <span className={NEUTRAL_CHIP}>{issue.swot_display}</span>}
          {party?.priority && <span className={NEUTRAL_CHIP}>{party.priority_display}</span>}
          {party && <span className={party.legal_verified ? `${CHIP} border-emerald-600 bg-emerald-50 text-emerald-900` : NEUTRAL_CHIP}>
            {party.legal_verified ? 'Legal applicability verified' : 'Legal applicability to verify'}</span>}
          {risk && <><RatingChip rating={risk.rating} prefix="Current" /><RatingChip rating={risk.predicted} prefix="Predicted" />
            <RatingChip rating={risk.residual} prefix="Verified" /></>}
          {issue?.recorded_on && <span className="text-neutral-700">Recorded {formatDate(issue.recorded_on)}</span>}
          {entry.updated_at && <span className="text-neutral-600">Updated {formatDate(entry.updated_at)}{entry.updated_by && ` by ${entry.updated_by}`}</span>}
        </div>
      )}
      {entry && entry.missing.length > 0 && (
        <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Still to complete (GPS-HSP-400): {entry.missing.join(', ')}.
        </p>
      )}
    </header>
  );
}

/** Side card: the 6.1 entry an issue or party feeds, or where a risk entry comes from. */
function Links({ register, entry, manager }: { register: ContextRegister; entry: AnyEntry; manager: boolean }) {
  if (register === 'risks') {
    const src = (entry as Risk).source;
    return (
      <section className="card p-4 sm:p-5 space-y-2 text-sm">
        <p className="kicker">Source</p>
        {src ? (
          <>
            <p className="text-xs text-neutral-600">{src.kind === 'issue' ? 'Internal or external issue (4.1)' : 'Interested party (4.2)'}</p>
            <p><Link className="link font-medium" to={`/context/${src.kind === 'issue' ? 'issues' : 'parties'}/${src.id}`}>{src.ref}</Link>{' '}
              <span className="text-neutral-800">{src.label}</span></p>
          </>
        ) : <p className="text-neutral-600">No 4.1 or 4.2 source: another risk or opportunity.</p>}
      </section>
    );
  }
  const linked = entry.risk_entry;
  return (
    <section className="card p-4 sm:p-5 space-y-2 text-sm">
      <p className="kicker">Risks & opportunities (6.1)</p>
      {linked ? (
        <p>Assessed in <Link className="link font-medium" to={`/context/risks/${linked.id}`}>{linked.ref}</Link> of the risk register.</p>
      ) : (
        <>
          <p className="text-neutral-600">Not assessed in the risk register. Not every issue or party needs an entry.</p>
          {manager && (
            <Link className={cn(secondary, 'mt-1')} to={`/context/risks/new?${register === 'issues' ? 'issue' : 'party'}=${entry.id}`}>Assess it (6.1)</Link>
          )}
        </>
      )}
    </section>
  );
}

function TrackedActions({ entry, canRaise }: { entry: WithHistory<Risk>; canRaise: boolean }) {
  return (
    <section className="card p-4 sm:p-5 space-y-3 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Tracked actions</p>
        {canRaise && <Link className="link text-sm" to={`/corrective-actions/new?context_risk=${entry.id}`}>Raise an action</Link>}
      </div>
      {entry.actions?.length ? (
        <ul className="divide-y divide-divider">
          {entry.actions.map((a) => (
            <li key={a.id} className="py-2">
              <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number}</Link> {a.title}
              <span className="block text-xs text-neutral-600">{a.status_display}{a.target_date && ` · due ${formatDate(a.target_date)}`}</span>
            </li>
          ))}
        </ul>
      ) : <p className="text-neutral-600">None yet. Planned actions are register text until raised here, each with an owner, due date and effectiveness measure (HSP-610 §9).</p>}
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

  const back = register === 'risks' ? '/context/risks' : `/context?tab=${register}`;
  if (!creating && isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (!creating && !entry) {
    return (
      <div className="px-4 py-8 lg:px-8">
        <p className="text-sm text-neutral-700">This entry isn’t available. It may have been deleted.</p>
        <Link to={back} className="link text-sm">Back to {LIST_NAME[register].toLowerCase()}</Link>
      </div>
    );
  }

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
  const cancel = () => {
    save.reset();
    if (creating) navigate(back);
    else setEditing(false);
  };
  const current = (entry ?? null) as AnyEntry | null;
  const risk = register === 'risks' && entry ? (entry as unknown as WithHistory<Risk>) : null;
  const fieldProps = { groups, entry: entry as unknown as Record<string, unknown>, values, onChange: change, editing };

  const actions = editing ? (
    <>
      <button type="button" className={secondary} onClick={cancel}>Cancel</button>
      <button type="button" className={primary} onClick={submit} disabled={save.isPending}>
        {save.isPending ? 'Saving…' : creating ? 'Add to register' : 'Save changes'}
      </button>
    </>
  ) : manager && entry ? (
    <>
      <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
      <button type="button" className={secondary} disabled={remove.isPending} onClick={() => {
        if (window.confirm(`Delete ${entry.ref}? It stays in the history and its ref is never reused.`)) {
          remove.mutate(entry.id, { onSuccess: () => navigate(back) });
        }
      }}>Delete</button>
    </>
  ) : null;

  return (
    <div className="mx-auto max-w-6xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to={back} className="link text-sm">← {LIST_NAME[register]}</Link>
      <div className="mt-4 space-y-3">
        <EntryHeader register={register} entry={current} actions={actions} />
        {remove.error && <p role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{apiError(remove.error)}</p>}
        {save.error && <p role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{apiError(save.error)}</p>}
      </div>

      <div className="mt-5 grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-5">
          <EntryFields {...fieldProps} place="main" />
          {risk && !editing && (
            <>
              <Quarters entry={risk} manager={manager} />
              <Residual entry={risk} manager={manager} />
            </>
          )}
          {editing && (
            <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center justify-end gap-2 border-t border-divider bg-canvas/95 px-4 py-3 backdrop-blur lg:mx-0 lg:rounded lg:border lg:bg-paper">
              <span className="mr-auto text-xs text-neutral-600">{creating ? 'The ref is given when you add it, if left blank.' : 'Every change is kept in the history.'}</span>
              <button type="button" className={secondary} onClick={cancel}>Cancel</button>
              <button type="button" className={primary} onClick={submit} disabled={save.isPending}>
                {save.isPending ? 'Saving…' : creating ? 'Add to register' : 'Save changes'}
              </button>
            </div>
          )}
          {current && !editing && <div className="hidden lg:block"><History events={current.history} /></div>}
        </div>

        <aside className="min-w-0 space-y-5">
          {register === 'risks' && editing && <SourcePicker values={values} onChange={change} />}
          {current && !editing && <Links register={register} entry={current} manager={manager} />}
          <EntryFields {...fieldProps} place="side" />
          {risk && !editing && <TrackedActions entry={risk} canRaise={hasCapability(user, 'actions.raise')} />}
        </aside>
        {/* On phones the history comes after the side panel. */}
        {current && !editing && <div className="min-w-0 lg:hidden"><History events={current.history} /></div>}
      </div>
    </div>
  );
}

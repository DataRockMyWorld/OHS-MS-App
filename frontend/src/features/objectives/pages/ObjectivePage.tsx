import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { History } from '@/features/context/components/parts';
import { apiError, primary, secondary } from '@/features/context/format';
import { useRisksOpportunities } from '@/features/context/hooks/useContext';
import { Badge, Reason, YearBadge } from '../components/parts';
import { objectiveGroups } from '../components/fields';
import Indicators from '../components/Indicators';
import Scores from '../components/Scores';
import Steps from '../components/Steps';
import { ASSESSMENT_FILL, raiseAction } from '../format';
import { useObjective, useObjectives, useRemoveObjective, useSaveObjective, useYears } from '../hooks';

/** One objective: its plan, indicators, programme, quarterly scores, actions and history. */
export default function ObjectivePage() {
  const { id } = useParams();
  const [search] = useSearchParams();
  const creating = !id;
  const navigate = useNavigate();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data: o, isLoading } = useObjective(id);
  const { data: years = [] } = useYears();
  const { data: others = [] } = useObjectives();
  const { data: risks = [] } = useRisksOpportunities();
  const save = useSaveObjective();
  const remove = useRemoveObjective();
  const [editing, setEditing] = useState(creating);
  const [values, setValues] = useState<Values>({});
  const [reason, setReason] = useState('');

  const yearNumber = o?.year ?? Number(search.get('year'));
  const year = years.find((y) => y.year === yearNumber);
  const groups = useMemo(() => objectiveGroups(
    others.filter((x) => x.year > yearNumber).map((x) => [x.id, `${x.ref} · ${(x.short_title || x.title).slice(0, 90)}`]),
    (risks as { id: string; title: string }[]).map((r) => [r.id, r.title]),
  ), [others, risks, yearNumber]);
  /** Linked records come as {id, …}; the form holds their id. */
  const flat = useMemo(() => (o ? { ...o, successor: o.successor?.id ?? '', risk_or_opportunity: o.risk_or_opportunity?.id ?? '' } : {}), [o]);

  useEffect(() => {
    setValues(toValues(flat, groups));
    // values come from the objective; groups only change their option labels
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flat]);

  if (!creating && isLoading) return <p className="px-8 py-8 text-sm text-neutral-600">Loading…</p>;
  if (!creating && !o) return <p className="px-8 py-8 text-sm text-neutral-600">Not found.</p>;
  if (creating && !year) return <p className="px-8 py-8 text-sm text-neutral-600">Choose the year from the <Link className="link" to="/objectives">objectives register</Link> first.</p>;

  const approved = (o?.year_status ?? year?.status) === 'approved';
  const editable = manager && !!o && o.year_status !== 'closed';
  const canRaise = hasCapability(user, 'actions.raise');
  const back = `/objectives?year=${yearNumber}`;
  const submit = () => {
    const data = toPayload(values, groups);
    for (const k of ['weight', 'successor', 'risk_or_opportunity']) data[k] = data[k] === '' ? null : data[k];
    save.mutate({ id, data: { ...data, reason, ...(creating && { year: year!.id }) } }, {
      onSuccess: (saved) => {
        setEditing(false);
        setReason('');
        if (creating) navigate(`/objectives/${saved.id}`, { replace: true });
      },
    });
  };

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1">
          <Link to={back} className="link text-sm">← {yearNumber} objectives</Link>
          <h1 className="font-heading text-[26px] font-medium leading-tight text-ink">{o ? `${o.number}. ${o.short_title || o.title}` : `New ${yearNumber} objective`}</h1>
          {o && (
            <p className="flex flex-wrap items-center gap-2 text-sm text-neutral-600">
              {o.ref}<YearBadge status={o.year_status} text={year?.status_display ?? o.year_status} />
              {o.assessment_display && <Badge fill={ASSESSMENT_FILL[o.assessment]}>{o.assessment_display}</Badge>}
              {o.weight !== null && <span>Weight {o.weight}%</span>}
            </p>
          )}
        </div>
        {editable && !editing && (
          <div className="flex gap-2">
            <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
            <button type="button" className={secondary} onClick={() => {
              const why = approved ? window.prompt(`The ${o.year} plan is approved. Why is objective ${o.number} being removed?`) : '';
              if (why === null) return;
              if (approved || window.confirm(`Delete objective ${o.number}? It stays in the history and its number is never reused.`)) {
                remove.mutate({ id: o.id, reason: why }, { onSuccess: () => navigate(back) });
              }
            }}>Delete</button>
          </div>
        )}
      </div>
      {remove.error && <p role="alert" className="text-sm text-red-700">{apiError(remove.error)}</p>}

      {o && !editing && (
        <>
          <section className="card grid gap-4 p-4 text-sm sm:grid-cols-2 sm:p-5">
            <div><p className="kicker mb-1">Target</p><p className="whitespace-pre-line text-ink">{o.target || o.overall_target || '—'}</p></div>
            <div><p className="kicker mb-1">Responsible</p><p className="text-ink">{o.responsibility || '—'}</p>
              {o.owner && <p className="text-neutral-600">Owner: {o.owner.full_name}</p>}</div>
          </section>
          <Indicators o={o} editable={editable} />
          <Steps o={o} editable={editable} canRaise={canRaise} />
          {o.scored_quarterly && <Scores o={o} editable={editable} />}
          <section className="card space-y-2 p-4 text-sm sm:p-5">
            <div className="flex items-baseline justify-between gap-2"><p className="kicker">Tracked actions</p>
              {canRaise && <Link className="link" to={raiseAction(o.id)}>Raise action</Link>}</div>
            {o.actions.length === 0 ? <p className="text-neutral-600">None raised.</p> : (
              <ul className="divide-y divide-divider">
                {o.actions.map((a) => (
                  <li key={a.id} className="flex flex-wrap justify-between gap-2 py-2">
                    <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number} {a.title}</Link>
                    <span className="text-xs text-neutral-600">{a.status_display}{a.target_date && ` · due ${formatDate(a.target_date)}`}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      <EntryFields groups={groups} entry={o ? flat : undefined} values={values} editing={editing}
                   onChange={(name, v) => setValues((prev) => ({ ...prev, [name]: v }))} />

      {editing && (
        <div className="space-y-3">
          {approved && <div className="card p-4 sm:p-5"><Reason id="o-reason" value={reason} onChange={setReason} /></div>}
          {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
          <div className="flex gap-2">
            <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add objective' : 'Save changes'}</button>
            <button type="button" className={secondary} onClick={() => {
              if (creating) navigate(back);
              else { setValues(toValues(flat, groups)); setEditing(false); save.reset(); }
            }}>Cancel</button>
          </div>
        </div>
      )}
      {o && !editing && <History events={o.history} />}
    </div>
  );
}

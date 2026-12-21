import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { History } from '@/features/context/components/parts';
import { primary, secondary } from '@/features/context/format';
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

  if (!creating && isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (!creating && !o) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Not found.</p>;
  if (creating && !year) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Choose the year from the <Link className="link" to="/objectives">objectives register</Link> first.</p>;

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

  const fields = { groups, entry: o ? flat : undefined, values, editing, onChange: (name: string, v: unknown) => setValues((prev) => ({ ...prev, [name]: v })) };
  const cancel = () => {
    save.reset();
    if (creating) { navigate(back); return; }
    setValues(toValues(flat, groups));
    setReason('');
    setEditing(false);
  };
  const buttons = editing ? (
    <>
      <button type="button" className={secondary} onClick={cancel}>Cancel</button>
      <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add objective' : 'Save changes'}</button>
    </>
  ) : editable && o ? (
    <>
      <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
      <button type="button" className={secondary} disabled={remove.isPending} onClick={() => {
        const why = approved ? window.prompt(`The ${o.year} plan is approved. Why is objective ${o.number} being removed?`) : '';
        if (why === null) return;
        if (approved || window.confirm(`Delete objective ${o.number}? It stays in the history and its number is never reused.`)) {
          remove.mutate({ id: o.id, reason: why }, { onSuccess: () => navigate(back) });
        }
      }}>Delete</button>
    </>
  ) : null;

  return (
    <EntryLayout back={[back, `${yearNumber} objectives`]} editing={editing} buttons={buttons} errors={[remove.error, save.error]}
      eyebrow={o ? o.ref : 'New'} title={o ? `${o.number}. ${o.short_title || o.title}` : `New ${yearNumber} objective`}
      hint={approved ? 'The plan is approved: give the reason for the change.' : 'Every change is kept in the history.'}
      chips={o && (
        <>
          <YearBadge status={o.year_status} text={`${o.year} ${year?.status_display ?? o.year_status}`} />
          {o.assessment_display && <Badge fill={ASSESSMENT_FILL[o.assessment]}>{o.assessment_display}</Badge>}
          {o.weight !== null && <span className={`${CHIP} border-neutral-400 text-neutral-700`}>Weight {o.weight}%</span>}
        </>
      )}
      main={<>
        <EntryFields {...fields} place="main" />
        {o && !editing && (
          <>
            <Indicators o={o} editable={editable} />
            <Steps o={o} editable={editable} canRaise={canRaise} />
            {o.scored_quarterly && <Scores o={o} editable={editable} />}
          </>
        )}
        {editing && approved && <div className="card p-4 sm:p-5"><Reason id="o-reason" value={reason} onChange={setReason} /></div>}
      </>}
      side={<>
        <EntryFields {...fields} place="side" />
        {o && !editing && (
          <section className="card space-y-3 p-4 text-sm sm:p-5">
            <div className="flex items-baseline justify-between gap-2"><p className="kicker">Tracked actions</p>
              {canRaise && <Link className="link" to={raiseAction(o.id)}>Raise an action</Link>}</div>
            {o.actions.length === 0 ? <p className="text-neutral-600">None yet.</p> : (
              <ul className="divide-y divide-divider">
                {o.actions.map((a) => (
                  <li key={a.id} className="py-2">
                    <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number}</Link> {a.title}
                    <span className="block text-xs text-neutral-600">{a.status_display}{a.target_date && ` · due ${formatDate(a.target_date)}`}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </>}
      history={o && !editing && <History events={o.history} />}
    />
  );
}

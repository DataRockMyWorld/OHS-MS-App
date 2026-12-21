import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { History } from '@/features/context/components/parts';
import { useMatrix } from '@/features/context/hooks/useContext';
import { apiError, input, label, primary, secondary, today } from '@/features/context/format';
import type { Rating } from '@/features/context/types';
import RatingCell from '../components/RatingCell';
import { hazardGroups } from '../components/fields';
import { useAreas, useDeleteHazard, useHazard, useSaveHazard, useVerifyControls } from '../hooks';
import type { HazardDetail } from '../types';

function useRatingFor() {
  const { data } = useMatrix();
  return (p: unknown, e: unknown): Rating | null => {
    const pn = Number(p), en = Number(e);
    if (!data || !pn || !en) return null;
    const band = data.bands.find((b) => b.code === data.cells.find((c) => c.probability === pn && c.effect === en)?.band);
    return band ? { probability: pn, effect: en, score: pn * en, band: band.code, label: band.label, tone: band.tone } : null;
  };
}

function Verification({ hazard, manager }: { hazard: HazardDetail; manager: boolean }) {
  const verify = useVerifyControls(hazard.id);
  const [form, setForm] = useState<{ evidence: string; verified_on: string } | null>(null);
  return (
    <section className="card p-4 sm:p-5 space-y-2 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Control verification (§6)</p>
        {manager && !form && hazard.residual && (
          <button type="button" className="link" onClick={() => setForm({ evidence: '', verified_on: today() })}>
            {hazard.controls_verified_on ? 'Verify again' : 'Record verification'}</button>
        )}
      </div>
      {hazard.controls_verified_on ? (
        <p>Existing controls verified {formatDate(hazard.controls_verified_on)} by {hazard.controls_verified_by}.
          <span className="block text-xs text-neutral-600">{hazard.verification_evidence}</span></p>
      ) : (
        <p className="text-neutral-600">Not verified: the residual rating is indicative. Check records, inspections or site
          practice before relying on it.</p>
      )}
      {form && (
        <form className="grid gap-3 border-t border-divider pt-3" onSubmit={(e) => {
          e.preventDefault();
          verify.mutate(form, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor="v-on">Verified on</label>
            <input id="v-on" type="date" className={input} value={form.verified_on} max={today()} onChange={(e) => setForm({ ...form, verified_on: e.target.value })} /></div>
          <div><label className={label} htmlFor="v-ev">Evidence</label>
            <textarea id="v-ev" rows={2} className={input} value={form.evidence} onChange={(e) => setForm({ ...form, evidence: e.target.value })}
                      placeholder="Permits, isolation records, inspection findings, observed practice…" /></div>
          {verify.error && <p role="alert" className="text-red-700">{apiError(verify.error)}</p>}
          <div className="flex gap-2"><button className={primary} disabled={verify.isPending}>Save</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
    </section>
  );
}

const CHIP = 'inline-flex items-center rounded-sm border px-2 py-0.5 text-xs';
const NEUTRAL = `${CHIP} border-neutral-400 text-neutral-700`;
const ACCEPT_CHIP: Record<string, string> = {
  accepted: `${CHIP} border-emerald-600 bg-emerald-50 text-emerald-900`,
  conditional: `${CHIP} border-amber-500 bg-amber-50 text-amber-900`,
  not_accepted: `${CHIP} border-red-600 bg-red-50 text-red-900`,
};

function Actions({ hazard, canRaise }: { hazard: HazardDetail; canRaise: boolean }) {
  return (
    <section className="card p-4 sm:p-5 space-y-3 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <p className="kicker">Tracked actions</p>
        {canRaise && <Link className="link text-sm" to={`/corrective-actions/new?risk_assessment=${hazard.id}`}>Raise an action</Link>}
      </div>
      {hazard.actions.length ? (
        <ul className="divide-y divide-divider">
          {hazard.actions.map((a) => (
            <li key={a.id} className="py-2">
              <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number}</Link> {a.title}
              <span className="block text-xs text-neutral-600">{a.status_display}{a.target_date && ` · due ${formatDate(a.target_date)}`}</span>
            </li>
          ))}
        </ul>
      ) : <p className="text-neutral-600">None yet. Additional controls become tracked actions with an owner and date; close them only after implementation and effectiveness are verified (HSP-612 §10).</p>}
    </section>
  );
}

/** One HIRA assessment: read, edit (HSE), verify controls, decide acceptance, raise actions. */
export default function HazardPage() {
  const { id } = useParams();
  const [search] = useSearchParams();
  const creating = !id;
  const navigate = useNavigate();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data: hazard, isLoading } = useHazard(id);
  const { data: areas = [] } = useAreas();
  const save = useSaveHazard();
  const remove = useDeleteHazard();
  const ratingFor = useRatingFor();
  const groups = useMemo(
    () => hazardGroups(areas.map((a) => [a.id, `${a.code} - ${a.title}`]), (p, e) => <RatingCell rating={ratingFor(p, e)} />),
    [areas, ratingFor],
  );
  const [editing, setEditing] = useState(creating);
  const [values, setValues] = useState<Values>({});

  useEffect(() => {
    if (creating) setValues({ ...toValues({}, groups), assessment: search.get('assessment') ?? '' });
    else if (hazard) setValues({ ...toValues(hazard as unknown as Record<string, unknown>, groups), assessment: hazard.assessment.id });
    // values come from the hazard; groups only change their option labels
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hazard, creating]);

  if (!creating && isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (!creating && !hazard) {
    return (
      <div className="px-4 py-8 lg:px-8">
        <p className="text-sm text-neutral-700">This assessment isn’t available. It may have been removed from the HIRA.</p>
        <Link to="/hira" className="link text-sm">Back to the HIRA</Link>
      </div>
    );
  }

  const submit = () => save.mutate({ id, data: toPayload(values, groups) }, {
    onSuccess: (saved) => {
      setEditing(false);
      if (creating) navigate(`/hira/hazards/${saved.id}`, { replace: true });
    },
  });
  const cancel = () => {
    save.reset();
    if (creating) navigate('/hira');
    else setEditing(false);
  };
  // The read-only view shows the area by its id → label option.
  const display = hazard ? { ...hazard, assessment: hazard.assessment.id } as unknown as Record<string, unknown> : undefined;
  const fieldProps = { groups, entry: display, values, editing, onChange: (name: string, v: unknown) => setValues((prev) => ({ ...prev, [name]: v })) };
  const buttons = editing ? (
    <>
      <button type="button" className={secondary} onClick={cancel}>Cancel</button>
      <button type="button" className={primary} onClick={submit} disabled={save.isPending}>
        {save.isPending ? 'Saving…' : creating ? 'Add to HIRA' : 'Save changes'}</button>
    </>
  ) : manager && hazard ? (
    <>
      <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
      <button type="button" className={secondary} disabled={remove.isPending} onClick={() => {
        if (window.confirm(`Delete ${hazard.ref}? It stays in the history and its ID is never reused.`)) {
          remove.mutate(hazard.id, { onSuccess: () => navigate('/hira') });
        }
      }}>Delete</button>
    </>
  ) : null;

  return (
    <div className="mx-auto max-w-6xl px-4 py-5 lg:px-8 lg:py-8">
      <Link to="/hira" className="link text-sm">← HIRA</Link>
      <div className="mt-4 space-y-3">
        <header className="card space-y-3 px-5 py-5 lg:px-7">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <p className="font-mono text-[12px] font-semibold text-neutral-600">
              {hazard ? hazard.ref : 'New'}
              <span className="font-normal">{hazard?.previous_ref && ` · formerly ${hazard.previous_ref}`} · GPS-HSF-612-001</span>
            </p>
            <div className="flex gap-2">{buttons}</div>
          </div>
          <h1 className="font-heading text-[24px] font-medium leading-snug text-ink lg:text-[26px]">
            {hazard ? hazard.hazard : 'New assessment'}
          </h1>
          {hazard?.activity && <p className="-mt-2 text-sm text-neutral-700">{hazard.activity}</p>}
          {hazard && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className={NEUTRAL}>{hazard.assessment.code} - {hazard.assessment.title}</span>
              <span className="inline-flex items-center gap-1.5 text-neutral-700">Initial <RatingCell rating={hazard.initial} /></span>
              <span className="inline-flex items-center gap-1.5 text-neutral-700">Residual <RatingCell rating={hazard.residual} /></span>
              {hazard.residual && (
                <span className={hazard.controls_verified_on ? `${CHIP} border-emerald-600 bg-emerald-50 text-emerald-900` : `${CHIP} border-amber-500 bg-amber-50 text-amber-900`}>
                  {hazard.controls_verified_on ? `Controls verified ${formatDate(hazard.controls_verified_on)}` : 'Indicative: controls not verified'}
                </span>
              )}
              {hazard.acceptance && <span className={ACCEPT_CHIP[hazard.acceptance]}>{hazard.acceptance_display}</span>}
              {hazard.updated_at && <span className="text-neutral-600">Updated {formatDate(hazard.updated_at)}{hazard.updated_by && ` by ${hazard.updated_by}`}</span>}
            </div>
          )}
          {hazard?.residual?.tone === 'high' && (
            <p className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">
              High residual risk: affected work must not start or continue. Add controls and reassess (HSP-612 §7).
            </p>
          )}
          {hazard && hazard.missing.length > 0 && (
            <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Still to complete (GPS-HSP-612): {hazard.missing.join(', ')}.
            </p>
          )}
        </header>
        {remove.error && <p role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{apiError(remove.error)}</p>}
        {save.error && <p role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">{apiError(save.error)}</p>}
      </div>

      <div className="mt-5 grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-5">
          <EntryFields {...fieldProps} place="main" />
          {editing && (
            <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center justify-end gap-2 border-t border-divider bg-canvas/95 px-4 py-3 backdrop-blur lg:mx-0 lg:rounded lg:border lg:bg-paper">
              <span className="mr-auto text-xs text-neutral-600">{creating ? 'The master ID is given when you add it, if left blank.' : 'Every change is kept in the history.'}</span>
              {buttons}
            </div>
          )}
          {hazard && !editing && <div className="hidden lg:block"><History events={hazard.history} /></div>}
        </div>
        <aside className="min-w-0 space-y-5">
          {hazard && !editing && <Verification hazard={hazard} manager={manager} />}
          <EntryFields {...fieldProps} place="side" />
          {hazard && !editing && <Actions hazard={hazard} canRaise={hasCapability(user, 'actions.raise')} />}
        </aside>
        {/* On phones the history comes after the side panel. */}
        {hazard && !editing && <div className="min-w-0 lg:hidden"><History events={hazard.history} /></div>}
      </div>
    </div>
  );
}

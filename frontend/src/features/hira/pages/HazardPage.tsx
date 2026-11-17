import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { formatDate } from '@/lib/utils';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { History, Missing } from '@/features/context/components/parts';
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
        <p className="kicker">Control verification (HSP-612 §6)</p>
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
        <form className="grid gap-3 border-t border-divider pt-3 sm:grid-cols-3" onSubmit={(e) => {
          e.preventDefault();
          verify.mutate(form, { onSuccess: () => setForm(null) });
        }}>
          <div><label className={label} htmlFor="v-on">Verified on</label>
            <input id="v-on" type="date" className={input} value={form.verified_on} max={today()} onChange={(e) => setForm({ ...form, verified_on: e.target.value })} /></div>
          <div className="sm:col-span-3"><label className={label} htmlFor="v-ev">Evidence</label>
            <textarea id="v-ev" rows={2} className={input} value={form.evidence} onChange={(e) => setForm({ ...form, evidence: e.target.value })}
                      placeholder="Permits, isolation records, inspection findings, observed practice…" /></div>
          {verify.error && <p role="alert" className="text-red-700 sm:col-span-3">{apiError(verify.error)}</p>}
          <div className="flex gap-2 sm:col-span-3"><button className={primary} disabled={verify.isPending}>Save</button>
            <button type="button" className={secondary} onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
    </section>
  );
}

/** One HIRA row: read, edit (HSE), verify controls, decide acceptance, raise actions. */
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
    () => hazardGroups(areas.map((a) => [a.id, `${a.code} · ${a.title}`]), (p, e) => <RatingCell rating={ratingFor(p, e)} />),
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

  if (!creating && isLoading) return <p className="px-8 py-8 text-sm text-neutral-600">Loading…</p>;
  if (!creating && !hazard) return <p className="px-8 py-8 text-sm text-neutral-600">Not found.</p>;

  const submit = () => save.mutate({ id, data: toPayload(values, groups) }, {
    onSuccess: (saved) => {
      setEditing(false);
      if (creating) navigate(`/hira/hazards/${saved.id}`, { replace: true });
    },
  });
  // The read-only view shows the area by its id → label option.
  const display = hazard ? { ...hazard, assessment: hazard.assessment.id } as unknown as Record<string, unknown> : undefined;

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/hira" className="link text-sm">← HIRA</Link>
          <h1 className="mt-1 font-heading text-[26px] font-medium text-ink">
            {creating ? 'New hazard' : `${hazard!.ref} · ${hazard!.hazard.slice(0, 70)}`}
          </h1>
          {hazard && <p className="text-sm text-neutral-600">{hazard.assessment.title}{hazard.source_ref && ` · Ref (source) ${hazard.source_ref}`}{hazard.activity && ` · ${hazard.activity.slice(0, 80)}`}</p>}
        </div>
        {manager && !editing && hazard && (
          <div className="flex gap-2">
            <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
            <button type="button" className={secondary} onClick={() => {
              if (window.confirm(`Delete ${hazard.ref}? It stays in the history and its ID is never reused.`)) {
                remove.mutate(hazard.id, { onSuccess: () => navigate('/hira') });
              }
            }}>Delete</button>
          </div>
        )}
      </div>
      {remove.error && <p role="alert" className="text-sm text-red-700">{apiError(remove.error)}</p>}
      {hazard && <Missing items={hazard.missing} procedure="GPS-HSP-612" />}

      {hazard && !editing && (
        <div className="card p-4 sm:p-5 flex flex-wrap gap-x-8 gap-y-3">
          <div><p className="text-xs text-neutral-600">Initial rating</p><RatingCell rating={hazard.initial} size="lg" /></div>
          <div><p className="text-xs text-neutral-600">Residual rating {hazard.controls_verified_on ? '(controls verified)' : '(indicative)'}</p>
            <RatingCell rating={hazard.residual} size="lg" /></div>
          <div><p className="text-xs text-neutral-600">Acceptance</p>
            <p className="text-sm">{hazard.acceptance_display || (hazard.residual ? <span className="text-amber-800">No decision yet</span> : '—')}
              {hazard.accepted_by && <span className="block text-xs text-neutral-600">{hazard.accepted_by}, {formatDate(hazard.accepted_on)}</span>}</p></div>
          {hazard.residual?.tone === 'high' && (
            <p className="w-full rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">
              High residual risk: affected work must not start or continue. Add controls and reassess (HSP-612 §7).
            </p>
          )}
        </div>
      )}

      <EntryFields groups={groups} entry={display} values={values} editing={editing}
                   onChange={(name, v) => setValues((prev) => ({ ...prev, [name]: v }))} />

      {editing && (
        <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-2 border-t border-divider bg-canvas/95 px-4 py-3 lg:static lg:mx-0 lg:border-0 lg:bg-transparent lg:p-0">
          <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add to HIRA' : 'Save changes'}</button>
          <button type="button" className={secondary} onClick={() => (creating ? navigate('/hira') : setEditing(false))}>Cancel</button>
          {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
        </div>
      )}

      {hazard && !editing && (
        <>
          <Verification hazard={hazard} manager={manager} />
          <section className="card p-4 sm:p-5 space-y-2 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <p className="kicker">Tracked actions</p>
              {hasCapability(user, 'actions.raise') && (
                <Link className="link" to={`/corrective-actions/new?risk_assessment=${hazard.id}`}>Raise an action</Link>
              )}
            </div>
            <p className="text-xs text-neutral-600">Further controls become tracked actions with an owner and date; close only after implementation and effectiveness are verified (HSP-612 §10).</p>
            {hazard.actions.length ? (
              <ul className="divide-y divide-divider">
                {hazard.actions.map((a) => (
                  <li key={a.id} className="flex flex-wrap justify-between gap-2 py-2">
                    <Link className="link" to={`/corrective-actions/${a.id}`}>{a.reference_number} {a.title}</Link>
                    <span className="text-xs text-neutral-600">{a.status_display}{a.target_date && ` · due ${formatDate(a.target_date)}`}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-neutral-600">None yet.</p>}
          </section>
          <History events={hazard.history} />
        </>
      )}
    </div>
  );
}

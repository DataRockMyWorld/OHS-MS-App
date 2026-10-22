import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { cn } from '@/lib/utils';
import { useSites } from '../hooks/useObservations';
import { enqueue, newId, shrinkPhoto } from '../outbox';
import {
  IMPACT_LABELS,
  OBSERVATION_TYPE_LABELS,
  type Impact,
  type ObservationType,
} from '../types';

const STEP_TITLES = ['When and where?', 'What did you see?', 'What did you do?', 'Check and send'];
const MAX_PHOTOS = 5;

interface Draft {
  step: number;
  occurred: string; // datetime-local value
  site: string;
  location_detail: string;
  observation_type: ObservationType | '';
  impacts: Impact[];
  title: string;
  description: string;
  immediate_action: string;
}

interface PickedPhoto {
  key: string;
  blob: Blob;
  name: string;
  type: string;
  preview: string;
}

function nowLocal(): string {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

const emptyDraft = (): Draft => ({
  step: 1, occurred: nowLocal(), site: '', location_detail: '', observation_type: '', impacts: [],
  title: '', description: '', immediate_action: '',
});

function loadDraft(key: string): Draft {
  try {
    const raw = localStorage.getItem(key);
    return raw ? { ...emptyDraft(), ...JSON.parse(raw) } : emptyDraft();
  } catch {
    return emptyDraft();
  }
}

const fieldClass =
  'w-full rounded-md border border-divider bg-paper px-3 py-2.5 text-[15px] text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30';

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm text-neutral-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-neutral-600">{hint}</span>}
    </label>
  );
}

/**
 * Potential-incident report, four short steps for phones. The draft is kept on
 * the device; pressing Send puts the report in the outbox, which delivers it
 * when there is a connection.
 */
export default function ReportPIPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const draftKey = `pi-draft:${user?.id ?? 'anon'}`;
  const [draft, setDraft] = useState<Draft>(() => loadDraft(draftKey));
  const [photos, setPhotos] = useState<PickedPhoto[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const { data: sites = [] } = useSites();

  useEffect(() => {
    try {
      localStorage.setItem(draftKey, JSON.stringify(draft));
    } catch {
      /* storage full or blocked: the form still works, only the draft is not kept */
    }
  }, [draft, draftKey]);

  // Preview URLs are released when a photo is removed or the page closes.
  const previews = useRef<Set<string>>(new Set());
  useEffect(() => {
    const urls = previews.current;
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, []);
  function removePhoto(key: string) {
    setPhotos((all) => all.filter((x) => {
      if (x.key === key) URL.revokeObjectURL(x.preview);
      return x.key !== key;
    }));
  }

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const step = draft.step;
  const siteName = useMemo(() => sites.find((s) => s.id === draft.site)?.name, [sites, draft.site]);

  function stepError(n: number): string | null {
    if (n === 1 && !draft.occurred) return 'When did it happen?';
    if (n === 1 && new Date(draft.occurred) > new Date(Date.now() + 10 * 60_000)) return 'That time is in the future.';
    if (n === 2 && !draft.observation_type) return 'Choose what kind of observation it is.';
    if (n === 2 && !draft.title.trim()) return 'Give it a short title.';
    if (n === 2 && !draft.description.trim()) return 'Describe what you saw.';
    return null;
  }

  function next() {
    const problem = stepError(step);
    if (problem) return setError(problem);
    setError(null);
    if (step < 4) set('step', step + 1);
    else void send();
  }

  async function addPhotos(files: FileList | null) {
    if (!files) return;
    const room = MAX_PHOTOS - photos.length;
    const picked = await Promise.all([...files].slice(0, room).map(async (file) => {
      const small = await shrinkPhoto(file);
      const preview = URL.createObjectURL(small.blob);
      previews.current.add(preview);
      return { ...small, key: newId(), preview };
    }));
    setPhotos((p) => [...p, ...picked]);
  }

  async function send() {
    if (!user) return;
    setSending(true);
    try {
      await enqueue(user.id, {
        client_submission_id: newId(),
        observation_type: draft.observation_type as ObservationType,
        impacts: draft.impacts,
        title: draft.title.trim(),
        description: draft.description.trim(),
        immediate_action: draft.immediate_action.trim(),
        site: draft.site || null,
        location_detail: draft.location_detail.trim(),
        occurred_at: new Date(draft.occurred).toISOString(),
      }, photos.map(({ blob, name, type }) => ({ blob, name, type })));
      localStorage.removeItem(draftKey);
      navigate('/potential-incidents?sent=1');
    } catch {
      setError('This phone could not save the report. Free some storage and try again.');
      setSending(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-full max-w-xl flex-col gap-4 px-4 py-5 lg:py-8">
      <div className="flex items-center justify-between text-sm">
        <Link to="/potential-incidents" className="text-accent-700">✕ Close</Link>
        <span className="text-neutral-600">Step {step} of 4</span>
      </div>
      <div className="flex gap-1" aria-hidden>
        {[1, 2, 3, 4].map((n) => (
          <div key={n} className={cn('h-1 flex-1 rounded-sm', n <= step ? 'bg-accent' : 'bg-accent-200')} />
        ))}
      </div>
      <h2 className="font-heading text-[26px] font-medium leading-tight text-ink">{STEP_TITLES[step - 1]}</h2>

      {step === 1 && (
        <div className="space-y-4">
          <Field label="Occurred">
            <input type="datetime-local" className={fieldClass} value={draft.occurred}
                   max={nowLocal()} onChange={(e) => set('occurred', e.target.value)} />
          </Field>
          <Field label="Site / client">
            <select className={fieldClass} value={draft.site} onChange={(e) => set('site', e.target.value)}>
              <option value="">Not listed / other</option>
              {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </Field>
          <Field label="Specific location or asset">
            <input className={fieldClass} placeholder="e.g. Dispenser 3, tank 2 manhole"
                   value={draft.location_detail} onChange={(e) => set('location_detail', e.target.value)} />
          </Field>
        </div>
      )}

      {step === 2 && (
        <div className="space-y-4">
          <p className="kicker">Observation type</p>
          <div className="grid grid-cols-2 gap-2">
            {(Object.keys(OBSERVATION_TYPE_LABELS) as ObservationType[]).map((t) => (
              <button key={t} type="button" onClick={() => set('observation_type', t)}
                      aria-pressed={draft.observation_type === t}
                      className={cn('min-h-[48px] rounded-md border text-sm text-ink',
                        draft.observation_type === t ? 'border-accent bg-accent-100 font-semibold' : 'border-divider bg-paper')}>
                {OBSERVATION_TYPE_LABELS[t]}
              </button>
            ))}
          </div>
          <p className="kicker">Impact (choose any)</p>
          <div className="flex flex-wrap gap-1.5">
            {(Object.keys(IMPACT_LABELS) as Impact[]).map((i) => {
              const on = draft.impacts.includes(i);
              return (
                <button key={i} type="button" aria-pressed={on}
                        onClick={() => set('impacts', on ? draft.impacts.filter((x) => x !== i) : [...draft.impacts, i])}
                        className={cn('min-h-[36px] rounded-full border px-3 text-sm text-ink',
                          on ? 'border-accent bg-accent-100' : 'border-divider bg-paper')}>
                  {IMPACT_LABELS[i]}
                </button>
              );
            })}
          </div>
          <Field label="Short title">
            <input className={fieldClass} maxLength={255} placeholder="e.g. Leaking nozzle on pump 3"
                   value={draft.title} onChange={(e) => set('title', e.target.value)} />
          </Field>
          <Field label="Description">
            <textarea className={cn(fieldClass, 'min-h-[90px]')} value={draft.description}
                      onChange={(e) => set('description', e.target.value)} />
          </Field>
        </div>
      )}

      {step === 3 && (
        <div className="space-y-4">
          <Field label="Immediate action taken">
            <textarea className={cn(fieldClass, 'min-h-[90px]')} placeholder="e.g. Isolated pump, placed cones"
                      value={draft.immediate_action} onChange={(e) => set('immediate_action', e.target.value)} />
          </Field>
          <p className="kicker">Photos</p>
          <div className="grid grid-cols-3 gap-2">
            {photos.map((p) => (
              <div key={p.key} className="relative aspect-square overflow-hidden rounded border border-divider">
                <img src={p.preview} alt="" className="h-full w-full object-cover" />
                <button type="button" aria-label="Remove photo"
                        onClick={() => removePhoto(p.key)}
                        className="absolute right-1 top-1 rounded bg-paper/90 px-1.5 text-xs text-ink">✕</button>
              </div>
            ))}
            {photos.length < MAX_PHOTOS && (
              <label className="flex aspect-square cursor-pointer items-center justify-center rounded border-[1.5px] border-dashed border-neutral-400 text-2xl text-neutral-500">
                ＋
                <input type="file" accept="image/*" capture="environment" multiple className="sr-only"
                       onChange={(e) => { void addPhotos(e.target.files); e.target.value = ''; }} />
              </label>
            )}
          </div>
          <p className="text-xs text-neutral-600">
            Up to {MAX_PHOTOS} photos, reduced in size on this phone before sending. Photos are kept once you press Send.
          </p>
        </div>
      )}

      {step === 4 && (
        <div className="space-y-1 text-[15px] leading-relaxed">
          <p><span className="text-neutral-600">Where:</span> {[siteName, draft.location_detail].filter(Boolean).join(', ') || '—'}</p>
          <p><span className="text-neutral-600">When:</span> {new Date(draft.occurred).toLocaleString()}</p>
          <p><span className="text-neutral-600">Type:</span> {draft.observation_type && OBSERVATION_TYPE_LABELS[draft.observation_type]}</p>
          <p><span className="text-neutral-600">Impact:</span> {draft.impacts.map((i) => IMPACT_LABELS[i]).join(', ') || '—'}</p>
          <p><span className="text-neutral-600">Title:</span> {draft.title}</p>
          <p><span className="text-neutral-600">Photos:</span> {photos.length}</p>
          <p className="pt-2 text-xs text-neutral-600">
            Reporter and submission time are recorded automatically. Without a connection the report waits on
            this phone and sends itself later; it shows “Submitted” only once the server confirms it.
          </p>
        </div>
      )}

      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <p className="text-xs text-neutral-600">Draft saved on this phone</p>

      <div className="mt-auto flex gap-2.5 pb-2">
        <button type="button" disabled={step === 1 || sending}
                onClick={() => { setError(null); set('step', step - 1); }}
                className="h-12 flex-1 rounded-md border border-divider bg-paper text-ink disabled:opacity-40">
          Back
        </button>
        <button type="button" onClick={next} disabled={sending}
                className="h-12 flex-[2] rounded-md border border-accent text-accent hover:bg-accent/[0.12] disabled:opacity-50">
          {step < 4 ? 'Next' : sending ? 'Saving…' : 'Send'}
        </button>
      </div>
    </div>
  );
}

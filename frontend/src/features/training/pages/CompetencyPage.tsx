import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import EntryLayout, { CHIP } from '@/features/context/components/EntryLayout';
import { trainingApi } from '../api/trainingApi';
import { ghost, input, label, primary, secondary } from '../format';
import { useRequirements, useTrainingMutation } from '../hooks/useTraining';
import { CATEGORY_LABELS, LEVEL_LABELS, type Category, type Level, type Requirement } from '../types';

type Form = Pick<Requirement, 'name' | 'category' | 'criteria' | 'basis' | 'critical' | 'in_programme' | 'levels'> & { validity_months: string };
const blank: Form = { name: '', category: 'operational', criteria: '', basis: '', critical: false, in_programme: true, levels: {}, validity_months: '' };

/** One competency of the catalogue, with its level for each job role (the Role Matrix row). */
export default function CompetencyPage() {
  const { id = '' } = useParams<{ id: string }>();
  const isNew = id === 'new';
  const navigate = useNavigate();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data, isLoading } = useRequirements();
  const req = data?.requirements.find((r) => r.id === id);
  const [form, setForm] = useState<Form | null>(isNew ? blank : null);
  const remove = useTrainingMutation(() => trainingApi.removeRequirement(id));
  const save = useTrainingMutation((f: Form) => trainingApi.saveRequirement(
    { ...f, validity_months: f.validity_months ? Number(f.validity_months) : null }, isNew ? undefined : id));

  if (isLoading || !data) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (!isNew && !req) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Competency not found.</p>;
  const roles = data.roles;
  const editing = form !== null;
  const levels = editing ? form.levels : req!.levels;
  const buttons = editing ? (
    <>
      <button type="button" className={primary} disabled={save.isPending || !form.name.trim()}
              onClick={() => save.mutate(form, { onSuccess: (r) => { setForm(null); if (isNew) navigate(`/training/competencies/${r.id}`, { replace: true }); } })}>
        {isNew ? 'Add competency' : 'Save'}</button>
      <button type="button" className={secondary} onClick={() => (isNew ? navigate(-1) : setForm(null))}>Cancel</button>
    </>
  ) : manager && req!.is_active ? (
    <>
      <button type="button" className={secondary} onClick={() => setForm({ ...req!, validity_months: req!.validity_months ? String(req!.validity_months) : '' })}>Edit</button>
      <button type="button" className={cn(ghost, 'text-red-700 hover:bg-red-50')} disabled={remove.isPending}
              onClick={() => {
                if (window.confirm(`Delete "${req!.name}"? If training was ever recorded against it, it is retired instead: hidden from the matrix, records kept.`)) {
                  remove.mutate(undefined, { onSuccess: () => navigate('/training?tab=competencies') });
                }
              }}>Delete</button>
    </>
  ) : manager ? (
    <button type="button" className={secondary} disabled={save.isPending}
            onClick={() => save.mutate({ ...req!, validity_months: req!.validity_months ? String(req!.validity_months) : '', is_active: true } as Form)}>Restore</button>
  ) : null;

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm({ ...form!, [k]: v });
  return (
    <EntryLayout
      back={['/training?tab=competencies', 'Competencies']}
      eyebrow={isNew ? 'New competency' : req!.is_active ? 'Competency' : 'Retired competency'}
      title={isNew ? 'Add competency' : req!.name}
      chips={req && !editing && (
        <>
          <span className={CHIP}>{req.category_display}</span>
          {req.critical && <span className={cn(CHIP, 'border-red-300 bg-red-50 text-red-900')}>Critical</span>}
          {req.validity_months ? <span className={CHIP}>Refresher every {req.validity_months} months</span> : <span className={CHIP}>No refresher period</span>}
          {!req.in_programme && <span className={CHIP}>Excluded from current programme</span>}
        </>
      )}
      buttons={buttons}
      editing={editing}
      errors={[save.error, remove.error]}
      main={(
        <>
          {editing ? (
            <section className="card grid gap-3 p-4 sm:grid-cols-2 sm:p-5">
              <div className="sm:col-span-2"><label className={label} htmlFor="c-name">Competency</label>
                <input id="c-name" className={input} value={form.name} onChange={(e) => set('name', e.target.value)} /></div>
              <div><label className={label} htmlFor="c-cat">Category</label>
                <select id="c-cat" className={input} value={form.category} onChange={(e) => set('category', e.target.value as Category)}>
                  {(['general', 'operational', 'technical', 'management'] as const).map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
                </select></div>
              <div><label className={label} htmlFor="c-ref">Refresher (months)</label>
                <input id="c-ref" type="number" min={0} className={input} value={form.validity_months} onChange={(e) => set('validity_months', e.target.value)} />
                <p className="mt-1 text-xs text-neutral-600">Blank: no refresher.</p></div>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.critical} onChange={(e) => set('critical', e.target.checked)} /> Critical (safety-critical task)</label>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.in_programme} onChange={(e) => set('in_programme', e.target.checked)} /> In the current programme</label>
              <div className="sm:col-span-2"><label className={label} htmlFor="c-crit">Verification criteria</label>
                <textarea id="c-crit" rows={3} className={input} value={form.criteria} onChange={(e) => set('criteria', e.target.value)} /></div>
              <div className="sm:col-span-2"><label className={label} htmlFor="c-basis">Basis (law, procedure, risk)</label>
                <textarea id="c-basis" rows={2} className={input} value={form.basis} onChange={(e) => set('basis', e.target.value)} /></div>
            </section>
          ) : (
            <section className="card space-y-3 p-4 text-sm sm:p-5">
              <div><p className="kicker">Verification criteria</p><p className="mt-1 whitespace-pre-wrap">{req!.criteria || '—'}</p></div>
              <div><p className="kicker">Basis</p><p className="mt-1 whitespace-pre-wrap">{req!.basis || '—'}</p></div>
            </section>
          )}
          <section className="card space-y-2 p-4 sm:p-5">
            <p className="kicker">Role matrix</p>
            <ul className="divide-y divide-divider text-sm">
              {roles.map((role) => (
                <li key={role.id} className="flex items-center justify-between gap-3 py-1.5">
                  <span>{role.name}</span>
                  {editing ? (
                    <select aria-label={`Level for ${role.name}`} className={cn(input, 'w-44')} value={levels[role.id] ?? ''}
                            onChange={(e) => {
                              const next = { ...form.levels };
                              if (e.target.value) next[role.id] = e.target.value as Level;
                              else delete next[role.id];
                              set('levels', next);
                            }}>
                      <option value="">N/A</option>
                      {(['M', 'C', 'A'] as Level[]).map((l) => <option key={l} value={l}>{l} · {LEVEL_LABELS[l]}</option>)}
                    </select>
                  ) : (
                    <span className={cn('text-xs', levels[role.id] ? 'font-medium text-ink' : 'text-neutral-500')}>
                      {levels[role.id] ? `${levels[role.id]} · ${LEVEL_LABELS[levels[role.id]]}` : 'N/A'}
                    </span>
                  )}
                </li>
              ))}
            </ul>
            <p className="text-xs text-neutral-600">Conditional applies only once an employee is assigned the activity; record that on their profile.</p>
          </section>
        </>
      )}
    />
  );
}

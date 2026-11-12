import { useState } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import DocumentTabs from '../components/DocumentTabs';
import { apiError, ghost, input, label, primary } from '../format';
import { useDocumentMutation, useRecordClasses } from '../hooks/useDocuments';
import type { RecordClass } from '../types';

type Draft = Pick<RecordClass, 'name' | 'description' | 'owner_role' | 'storage_location' | 'retention_rule' | 'basis' | 'disposal_method'>
  & { retention_months: string };

const EMPTY: Draft = {
  name: '', description: '', owner_role: '', storage_location: '', retention_months: '', retention_rule: '',
  basis: '', disposal_method: '',
};

function ClassForm({ initial, onDone }: { initial?: RecordClass; onDone: () => void }) {
  const [values, setValues] = useState<Draft>(initial
    ? { ...initial, retention_months: initial.retention_months?.toString() ?? '' }
    : EMPTY);
  const save = useDocumentMutation(() => documentsApi.saveRecordClass({
    ...values, retention_months: values.retention_months ? Number(values.retention_months) : null,
  }, initial?.id));
  const set = (key: keyof Draft, value: string) => setValues((v) => ({ ...v, [key]: value }));
  const field = (key: keyof Draft, title: string, hint?: string) => (
    <label className="block">
      <span className={label}>{title}</span>
      <input className={input} value={values[key]} onChange={(e) => set(key, e.target.value)} />
      {hint && <span className="mt-1 block text-xs text-neutral-600">{hint}</span>}
    </label>
  );
  return (
    <form className="card p-4 sm:p-5 space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined, { onSuccess: onDone }); }}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {field('name', 'Record class', 'e.g. Permits to work, Toolbox talk records')}
        {field('owner_role', 'Record owner')}
        {field('storage_location', 'Storage location', 'e.g. GPS OHS app, HSE office cabinet 2')}
        {field('retention_rule', 'Retention period', 'e.g. 5 years after the work; until employment ends + 6 years')}
        <label className="block">
          <span className={label}>Retention in months, counted from the record date (optional)</span>
          <input className={input} type="number" min={1} value={values.retention_months} onChange={(e) => set('retention_months', e.target.value)} />
          <span className="mt-1 block text-xs text-neutral-600">Leave empty when the period starts from an event; disposal then needs a reason.</span>
        </label>
        {field('basis', 'Basis', 'Law, customer contract, claims or operational need')}
        {field('disposal_method', 'Disposal method', 'e.g. Shredding; secure deletion')}
        {field('description', 'Description (optional)')}
      </div>
      {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
      <div className="flex gap-2">
        <button type="submit" className={primary} disabled={save.isPending}>Save</button>
        <button type="button" className={ghost} onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

/** Records retention schedule (HSP-750 §8): no blanket period; each class has its own. */
export default function RetentionPage() {
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data = [], isLoading } = useRecordClasses();
  const [editing, setEditing] = useState<RecordClass | 'new' | null>(null);
  const toggle = useDocumentMutation((rc: RecordClass) => documentsApi.saveRecordClass({ is_active: !rc.is_active }, rc.id));

  return (
    <div className="mx-auto max-w-6xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Records retention schedule</h1>
          <p className="text-sm text-neutral-600">
            Periods reflect law, customer contracts, incident or claim needs and operational value. Disposal after expiry
            needs the owner’s authorization and secure destruction.
          </p>
        </div>
        {manager && !editing && <button type="button" className={primary} onClick={() => setEditing('new')}>Add record class</button>}
      </div>
      <DocumentTabs />
      {editing && <ClassForm key={editing === 'new' ? 'new' : editing.id} initial={editing === 'new' ? undefined : editing} onDone={() => setEditing(null)} />}

      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : data.length === 0 ? (
        <p className="text-sm text-neutral-600">No record classes yet.</p>
      ) : (
        <div className="overflow-x-auto rounded border border-divider bg-paper">
          <table className="w-full min-w-[860px] text-sm">
            <thead className="border-b border-divider text-left text-xs text-neutral-600">
              <tr>
                <th className="px-3 py-2.5 font-normal">Record class</th><th className="px-3 py-2.5 font-normal">Owner</th>
                <th className="px-3 py-2.5 font-normal">Storage</th><th className="px-3 py-2.5 font-normal">Retention</th>
                <th className="px-3 py-2.5 font-normal">Basis</th><th className="px-3 py-2.5 font-normal">Disposal</th>
                <th className="px-3 py-2.5 font-normal">Records</th>{manager && <th className="px-3 py-2.5" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {data.map((rc) => (
                <tr key={rc.id} className={cn(!rc.is_active && 'text-neutral-500')}>
                  <td className="px-3 py-2.5">{rc.name}{!rc.is_active && ' (not in use)'}</td>
                  <td className="px-3 py-2.5">{rc.owner_role}</td>
                  <td className="px-3 py-2.5">{rc.storage_location}</td>
                  <td className="px-3 py-2.5">{rc.retention_rule}</td>
                  <td className="px-3 py-2.5">{rc.basis || '—'}</td>
                  <td className="px-3 py-2.5">{rc.disposal_method}</td>
                  <td className="px-3 py-2.5">{rc.record_count}</td>
                  {manager && (
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <button type="button" className="link text-xs" onClick={() => setEditing(rc)}>Edit</button>{' · '}
                      <button type="button" className="link text-xs" onClick={() => toggle.mutate(rc)}>{rc.is_active ? 'Retire' : 'Reuse'}</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {toggle.error && <p role="alert" className="text-sm text-red-700">{apiError(toggle.error)}</p>}
      <p className="text-xs text-neutral-600">
        Superseded master documents are kept as identified archive copies under the class chosen on each document.
      </p>
    </div>
  );
}

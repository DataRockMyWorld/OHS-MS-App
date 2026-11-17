import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { apiError, primary, secondary } from '@/features/context/format';
import { legalApi } from '../api';
import { DECISION_GROUPS, renewalGroups, sourceGroups } from '../components/fields';
import { useRemove, useRequirements, useSave, useSources } from '../hooks';

type Table = 'sources' | 'renewals' | 'decisions';
const TITLES: Record<Table, [string, string]> = {
  sources: ['Legal source', 'New legal source'], renewals: ['Renewal', 'New renewal'], decisions: ['Applicability decision', 'New decision'],
};
/** Related records come as {id, …}; the form holds their id. */
const LINKS: Record<Table, string | null> = { sources: 'superseded_by', renewals: 'requirement', decisions: null };

/** A legal source, renewal or applicability decision: read, edit (HSE), delete. */
export default function RecordPage({ table }: { table: Table }) {
  const { id } = useParams();
  const creating = !id;
  const navigate = useNavigate();
  const { user } = useAuth();
  const manager = hasCapability(user, 'ohs.manage');
  const { data: record, isLoading } = useQuery({
    queryKey: ['legal', table, 'one', id], enabled: !!id,
    queryFn: () => (legalApi[table].get(id!) as Promise<unknown>).then((r) => r as Record<string, unknown>),
  });
  const { data: sources = [] } = useSources();
  const { data: reqs = [] } = useRequirements();
  const save = useSave(table);
  const remove = useRemove(table);
  const groups = useMemo(() => (table === 'sources'
    ? sourceGroups(sources.filter((s) => s.id !== id).map((s) => [s.id, `${s.code} · ${s.title}`]))
    : table === 'renewals' ? renewalGroups(reqs.map((r) => [r.id, `${r.ref} · ${r.theme || r.party}`])) : DECISION_GROUPS),
  [table, sources, reqs, id]);
  const link = LINKS[table];
  const [editing, setEditing] = useState(creating);
  const [values, setValues] = useState<Values>({});

  useEffect(() => {
    const base = record ?? {};
    const v = toValues(base, groups);
    if (link) v[link] = (base[link] as { id: string } | null)?.id ?? '';
    setValues(v);
    // values come from the record; groups only change their option labels
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [record]);

  if (!creating && isLoading) return <p className="px-8 py-8 text-sm text-neutral-600">Loading…</p>;
  if (!creating && !record) return <p className="px-8 py-8 text-sm text-neutral-600">Not found.</p>;

  const ref = String(record?.ref ?? record?.code ?? '');
  const back = `/legal?tab=${table}`;
  const display = record && link ? { ...record, [link]: (record[link] as { id: string } | null)?.id ?? '' } : record;
  const submit = () => save.mutate({ id, data: { ...toPayload(values, groups), ...(link ? { [link]: values[link] || null } : {}) } }, {
    onSuccess: (saved) => {
      setEditing(false);
      if (creating) navigate(`/legal/${table}/${(saved as { id: string }).id}`, { replace: true });
    },
  });

  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={back} className="link text-sm">← Legal register</Link>
          <h1 className="mt-1 font-heading text-[26px] font-medium text-ink">
            {creating ? TITLES[table][1] : `${ref} · ${String(record!.title ?? record!.document_type ?? record!.question ?? '').slice(0, 70)}`}
          </h1>
          <p className="text-sm text-neutral-600">{TITLES[table][0]}</p>
        </div>
        {manager && !editing && record && (
          <div className="flex gap-2">
            <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
            <button type="button" className={secondary} onClick={() => {
              if (window.confirm(`Delete ${ref}? It stays in the history and its ID is never reused.`)) {
                remove.mutate(id!, { onSuccess: () => navigate(back) });
              }
            }}>Delete</button>
          </div>
        )}
      </div>
      {remove.error && <p role="alert" className="text-sm text-red-700">{apiError(remove.error)}</p>}
      {table === 'renewals' && record && !editing && (
        <p className="card p-4 sm:p-5 text-sm">Status / alert: <b>{String(record.alert_display)}</b>
          {record.days_to_expiry !== null && ` · ${String(record.days_to_expiry)} days to expiry`}. Check validity before relying on a
          certificate; a lapsed authorisation restricts the affected activities (HSP-613).</p>
      )}
      {table === 'sources' && record && !editing && (
        <p className="card p-4 sm:p-5 text-sm">{String(record.requirements ?? 0)} obligations drawn from this source.{' '}
          <Link className="link" to={`/legal?source=${String(record.code)}`}>Show them</Link></p>
      )}
      <EntryFields groups={groups} entry={display} values={values} editing={editing}
                   onChange={(name, v) => setValues((prev) => ({ ...prev, [name]: v }))} />
      {editing && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add' : 'Save changes'}</button>
          <button type="button" className={secondary} onClick={() => (creating ? navigate(back) : setEditing(false))}>Cancel</button>
          {save.error && <p role="alert" className="text-sm text-red-700">{apiError(save.error)}</p>}
        </div>
      )}
    </div>
  );
}

import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { hasCapability } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import EntryLayout from '@/features/context/components/EntryLayout';
import { EntryFields } from '@/features/context/components/EntryForm';
import { toPayload, toValues, type Values } from '@/features/context/components/fields';
import { primary, secondary } from '@/features/context/format';
import { legalApi } from '../api';
import { DECISION_GROUPS, renewalGroups, sourceGroups } from '../components/fields';
import { useRemove, useRequirements, useSave, useSources } from '../hooks';
import { ALERT_CELL, type Alert } from '../types';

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

  if (!creating && isLoading) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Loading…</p>;
  if (!creating && !record) return <p className="px-4 py-8 text-sm text-neutral-600 lg:px-8">Not found.</p>;

  const ref = String(record?.ref ?? record?.code ?? '');
  const back = `/legal?tab=${table}`;
  const display = record && link ? { ...record, [link]: (record[link] as { id: string } | null)?.id ?? '' } : record;
  const submit = () => save.mutate({ id, data: { ...toPayload(values, groups), ...(link ? { [link]: values[link] || null } : {}) } }, {
    onSuccess: (saved) => {
      setEditing(false);
      if (creating) navigate(`/legal/${table}/${(saved as { id: string }).id}`, { replace: true });
    },
  });

  const cancel = () => {
    save.reset();
    if (creating) { navigate(back); return; }
    setValues({ ...toValues(record!, groups), ...(link && { [link]: (record![link] as { id: string } | null)?.id ?? '' }) });
    setEditing(false);
  };
  const buttons = editing ? (
    <>
      <button type="button" className={secondary} onClick={cancel}>Cancel</button>
      <button type="button" className={primary} onClick={submit} disabled={save.isPending}>{creating ? 'Add' : 'Save changes'}</button>
    </>
  ) : manager && record ? (
    <>
      <button type="button" className={primary} onClick={() => setEditing(true)}>Edit</button>
      <button type="button" className={secondary} disabled={remove.isPending} onClick={() => {
        if (window.confirm(`Delete ${ref}? It stays in the history and its ID is never reused.`)) {
          remove.mutate(id!, { onSuccess: () => navigate(back) });
        }
      }}>Delete</button>
    </>
  ) : null;

  return (
    <EntryLayout back={[back, 'Legal register']} editing={editing} buttons={buttons} errors={[remove.error, save.error]}
      eyebrow={creating ? 'New' : <>{ref} <span className="font-normal">· {TITLES[table][0]}</span></>}
      title={creating ? TITLES[table][1] : String(record!.title ?? record!.document_type ?? record!.question ?? ref)}
      chips={record && (table === 'renewals' ? (
        <>
          <span className={cn('rounded-sm px-1.5 py-0.5', ALERT_CELL[record.alert as Alert])}>{String(record.alert_display)}</span>
          {record.days_to_expiry !== null && <span className="text-neutral-600">{String(record.days_to_expiry)} days to expiry</span>}
        </>
      ) : table === 'sources' ? (
        <Link className="link" to={`/legal?source=${String(record.code)}`}>{String(record.requirements ?? 0)} obligations drawn from this source</Link>
      ) : null)}
      main={<EntryFields groups={groups} entry={display} values={values} editing={editing}
                         onChange={(name, v) => setValues((prev) => ({ ...prev, [name]: v }))} />}
    />
  );
}

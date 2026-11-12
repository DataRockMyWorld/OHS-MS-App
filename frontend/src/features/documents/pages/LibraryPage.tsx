import { useState } from 'react';
import { Link } from 'react-router-dom';
import { cn, formatDate } from '@/lib/utils';
import DocumentTabs from '../components/DocumentTabs';
import { input, revisionLabel } from '../format';
import { useDocuments } from '../hooks/useDocuments';
import { CATEGORY_LABELS, type DocumentCategory } from '../types';

const GROUPS: { label: string; categories: DocumentCategory[] }[] = [
  { label: 'All', categories: [] },
  { label: 'Policies & system', categories: ['policy', 'manual', 'system_procedure'] },
  { label: 'SOPs & instructions', categories: ['operational_sop', 'work_instruction', 'functional_sop', 'temporary_instruction'] },
  { label: 'Forms', categories: ['form'] },
  { label: 'External', categories: ['external'] },
];

/**
 * The current documents members use. Only revisions in effect are listed;
 * drafts and superseded revisions stay in the register.
 */
export default function LibraryPage() {
  const [q, setQ] = useState('');
  const [group, setGroup] = useState(0);
  const [forMe, setForMe] = useState(false);
  const categories = GROUPS[group].categories;
  const { data = [], isLoading } = useDocuments({
    state: 'current', q: q.trim() || undefined, category: categories.join(',') || undefined,
    for_me: forMe ? 1 : undefined,
  });

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-5 lg:px-8 lg:py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-medium text-ink">Documents</h1>
          <p className="text-sm text-neutral-600">
            Current approved policies, procedures, instructions, forms and external references.
          </p>
        </div>
        <Link to="/documents/change-requests?new=1" className="link text-sm">Request a new document or a change</Link>
      </div>
      <DocumentTabs />

      <div className="flex flex-wrap items-center gap-2">
        <input className={cn(input, 'max-w-xs')} type="search" placeholder="Search ID or title" value={q}
               onChange={(e) => setQ(e.target.value)} aria-label="Search documents" />
        <div className="flex flex-wrap gap-1.5">
          {GROUPS.map((g, i) => (
            <button key={g.label} type="button" aria-pressed={group === i} onClick={() => setGroup(i)}
                    className={cn('rounded-sm px-2.5 py-1 text-xs',
                      group === i ? 'bg-accent-100 text-accent-800' : 'border border-divider text-neutral-700')}>
              {g.label}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-1.5 text-sm text-neutral-700">
          <input type="checkbox" checked={forMe} onChange={(e) => setForMe(e.target.checked)} />
          For my role
        </label>
      </div>

      {isLoading ? <p className="text-sm text-neutral-600">Loading…</p> : data.length === 0 ? (
        <p className="text-sm text-neutral-600">No current documents match.</p>
      ) : (
        <ul className="divide-y divide-divider rounded border border-divider bg-paper">
          {data.map((d) => (
            <li key={d.id}>
              <Link to={`/documents/${d.id}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 px-4 py-3 hover:bg-ink/[0.03]">
                <span className="font-mono text-[11px] font-semibold text-neutral-600">{d.doc_number}</span>
                <span className="min-w-0 flex-1 text-ink">{d.title}</span>
                <span className="text-xs text-neutral-600">
                  {CATEGORY_LABELS[d.category]}
                  {d.current && ` · ${revisionLabel(d.current, d.category)} · effective ${formatDate(d.current.effective_date)}`}
                  {d.site_name && ` · ${d.site_name}`}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

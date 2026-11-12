import { useState } from 'react';
import { cn } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import { apiError, ghost, input, label, primary } from '../format';
import { useDocumentMutation } from '../hooks/useDocuments';
import { CATEGORY_LABELS, type DocumentCategory, type DocumentStub } from '../types';

/**
 * Document change request (GPS-HSF-750-01). Any member can ask for a change
 * to a document, or for a new one; the HSE Manager decides.
 */
export default function ChangeRequestForm({ document, onDone, onCancel }: {
  document?: DocumentStub; onDone: () => void; onCancel: () => void;
}) {
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState<DocumentCategory | ''>('');
  const [description, setDescription] = useState('');
  const submit = useDocumentMutation(() => documentsApi.submitChangeRequest(
    document
      ? { document: document.id, description }
      : { proposed_title: title, proposed_category: category, description },
  ));
  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); submit.mutate(undefined, { onSuccess: onDone }); }}>
      {document ? (
        <p className="text-sm">Change to <b className="font-mono text-xs">{document.doc_number}</b> {document.title}</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block"><span className={label}>Proposed title</span>
            <input className={input} required value={title} onChange={(e) => setTitle(e.target.value)} /></label>
          <label className="block"><span className={label}>Kind of document (if known)</span>
            <select className={input} value={category} onChange={(e) => setCategory(e.target.value as DocumentCategory | '')}>
              <option value="">Not sure</option>
              {(Object.keys(CATEGORY_LABELS) as DocumentCategory[]).map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
            </select></label>
        </div>
      )}
      <label className="block">
        <span className={label}>What should change, and why?</span>
        <textarea className={cn(input, 'min-h-[96px]')} required value={description} onChange={(e) => setDescription(e.target.value)}
                  placeholder="e.g. Step 4 doesn't cover tank-top work in the rain; a near miss at Station A showed…" />
      </label>
      {submit.error && <p role="alert" className="text-sm text-red-700">{apiError(submit.error)}</p>}
      <div className="flex gap-2">
        <button type="submit" className={primary} disabled={submit.isPending}>Send to HSE</button>
        <button type="button" className={ghost} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

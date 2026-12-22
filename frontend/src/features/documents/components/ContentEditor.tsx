import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowDownIcon, ArrowUpIcon, PlusIcon, TrashIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { cn } from '@/lib/utils';
import { documentsApi } from '../api/documentsApi';
import { apiError, ghost, openBlob, primary, secondary, sectionNumbers, SOP_LAYOUT } from '../format';
import { docKeys, useDocumentMutation } from '../hooks/useDocuments';
import type { Block, DocContent, DocSection, DocumentDetail, Revision } from '../types';

const BLOCK_LABEL: Record<Block['type'], string> = {
  paragraph: 'Paragraph', subheading: 'Sub-heading', bullets: 'Bullet list', table: 'Table',
};

function newBlock(type: Block['type']): Block {
  if (type === 'table') return { type, rows: [['Heading', 'Heading'], ['', '']] };
  if (type === 'bullets') return { type, items: [''] };
  return { type, text: '' };
}

/** Text with **bold** and line breaks, as on the printed page. */
export function RichText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((part, i) => {
        const bold = part.startsWith('**') && part.endsWith('**') && part.length > 4;
        const body = bold ? part.slice(2, -2) : part;
        const lines = body.split('\n').flatMap((line, j) => (j ? [<br key={`b${j}`} />, line] : [line]));
        return bold ? <strong key={i}>{lines}</strong> : <span key={i}>{lines}</span>;
      })}
    </>
  );
}

function TableView({ block }: { block: Extract<Block, { type: 'table' }> }) {
  const total = (block.widths ?? block.rows[0].map(() => 1)).reduce((a, b) => a + b, 0);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[480px] border-collapse text-[13px] leading-snug">
        <colgroup>{(block.widths ?? block.rows[0].map(() => 1)).map((w, i) => <col key={i} style={{ width: `${(w / total) * 100}%` }} />)}</colgroup>
        <tbody>
          {block.rows.map((row, r) => (
            <tr key={r} className={r === 0 ? 'bg-[#E7EBEF] font-semibold' : undefined}>
              {row.map((cell, c) => <td key={c} className="border border-[#C9CFD6] px-2.5 py-2 align-middle"><RichText text={cell} /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The approved text, laid out like the PDF body. */
export function ContentView({ content, numberSubheadings = false }: { content: DocContent; numberSubheadings?: boolean }) {
  const numbers = sectionNumbers(content.sections);
  return (
    <article className="space-y-5 text-[14px] leading-relaxed text-ink">
      {content.sections.map((section, s) => {
        let sub = 0;
        return (
        <section key={s} id={`section-${s}`} className="space-y-2.5">
          <h3 className="font-heading text-[17px] font-semibold">{numbers[s] && `${numbers[s]}. `}{section.heading}</h3>
          {section.blocks.map((block, b) => {
            if (block.type === 'paragraph') return <p key={b}><RichText text={block.text} /></p>;
            if (block.type === 'subheading') {
              sub += 1;
              return <h4 key={b} className="pt-1 font-semibold">{numberSubheadings && numbers[s] && `${numbers[s]}.${sub} `}{block.text}</h4>;
            }
            if (block.type === 'bullets') {
              return <ul key={b} className="list-disc space-y-1 pl-6">{block.items.map((item, i) => <li key={i}><RichText text={item} /></li>)}</ul>;
            }
            return <TableView key={b} block={block} />;
          })}
        </section>
        );
      })}
    </article>
  );
}

/** A textarea that grows with its text. */
function Grow({ value, onChange, className, label, placeholder }: {
  value: string; onChange: (v: string) => void; className?: string; label: string; placeholder?: string;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [value]);
  return (
    <textarea ref={ref} rows={1} aria-label={label} placeholder={placeholder} value={value}
              onChange={(e) => onChange(e.target.value)}
              className={cn('block w-full resize-none overflow-hidden focus:outline-none', className)} />
  );
}

function IconButton({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} disabled={disabled} onClick={onClick}
            className="rounded p-1 text-neutral-500 hover:bg-ink/[0.07] hover:text-ink disabled:opacity-30">
      {children}
    </button>
  );
}

function TableEditor({ block, onChange }: { block: Extract<Block, { type: 'table' }>; onChange: (b: Block) => void }) {
  const columns = block.rows[0].length;
  const set = (r: number, c: number, value: string) =>
    onChange({ ...block, rows: block.rows.map((row, i) => (i === r ? row.map((cell, j) => (j === c ? value : cell)) : row)) });
  const addRow = () => onChange({ ...block, rows: [...block.rows, Array(columns).fill('')] });
  const removeRow = (r: number) => onChange({ ...block, rows: block.rows.filter((_, i) => i !== r) });
  const addColumn = () => {
    const widths = block.widths ? [...block.widths, block.widths.reduce((a, b) => a + b, 0) / columns] : undefined;
    onChange({ ...block, rows: block.rows.map((row, i) => [...row, i === 0 ? 'Heading' : '']), widths });
  };
  const removeColumn = (c: number) => onChange({
    ...block, rows: block.rows.map((row) => row.filter((_, j) => j !== c)), widths: block.widths?.filter((_, j) => j !== c),
  });
  const total = (block.widths ?? block.rows[0].map(() => 1)).reduce((a, b) => a + b, 0);
  return (
    <div className="space-y-2">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] border-collapse text-[13px] leading-snug">
          <colgroup>
            {(block.widths ?? block.rows[0].map(() => 1)).map((w, i) => <col key={i} style={{ width: `${(w / total) * 100}%` }} />)}
            <col style={{ width: 28 }} />
          </colgroup>
          <thead>
            <tr>
              {block.rows[0].map((_, c) => (
                <th key={c} className="pb-0.5 text-right font-normal">
                  <IconButton label={`Remove column ${c + 1}`} disabled={columns === 1} onClick={() => removeColumn(c)}>
                    <XMarkIcon className="h-3.5 w-3.5" />
                  </IconButton>
                </th>
              ))}
              <th />
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, r) => (
              <tr key={r} className={r === 0 ? 'bg-[#E7EBEF] font-semibold' : undefined}>
                {row.map((cell, c) => (
                  <td key={c} className="border border-[#C9CFD6] p-0 align-top focus-within:outline focus-within:outline-2 focus-within:outline-accent">
                    <Grow value={cell} onChange={(v) => set(r, c, v)} label={`${r === 0 ? 'Header' : `Row ${r}`}, column ${c + 1}`}
                          className="bg-transparent px-2.5 py-2" />
                  </td>
                ))}
                <td className="pl-1 align-middle">
                  {r > 0 && (
                    <IconButton label={`Remove row ${r}`} disabled={block.rows.length <= 2} onClick={() => removeRow(r)}>
                      <XMarkIcon className="h-3.5 w-3.5" />
                    </IconButton>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex gap-2 text-xs">
        <button type="button" className="link" onClick={addRow}>+ Row</button>
        <button type="button" className="link" disabled={columns >= 8} onClick={addColumn}>+ Column</button>
        <span className="text-neutral-500">The first row is the header.</span>
      </div>
    </div>
  );
}

function BlockEditor({ block, index, count, onChange, onMove, onRemove }: {
  block: Block; index: number; count: number; onChange: (b: Block) => void; onMove: (d: -1 | 1) => void; onRemove: () => void;
}) {
  return (
    <div className="group rounded-md border border-transparent px-3 py-2 hover:border-divider focus-within:border-divider">
      <div className="mb-1 flex items-center gap-1">
        <span className="mr-auto text-[11px] uppercase tracking-wide text-neutral-500">{BLOCK_LABEL[block.type]}</span>
        <IconButton label="Move up" disabled={index === 0} onClick={() => onMove(-1)}><ArrowUpIcon className="h-4 w-4" /></IconButton>
        <IconButton label="Move down" disabled={index === count - 1} onClick={() => onMove(1)}><ArrowDownIcon className="h-4 w-4" /></IconButton>
        <IconButton label={`Delete ${BLOCK_LABEL[block.type].toLowerCase()}`} onClick={onRemove}><TrashIcon className="h-4 w-4" /></IconButton>
      </div>
      {block.type === 'paragraph' && (
        <Grow value={block.text} onChange={(text) => onChange({ ...block, text })} label="Paragraph" placeholder="Write the paragraph…"
              className="bg-transparent text-[14px] leading-relaxed text-ink" />
      )}
      {block.type === 'subheading' && (
        <input className="w-full bg-transparent text-[15px] font-semibold text-ink focus:outline-none" aria-label="Sub-heading"
               placeholder="Sub-heading" value={block.text} onChange={(e) => onChange({ ...block, text: e.target.value })} />
      )}
      {block.type === 'bullets' && (
        <div className="flex gap-2 text-[14px] leading-relaxed">
          <span aria-hidden className="select-none whitespace-pre text-neutral-500">{block.items.map(() => '•').join('\n')}</span>
          <Grow value={block.items.join('\n')} onChange={(v) => onChange({ ...block, items: v.split('\n') })}
                label="Bullets, one per line" placeholder="One bullet per line" className="bg-transparent text-ink" />
        </div>
      )}
      {block.type === 'table' && <TableEditor block={block} onChange={onChange} />}
    </div>
  );
}

function AddBlock({ onAdd }: { onAdd: (type: Block['type']) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 px-3 text-xs">
      <span className="text-neutral-500">Add</span>
      {(Object.keys(BLOCK_LABEL) as Block['type'][]).map((type) => (
        <button key={type} type="button" onClick={() => onAdd(type)}
                className="inline-flex items-center gap-1 rounded-sm border border-divider bg-paper px-2 py-1 text-neutral-700 hover:border-accent hover:text-accent">
          <PlusIcon className="h-3 w-3" /> {BLOCK_LABEL[type]}
        </button>
      ))}
    </div>
  );
}

function move<T>(list: T[], index: number, by: number): T[] {
  const next = [...list];
  const [item] = next.splice(index, 1);
  next.splice(index + by, 0, item);
  return next;
}

/** What is sent: trimmed text, blank bullets and empty paragraphs left out. */
function tidy(content: DocContent): DocContent {
  return {
    sections: content.sections.map((s) => ({
      heading: s.heading.trim(),
      ...(s.appendix ? { appendix: true } : {}),
      blocks: s.blocks.flatMap((b): Block[] => {
        if (b.type === 'bullets') {
          const items = b.items.map((i) => i.trim()).filter(Boolean);
          return items.length ? [{ type: 'bullets', items }] : [];
        }
        if (b.type === 'table') return [b];
        return b.text.trim() ? [{ ...b, text: b.text.trim() }] : [];
      }),
    })),
  };
}

const STARTER: DocContent = { sections: [{ heading: 'Purpose and scope', blocks: [{ type: 'paragraph', text: '' }] }] };

/**
 * The text of a document written in the app. A draft is edited section by
 * section; an approved revision is shown read-only, as it prints.
 */
export default function ContentEditor({ document, revision }: { document: DocumentDetail; revision: Revision }) {
  const qc = useQueryClient();
  const key = [...docKeys.all, 'content', revision.id];
  const { data, isLoading, error } = useQuery({ queryKey: key, queryFn: () => documentsApi.content(revision.id) });
  const [draft, setDraft] = useState<DocContent | null>(null);
  const [selected, setSelected] = useState(0);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<unknown>(null);

  useEffect(() => { setDraft(data?.content ?? null); }, [data]);

  const save = useDocumentMutation((content: DocContent) => documentsApi.saveContent(revision.id, content));
  const saved = data?.content ?? null;
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);
  const editable = Boolean(data?.editable);

  if (isLoading) return <p className="text-sm text-neutral-600">Loading the text…</p>;
  if (error) return <p role="alert" className="text-sm text-red-700">{apiError(error)}</p>;

  async function preview() {
    setPreviewError(null);
    setPreviewing(true);
    try {
      const blob = await documentsApi.preview(revision.id);
      openBlob(blob, `${document.doc_number}_Rev${String(revision.revision_number).padStart(2, '0')}_preview.pdf`);
    } catch (e) {
      setPreviewError(e);
    } finally {
      setPreviewing(false);
    }
  }

  if (!draft) {
    if (!editable) return <p className="text-sm text-neutral-600">This revision is controlled as an uploaded PDF.</p>;
    return (
      <div className="card space-y-3 p-5">
        <p className="text-sm text-neutral-700">
          This draft is controlled as an uploaded PDF. Write it in the app instead and the PDF is produced in the GPS layout
          (cover, revision history, Prepared / Reviewed / Approved on every page) when approval is recorded.
          {revision.has_file && ' Saving the text replaces the uploaded draft PDF.'}
        </p>
        <button type="button" className={primary} onClick={() => setDraft(STARTER)}>Write in the app</button>
      </div>
    );
  }

  const sections = draft.sections;
  const current = Math.min(selected, sections.length - 1);
  const section = sections[current];
  const setSections = (next: DocSection[]) => setDraft({ sections: next });
  const setSection = (patch: Partial<DocSection>) => setSections(sections.map((s, i) => (i === current ? { ...s, ...patch } : s)));
  const setBlocks = (blocks: Block[]) => setSection({ blocks });
  const numbers = sectionNumbers(sections);
  const sop = SOP_LAYOUT.includes(document.category);
  const setAppendix = (on: boolean) => setSections(sections.map((s, i) => {
    if (i !== current) return s;
    const { appendix: _drop, ...rest } = s;
    return on ? { ...rest, appendix: true } : rest;
  }));

  const outline = (
    <nav aria-label="Sections" className="card p-2 lg:sticky lg:top-4">
      <ol className="space-y-0.5 text-sm">
        {sections.map((s, i) => (
          <li key={i}>
            <button type="button" onClick={() => {
              setSelected(i);
              if (!editable) window.document.getElementById(`section-${i}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }} aria-current={editable && i === current ? 'true' : undefined}
                    className={cn('flex w-full gap-2 rounded px-2 py-1.5 text-left',
                      editable && i === current ? 'bg-accent-100 font-semibold text-accent-800' : 'text-neutral-700 hover:bg-ink/[0.05]')}>
              <span className="w-5 shrink-0 text-right tabular-nums text-neutral-500">{numbers[i] ? `${numbers[i]}.` : '·'}</span>
              <span className="min-w-0">{s.heading || <i className="text-neutral-500">Untitled</i>}</span>
            </button>
          </li>
        ))}
      </ol>
      {editable && (
        <button type="button" className="mt-1 flex w-full items-center gap-1.5 rounded px-2 py-1.5 text-sm text-accent hover:bg-accent/10"
                onClick={() => { setSections([...sections, { heading: '', blocks: [{ type: 'paragraph', text: '' }] }]); setSelected(sections.length); }}>
          <PlusIcon className="h-4 w-4" /> Add section
        </button>
      )}
    </nav>
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="mr-auto text-sm text-neutral-700">
          {editable
            ? <>Rev {revision.revision_number} draft. Sections{sop && ' and sub-headings'} are numbered when printed, appendices are not; wrap words in <code className="rounded bg-ink/[0.06] px-1">**double stars**</code> for bold.</>
            : <>Rev {revision.revision_number} as approved. Start a revision to change the text.</>}
        </p>
        <button type="button" className={secondary} disabled={previewing || dirty}
                title={dirty ? 'Save first: the preview shows the saved text' : undefined} onClick={() => void preview()}>
          {previewing ? 'Preparing PDF…' : 'Preview PDF'}
        </button>
      </div>
      {previewError ? <p role="alert" className="text-sm text-red-700">{apiError(previewError)}</p> : null}

      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[250px_minmax(0,1fr)]">
        {outline}
        {editable ? (
          <div className="card min-w-0 space-y-3 p-4 sm:p-5">
            <div className="flex items-center gap-2 border-b border-divider pb-3">
              {numbers[current] && <span className="font-heading text-lg tabular-nums text-neutral-500">{numbers[current]}.</span>}
              <input className="min-w-0 flex-1 bg-transparent font-heading text-lg font-semibold text-ink focus:outline-none"
                     aria-label="Section heading" placeholder="Section heading" value={section.heading}
                     onChange={(e) => setSection({ heading: e.target.value })} />
              <label className="flex shrink-0 items-center gap-1.5 text-xs text-neutral-600" title="Printed without a number, after the numbered sections">
                <input type="checkbox" checked={Boolean(section.appendix)} onChange={(e) => setAppendix(e.target.checked)} /> Appendix
              </label>
              <IconButton label="Move section up" disabled={current === 0} onClick={() => { setSections(move(sections, current, -1)); setSelected(current - 1); }}>
                <ArrowUpIcon className="h-4 w-4" />
              </IconButton>
              <IconButton label="Move section down" disabled={current === sections.length - 1} onClick={() => { setSections(move(sections, current, 1)); setSelected(current + 1); }}>
                <ArrowDownIcon className="h-4 w-4" />
              </IconButton>
              <IconButton label="Delete section" disabled={sections.length === 1} onClick={() => {
                if (window.confirm(`Delete ${numbers[current] ? `section ${numbers[current]}` : 'this appendix'}${section.heading ? ` “${section.heading}”` : ''}?`)) {
                  setSections(sections.filter((_, i) => i !== current));
                  setSelected(Math.max(0, current - 1));
                }
              }}>
                <TrashIcon className="h-4 w-4" />
              </IconButton>
            </div>
            <div className="-mx-3 space-y-1">
              {section.blocks.map((block, b) => (
                <BlockEditor key={`${current}-${b}`} block={block} index={b} count={section.blocks.length}
                             onChange={(next) => setBlocks(section.blocks.map((x, i) => (i === b ? next : x)))}
                             onMove={(d) => setBlocks(move(section.blocks, b, d))}
                             onRemove={() => setBlocks(section.blocks.filter((_, i) => i !== b))} />
              ))}
              {section.blocks.length === 0 && <p className="px-3 text-sm text-neutral-500">This section is empty.</p>}
            </div>
            <div className="-mx-3"><AddBlock onAdd={(type) => setBlocks([...section.blocks, newBlock(type)])} /></div>
          </div>
        ) : (
          <div className="card min-w-0 p-5 sm:p-7"><ContentView content={draft} numberSubheadings={sop} /></div>
        )}
      </div>

      {editable && dirty && (
        <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center justify-end gap-2 border-t border-divider bg-canvas/95 px-4 py-3 backdrop-blur lg:mx-0 lg:rounded lg:border lg:bg-paper">
          <span className="mr-auto text-xs text-neutral-600">Unsaved changes to the text.</span>
          {save.error ? <span role="alert" className="w-full text-sm text-red-700 sm:w-auto">{apiError(save.error)}</span> : null}
          <button type="button" className={ghost} onClick={() => { setDraft(saved); save.reset(); }}>Cancel</button>
          <button type="button" className={primary} disabled={save.isPending} onClick={() => {
            save.mutate(tidy(draft), { onSuccess: (r) => qc.setQueryData(key, r) });
          }}>
            {save.isPending ? 'Saving…' : 'Save text'}
          </button>
        </div>
      )}
    </div>
  );
}

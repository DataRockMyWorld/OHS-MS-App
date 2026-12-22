import type { DocumentCategory, RevisionState, RevisionSummary } from './types';

export const btn = 'inline-flex h-9 items-center justify-center rounded-md border px-4 text-sm disabled:opacity-50';
export const primary = `${btn} border-accent text-accent hover:bg-accent/[0.12]`;
export const secondary = `${btn} border-divider bg-paper text-ink hover:bg-ink/[0.07]`;
export const ghost = `${btn} border-transparent text-accent hover:bg-accent/10`;
export const input =
  'w-full rounded-md border border-divider bg-paper px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none';
export const label = 'mb-1 block text-sm text-neutral-700';

export function apiError(error: unknown): string | null {
  if (!error) return null;
  const data = (error as { response?: { data?: unknown } }).response?.data;
  if (data && typeof data === 'object') {
    const text = Object.entries(data as Record<string, unknown>)
      .flatMap(([key, value]) => (Array.isArray(value) ? value : [value])
        .filter((v) => typeof v === 'string')
        .map((v) => (key === 'detail' || key === 'non_field_errors' ? v : `${key.replace(/_/g, ' ')}: ${v}`)))
      .join(' ');
    if (text) return text;
  }
  return 'Something went wrong. Please try again.';
}

export function today(): string {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
}

/** "Rev 2", or the issuer's edition for external documents. */
export function revisionLabel(rev: Pick<RevisionSummary, 'revision_number' | 'edition'>, category: DocumentCategory): string {
  if (category === 'external') return rev.edition ? `Edition ${rev.edition}` : `Edition ${rev.revision_number + 1}`;
  return `Rev ${rev.revision_number}`;
}

export const STATE_TONE: Record<RevisionState, string> = {
  draft: 'border-neutral-400 text-neutral-700',
  approved: 'border-accent-400 bg-accent-100 text-accent-800',
  scheduled: 'border-accent-400 bg-accent-100 text-accent-800',
  current: 'border-emerald-600 bg-emerald-50 text-emerald-800',
  superseded: 'border-neutral-300 bg-neutral-100 text-neutral-600',
  expired: 'border-red-300 bg-red-50 text-red-800',
  withdrawn: 'border-red-300 bg-red-50 text-red-800',
  cancelled: 'border-neutral-300 text-neutral-500 line-through',
};

/** Open a fetched file in a new tab (PDF viewer on phones and desktops). */
export function openBlob(blob: Blob, filename: string, download = false): void {
  const url = URL.createObjectURL(blob);
  if (download) {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
  } else {
    window.open(url, '_blank', 'noopener');
  }
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/** Section numbers as printed: '1', '2', … and '' for appendices. */
export function sectionNumbers(sections: { appendix?: boolean }[]): string[] {
  let n = 0;
  return sections.map((s) => (s.appendix ? '' : String(++n)));
}

/** SOPs and work instructions print a Contents page and number their sub-sections (8.1, 8.2 …). */
export const SOP_LAYOUT: DocumentCategory[] = ['operational_sop', 'work_instruction', 'functional_sop'];

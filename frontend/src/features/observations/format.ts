/** "2026-10-01" → "Oct 2026": the month a report earns credit in. */
export function creditLabel(month: string): string {
  return new Date(`${month}T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
}

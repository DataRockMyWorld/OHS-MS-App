/** Work waiting on the viewer, counted from its source module (`apps/dashboard/services.py`). */
export interface AttentionItem {
  key: string;
  count: number;
  label: string;
  detail: string;
  cta: string;
  /** The source list, pre-filtered. */
  to: string;
  /** review: a decision others are waiting on; due: dated work. */
  tone: 'review' | 'due' | 'watch';
}

export interface GlanceRow {
  key: string;
  label: string;
  /** null = not entered (or a rate without hours worked), never zero. */
  value: number | null;
  unit: 'count' | 'ratio' | 'rate' | 'not_applicable';
  /** The list the figure was counted from; null when the viewer can't open it. */
  to: string | null;
  note: string;
  /** Denominator for ratios (PI target). */
  of: number | null;
}

export interface ReportStatus {
  month: string;
  state: 'approved' | 'not_approved' | 'in_progress';
  approved: { revision: number; approved_at: string } | null;
  link: string | null;
}

export interface Overview {
  attention: AttentionItem[];
  glance: { month: string; rows: GlanceRow[]; report: ReportStatus };
}

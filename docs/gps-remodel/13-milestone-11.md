# Milestone 11 — Objectives, targets and programmes (GPS-HSF-620)

Branch `gps/m11-objectives` (from `gps/m10-legal`).

The yearly OHS objectives register lives in the app, one register with a year switch. It replaces the 2026 workbook (`GPS-HSF-620-001_Objectives_2026_Controlled.xlsx`) and the proposed 2027 one (`GPS-HSF-620_Objectives_Targets_Programmes.xlsx`). The old generic objectives module and its weight-based league table were removed; the tables were empty and the migration refuses to run if they are not. The PI league is separate and unchanged.

## What GPS gets

- **Register page** (`/objectives?year=`): year switch, document control, approval or closure, weighted score by quarter, and four tabs:
  - **Register**: the 2027 columns in workbook order, Q1–Q4 coloured by score (hidden for 2026, which has none).
  - **Indicators**, **Programme**, **Year review**: the 2026 monitoring, implementation and management summary sheets.
- **Objective page**: indicators and recorded figures, programme steps ("Raise action" opens the action form with the step as title), quarterly scores, tracked actions, plan fields, history.
- **Overview**: approval awaited, quarter scores and figures due, steps overdue, year ready to close.

## Rules

- Numbers are permanent within a year (`OBJ-2027-09`), never reused.
- **Indicator assessment is calculated** by the workbook's formula, never stored: no target → not scored; no actual → insufficient evidence; otherwise achieved to date / not achieved. HSE can set it instead, with a reason.
- A missing figure is never 0. Each figure has a period, date, evidence and recorder; corrections stay in the history.
- **PI figure** (objective 9): accepted PIs ÷ target over the period's months, each member counted up to their own target. HSE confirms it; a different figure needs a note; the page says so if the tracker later changes. No PI targets means no figure.
- **Quarter score** 0–3 (the workbook's Score Table) needs evidence and a started quarter.
- **Weighted score** = Σ(weight × score ÷ 3) ÷ Σ(weight scored), in percent. An app calculation, not in the workbook.
- **Approval** records top management's decision for the whole year (weights must total 100%). Plan changes then need a reason; progress, figures, scores and the year review do not.
- **Closing** (from December) needs a final assessment for each objective, and what happens next for any not achieved. A closed year is read-only.
- Training (objective 11) is entered by hand for now; it can be connected to the training matrix later (`Indicator.source`).

## Excel

Same Import / export page. Both layouts are recognised by their headings. Rows match on year and number; nothing is deleted. 2027's numbered actions become steps, and targets come from "Overall Target"; the preview lists these to check. A second measure named in the criteria becomes an indicator without a target. Import never approves a 2027-style register; 2026's approval is taken from its cover. Export writes each year in its own layout.

## Real GPS data (dev database)

2026: 7 objectives, 23 indicators, 18 activities. 2027: 12 objectives. Weights total 100% in both. All 23 calculated 2026 assessments equal the workbook's. Re-importing the originals and importing the app's own exports: no changes. 2026 is open for the final December results; 2027 is Proposed.

To confirm in the workbooks (imported as written):

1. Document number: GPS-OHS-620-001 (2027 cover), GPS-HSF-620 (its file name), GPS-HSF-620-001 (2026).
2. 2026 waste reduction: 50% actual, but the notes say no quantities were measured.
3. 2026 other-activity attendance: 95%, but the summary says not quantified.
4. 2026 approval: 1 Jan 2026 on the cover, "not supplied" on the close-out sheet.
5. Agyapong or Agyepong.
6. No 2027 objective for ISO 45001 certification (Stage 2 proposed 14 Jan 2027), wellness, waste/carbon, or the outstanding DFI and fire certificates.
7. 2027 objectives 8, 9 and 12 name a second measure without a target.

## Permissions

Read: `registers.view`. Write, approve, close, import: `ohs.manage`. Staff and management observers have no access unless granted `registers.view`.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | 308 tests, OK (278 at M10) |
| `makemigrations --check`, typecheck, lint, build | Clean |
| Browser, real registers (desktop, phone) | Both years, every tab, objective page, overview, import page |
| Browser, throwaway organization (deleted afterwards) | Approval, locked change refused then saved with a reason, score, figure, PI figure confirmed, action raised from a step, closure, read-only after closing |
| Browser, access | `registers.view` member reads without write buttons; staff and observer refused |

## Database changes and rollback

`objectives.0004` rebuilds the tables; `context.0008` adds the register and history kinds. There is no automatic way back to the old objectives tables' contents (they were empty): restore the dump taken before migrating.

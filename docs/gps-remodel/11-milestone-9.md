# Milestone 9 — Hazard identification and risk assessment (GPS-HSP-612)

Branch `gps/m9-hira` (from `gps/m8-context`).

The GPS HIRA workbook (`GPS_HIRA_Operations_Rev02_Aligned_For_Validation_15Nov2026.xlsx`) lives in the app: shown as the workbook table with its colours, with the 5 × 5 risk matrix above it, editable in the app or imported and exported as the workbook. The old generic HIRA (`apps/risk_assessments`, `features/risk_assessments`) was rebuilt; its tables were empty and the migration refuses to run if they are not.

## What GPS gets

- **HIRA page** (`/hira`, sidebar "HIRA" under Plan):
  - **Risk matrix** laid out like the workbook's "GPS OH&S 5x5 Matrix" sheet, in its colours (1–5 Acceptable green `#00B050`, 6–15 Medium yellow `#FFFF00`, 16–25 High red `#FF0000`), with the legend and action guidance. Each cell shows how many hazards sit there, by **initial or residual** rating; clicking a cell filters the table to it.
  - **Attention:** High residual risks (no uncontrolled work), entries not scored, entries without an acceptance decision, six-monthly review due.
  - **Area tabs** (Head Office, Pre-work, Field Work) and filters: search, band, not scored, no acceptance decision, controls not verified, missing details, review due.
  - **The workbook as a table**, columns in workbook order: Ref (source), Location / Activity, Hazard, Hazardous Event, Causes, Consequences, Initial P / E / **Rating**, Preventive and Protective Controls, Residual P / E / **Rating**, **Risk Band**, Further Controls, Responsible Function, Review Status. Then app columns: Persons exposed, Controls verified, Acceptance, Owner, Next review, To complete. **Rating cells use the workbook's solid fills; the Risk Band column its lighter tints** (`#D9EAD3`, `#FFF2CC`, `#F4CCCC`). Scrolls sideways with the entry ID and header frozen; every column sorts; rows sit under their area, in workbook order, when unsorted.
  - **Six-monthly reviews** tab (HSP-612 §10): reviewers, worker input, outcome, next due (default six months).
- **Hazard page:** all columns grouped as in the workbook, coloured rating boxes, acceptance decision (who and when), **control verification** with evidence, "Raise an action" (tracked action linked to the hazard), and history.

## Rules (from HSP-612 and the workbook's Assessment Basis)

- **Entry IDs** (HO-001, PW-001, FW-001) are permanent and never reused. The workbook's "Ref (source)" repeats (every Main Building row is H0-01, some written with a zero, some with a letter O), so it is kept as its own column.
- Scores 1–5, probability and effect together; **missing means "Not scored", never 0** (the 10 Pre-work "Reassess" rows stay unscored).
- **The residual effect is not lowered without a stated basis** — controls usually reduce likelihood, not the credible harm (§6).
- **Residual ratings are indicative until the controls are verified** (evidence, date, who). Changing the residual scores clears the verification.
- **Acceptance (§7):** a High residual risk can only be "not accepted — work must not proceed"; "accepted with interim controls" needs the controls stated; acceptance needs a residual rating and records who decided and when.
- Ratings and bands come from the **same matrix as the risk & opportunity register** (one GPS matrix, re-bandable by HSE), never stored.

## Excel import and export

- The HIRA workbook imports on the same **Import / export** page as the context registers (also linked from the HIRA page); it is recognised by its sheets. Each sheet with a Hazard / Initial Probability header row becomes an assessment area; START HERE, the matrix and the three validation sheets are skipped.
- Same preview (rolled-back dry run) and rules: rows match on **ENTRY ID**, or — for the original workbook, which has none — on area + activity + hazard + hazardous event. Only columns present change; rows missing from the file are listed, never deleted.
- **Export** writes the workbook layout: START HERE, the matrix sheet, one sheet per area with the same 18 columns, the rating formulas, the same conditional formatting (and fixed fills from the app's matrix), score drop-downs, then the app columns (ENTRY ID, persons exposed, severity basis, acceptance, owner, next review). The matrix legend is coloured like its cells.

## Real GPS data (dev database)

Imported the user's Rev02 workbook: **73 hazards** — Head Office 21, Pre-work 17, Field Work 35. Export → import and re-importing the original both show 73 unchanged.

- **2 High residual risks**: Tank Top work / confined space (FW-005) and Confined Space Work (FW-010), both 4 × 5 = 20, matching the workbook's "HOLD / do not enter".
- **10 unscored** Pre-work steps (totalizer readings, flow rates, isolate power … nozzle inspection), marked "Reassess" in the workbook.
- **63 without an acceptance decision** (one was decided during the browser check: HO-002, accepted with interim controls, controls verified).
- **The workbook's matrix legend has its colours swapped** (Acceptable red, High green); the app and its export use the cell colours.
- **HSP-612 §7 again differs from the workbook**: it describes Low / Moderate / High by matrix cell with new severity wording (Minor … Disastrous), and requires existing scores to be reassessed before effective issue. The app follows the workbook and the registers (Acceptable / Medium / High); the matrix can be re-banded and the effect labels revised once the procedure is settled.
- Validation sheets (Assessment Basis & Gaps, OPS Process Coverage, Operations Rev02 Alignment V01–V12) are not imported; they read as findings and actions and could be raised as tracked actions.

## Permissions

Read: `registers.view`. Write, verify, accept, review, import: `ohs.manage` (API and services). Management observers and staff: no access.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **259 tests, OK** (242 at M8): 17 new in `apps/risk_assessments/tests/test_hira.py`; tenant-isolation, permission-matrix and related-field tests moved to the new endpoints |
| Mutation check (9) | 8 caught: High accepted, effect lowered without basis, verification kept after a rating change, conditional without controls, original re-import duplicating, IDs reused, unscored stored as 0, export colours swapped. Readers writing at the view layer is still refused by the service |
| Real workbook | 73 rows, no errors; round trip and original re-import unchanged; export's conditional formats identical to the source |
| typecheck, lint, build, `makemigrations --check` | Clean; main bundle 477 kB (150 kB gzip) |
| Browser, HSE desktop | Matrix with counts; residual 4×5 cell → FW-005, FW-010; rating colours in the table; FW-005 shows the High banner; HO-002 accepted with interim controls and controls verified; overview lists the HIRA items |
| Browser, phone | HIRA page, attention cards, matrix |
| Console | No errors, no failed API calls |

## Database changes and rollback

| Migration | Notes |
|---|---|
| `risk_assessments.0003_gps_hira` | Rebuilds assessment areas and hazards, adds six-monthly reviews. **Refuses to run if the old tables have rows.** |
| `corrective_actions.0006_source_hazard` | The HIRA action link now points at a hazard row (no actions were linked) |
| `context.0006_hira_register` | Adds "hira" to the shared import and history registers |

Applied to the local dev database only. Rollback: `migrate corrective_actions 0005`, `migrate context 0005`, `migrate risk_assessments 0002` — drops the HIRA; export it first.

## Known limitations

- No post-action expected rating column: further controls are followed through tracked actions and re-rating.
- No site-specific (per-job) assessment record yet (HSP-612 §9, Chief of Worksite check and toolbox talk).
- The phone view of the wide table scrolls sideways; the matrix and cards are the phone-friendly summary.

## Next milestone — proposal

Legal and other requirements per GPS-HSP-613 (with evaluation of compliance), or incidents and investigations per GPS-HSP-102. The HIRA validation findings (V01–V12) could be raised as tracked actions.

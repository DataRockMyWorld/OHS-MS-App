# Milestone 8 — Context, interested parties, risks and opportunities (GPS-HSP-400, GPS-HSP-610)

Branch `gps/m8-context` (from `gps/m7-overview`).

The three GPS registers live in the app, each one editable in the app **or** imported and exported as the GPS Excel workbook:

| Register | Workbook | Clause |
|---|---|---|
| Internal & external issues | GPS-OHS-410-001 | 4.1 |
| Needs & expectations of interested parties | GPS-OHS-420-001 | 4.2 |
| Risks & opportunities on issues and interested parties | GPS-OHS-610-001 | 6.1 |

The old `context` app (generic SWOT/PESTLE issues, parties, risks) was rebuilt to these layouts. Its tables were empty; the migration refuses to run if they are not.

## Decisions taken with the user

- **Party refs are IP-I-nn / IP-E-nn** (as in 610). Issues keep INT-/EXT-, so the two never collide. 420 rows (INT-/EXT-) map to parties by name, else by number.
- **Configurable matrix.** The band of each of the 25 cells is stored per organization and the HSE Manager can change it; ratings are looked up, never stored. Seeded from **GPS HIRA Operations Rev02** ("GPS OH&S 5x5 Matrix"), whose cells match the 610 workbook: 1–5 Acceptable, 6–15 Medium, 16–25 High.
- **All three registers in one milestone**, because 610 links to both.

## What GPS gets

- **Register pages** (`/context`, `/context/risks`): Issues (4.1), Interested parties (4.2), Risks & opportunities (6.1), Reviews & scope, Import / export. Filters (scope, SWOT, status, priority, rating band, source, missing details, review due, quarterly review due) live in the URL, so overview links land filtered.
- **Registers as tables, like the workbooks.** Issues, interested parties and risks & opportunities show the workbook columns in workbook order, then the app's columns (lighter heading, as on export). The table scrolls sideways with the Ref column and header frozen; every column with a value sorts on a click (again to reverse, a third time back to the workbook order with its section rows). Blanks sort last both ways; refs sort numerically. Sort, filters and "Show full text" are kept in the URL. The 610 table shows Q1–Q4 for a chosen year.
- **Each entry** shows the workbook columns plus the fields the procedures ask for, and its full history (who changed what, and from which import).
  - Issues (HSP-400 §5): source or evidence, affected process, owner, monitoring method, review date.
  - Parties (HSP-400 §7): source, applicability, disposition, owner, monitoring method, review date; legal requirements carry a "verified" flag.
  - Missing ones are listed as "still to complete", never blocking.
- **Responsibility** ("Operations (Lead); HSE") becomes a lead and supporting departments where they exist; other names (e.g. "All functions") stay as a note.
- **Risks & opportunities (HSP-610):**
  - current rating, **predicted** rating after actions (labelled a prediction, §7), and a **verified residual** rating that can only be recorded after a quarterly effectiveness review, with its evidence;
  - opportunity priority and pursue/defer/decline decision; deferring or declining needs a reason (§8);
  - **Q1–Q4 effectiveness reviews** per year (effective / partially / not effective, with findings);
  - an entry closes only when its latest quarterly review found the actions effective (§10);
  - **"Raise an action"** creates a tracked action whose source is the entry (new action source "Risk & opportunity register"). The workbook's numbered action text stays as planned actions until raised.
- **Reviews & scope:** annual context reviews (participants, worker input, outcomes, the **climate relevance decision** with reasons and evidence, next review due) and the OH&S scope with MD approval (date, approver, reference).
- **Overview** gains: annual context review due, entries without last quarter's effectiveness review, register entries due for review, entries missing required details.

## Excel import and export

- **Import** reads the GPS workbooks as they are: each data sheet's header row is found by column name, section rows (STRENGTHS, THREATS …) set the SWOT category, note rows are skipped, document number and revision come from the cover page.
- **Preview first.** The preview is a dry run (the import is applied in a transaction and rolled back), so it shows exactly what applying would do: new / changed (field by field) / unchanged / not imported (with the reason), parties or issues 610 will add, and register rows missing from the file (kept, never deleted).
- Rows match on ref; **only columns present in the file change** (an owner set in the app survives re-importing the original 410).
- Unmatched responsibility names are **not** turned into departments unless the box is ticked (a trial run showed names like "All functions" would otherwise become departments).
- **Recommended order: 410 → 610 → 420.** 610 is the only file with IP numbers, so it sets them; 420's INT-/EXT- rows then match by name. A 610 row whose party ref names a different party is refused rather than linked to the wrong party.
- **Export** writes the GPS layout back (cover page, same sheets and headings, section rows, drop-downs, rating formulas, cell colours from the matrix). The app's extra columns follow the GPS ones, so an exported file imports back unchanged. **Blank templates** are available.
- Uploaded files are kept with their SHA-256 as evidence; import is HSE Manager only.

## Permissions

| Action | Who |
|---|---|
| Read registers, export | `registers.view` (HSE; legacy supervisors and auditors) |
| Create, edit, delete, matrix, reviews, scope, import | `ohs.manage`, checked in the API and again in the services |

This closes the gap from the M1 assessment where any member could write these registers. Management observers and staff have no access (unchanged nav capability).

## Real GPS data (dev database)

Imported 410 → 610 → 420 from the user's files: **30 issues, 35 interested parties, 64 risk & opportunity entries.** Found on the way:

- 420 INT-04 "HSE function" is 610 **IP-I-05**; 610 IP-I-04 is "Process owners / department heads and supervisors", which 420 lacks.
- 420 also lacks IP-E-06 (other accredited calibration/inspection providers) and IP-E-15 (electricity distribution companies); 610 added them with name and needs only.
- **The HSP-610 draft §5 disagrees with the registers.** It describes a cell lookup with Low/Moderate/High bands (e.g. L1×S5 Moderate) and its own system likelihood/consequence definitions; the 610 workbook and the new HIRA Rev02 use score bands (Acceptable/Medium/High). The app follows the registers (seeded matrix); the matrix can be re-banded once the procedure is settled.
- **HIRA Rev02's matrix legend has its colours swapped**: Acceptable is filled red and High green, the reverse of the matrix cells.
- No departments exist in the dev organization, so all responsibilities are notes until departments are set up (Team).
- After import, 128 entries are missing HSP-400 details (owner, review date …); the overview shows this.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **242 tests, OK** (208 at M7): 34 new in `apps/context/tests/test_context.py`; tenant-isolation, permission-matrix and related-field tests updated for the new endpoints, plus the import batch as a tenant-owned resource |
| Mutation check (12 rule removals) | 11 caught by tests: closing without verified review, residual without review, preview applying for real, party name mismatch only warning, band by score thresholds, refs reused after delete, defer without reason, absent columns cleared, departments created by default, section rows ignored, hard delete. "Readers can write" at the view layer is still refused by the service (403), as designed |
| Round trip on real data | Export → import of all three registers: 30 / 35 / 64 unchanged |
| `makemigrations --check`, typecheck, lint, build | Clean; main bundle 477 kB (150 kB gzip); register pages load on demand |
| Browser, HSE desktop | Issues and parties lists; INT-04 edited (owner, review date, process) with history; INT-04 risk entry (current 12 Medium, predicted 6 Medium); Q4 2026 recorded partially effective; modified 410 previewed (1 changed: INT-04 status open → closed) and applied; overview shows the new items |
| Browser, phone | Risks list and an issue page |
| Browser, Management Observer | Access denied |
| Console | No errors, no failed API calls |

## Database changes, migration and rollback

| Migration | Kind | Notes |
|---|---|---|
| `context.0005_gps_registers` | Schema | Reshapes issues, parties and risks; adds quarterly reviews, matrix bands and cells, context reviews, import batches and history. **Refuses to run if the old context tables have rows.** |
| `corrective_actions.0005_source_context_risk` | Schema | New source type and link field |

New dependency: `openpyxl==3.1.5` (rebuild the backend and worker images). Applied to the local dev database only; back up first (`pg_dump -Fc`) for live use.

**Rollback:** `migrate corrective_actions 0004` then `migrate context 0004`. This drops the register data and history; export the registers to Excel first.

## Known limitations

- Overview links for "due for review" and "missing details" open the issues tab; parties and risks have the same filter chips on their tabs.
- Imported numbered action text is not split into tracked actions automatically; raise them from each entry.
- Q1–Q4 values in an imported 610 file are recorded for one year (the current year by default).
- No in-app approval of a register revision (Prepared / Checked / Approved on the cover page); revisions are recorded from imports only.
- The matrix band labels and guidance can't be renamed in the app yet (cells can be re-banded).

## Next milestone — proposal

HIRA per GPS-HSP-612 (reusing this matrix), legal and other requirements per HSP-613 (the 420 "legal requirements (to verify)" column would link to it), or incidents and investigations per HSP-102.

# Milestone 10 — Legal and other requirements (GPS-HSP-613)

Branch `gps/m10-legal` (from `gps/m9-hira`).

The GPS legal register workbook (`GPS_OHS_Legal_and_Other_Requirements_Register_Rebuilt_Rev00_For_Validation.xlsx`, proposed GPS-HSF-615-01) lives in the app as tables in the workbook's column order and colours, with obligation-level evaluation, renewals, applicability decisions, reviews, Excel import/export, keyword search and an optional AI assistant. The old generic legal register (`apps/legal`, `features/legal`) was rebuilt; its tables were empty and the migration refuses to run if they are not.

## What GPS gets

- **Legal register page** (`/legal`, sidebar under Plan):
  - **Search and ask**: one box. Typing filters the table at once (every word must appear somewhere in the entry or its instrument: “fire kumasi”). With the AI switched on, **Ask AI** answers a plain-language question from the register and cites the entries it used (links, and “show these in the table”).
  - **Where the register stands**: a compliance-status bar in the workbook's colours (every count labelled, click to filter) and figures: applicability to validate, not met, evaluations due, renewals expired or due, open legal actions, quarterly check.
  - **Tabs = workbook sheets**: Compliance register (03), Other requirements (05), Legal sources (04), Renewals & permits (06), Applicability decisions (08), Reviews, AI updates (HSE).
  - **Tables**: columns in workbook order, sticky ID and header, sideways scroll, every column sorts, filters in the URL (applicability, status, priority, instrument, function, not met, evaluation due, missing details). Unsorted, obligations sit under their instrument (other requirements under their party). **Compliance status cells use the workbook's fills** (Compliant `#DDF1E3`, Partially/Noncompliant `#F6D7D7`, Not assessed `#FFF2CC`); renewal alerts as on sheet 06 (expired / ≤30 days red, ≤60 amber, current green); unverified clauses in amber italics; superseded sources struck through.
- **Obligation page**: the row grouped as in the workbook, “still to complete”, compliance evaluations (record + history), tracked actions (“Raise an action”), linked renewals and decisions, legal source, history.
- **Source, renewal and decision pages**: read and edit.
- **Overview**: expired licences, renewals due ≤60 days, requirements not met, evaluations due, not yet evaluated, quarterly check due.

## Rules (HSP-613 and the workbook)

- Permanent IDs, never reused: GPS-LR-001 (legal), OR-001 (other), LAW01, REN-001, APR-001.
- A legal obligation names its instrument; an other requirement its party. Conditional and not-applicable decisions need the reason. The initial proposal and the validated decision are kept separately.
- **Compliance only by evaluation** (dated, by a named person, evidence, coverage, finding, next review — six months by default). Compliant needs the evidence examined and a validated applicable obligation; partially/non-compliant need the finding; not applicable needs the not-applicable decision first. Evaluations are never edited; an older-dated one does not replace the latest. A blank or unverified field is never compliant.
- Renewal status follows the 06 sheet's formula exactly; never stored.
- Reviews: quarterly change/action check and six-monthly evaluation round (“none found” is recorded too).
- Every change writes a `ContextEvent` (register `legal`).

## Excel import and export

- Same Import / export page; the workbook is recognised by its sheets. Rows match on their IDs; only columns present change; nothing is deleted.
- **A compliance status in the file becomes an evaluation only with its Last assessed date and evidence**; a label alone is not carried forward (HSP-613 “initial implementation”). A file saying Not assessed never undoes an evaluation.
- **07 Actions & Gaps become tracked actions once** (`CorrectiveAction.source_reference` = ACT-LEG-…, linked to the first obligation named); re-imports leave them to the action tracker. Export writes sheet 07 from the tracker.
- Export: 01 Dashboard (the workbook's formulas), 02 How to use, 03, 04, 05, 06 (days-to-expiry and alert formulas), 07, 08, plus 09 Evaluation history (not read on import); conditional formats and drop-downs as in the source; app columns (owner, last checked, superseded by …) after the workbook's.

## AI assistant

- `apps/legal/ai.py`, Anthropic Python SDK `anthropic==2.9.0`, model `claude-opus-5-5` (`LEGAL_AI_MODEL`), structured JSON output, the register sent as a cached system block (no personal names), server-side refusal fallback (`fallbacks: "default"`). Runs in Celery; the page polls.
- **Off until `ANTHROPIC_API_KEY` is set** in `backend/.env` (then restart backend and celery). Keyword search works without it.
- **Ask** (readers): answers only from the register, cites IDs (unknown IDs dropped), states caveats. Questions are private to who asked.
- **AI updates** (HSE): paste a law, notice or client requirement with its source; the AI proposes updates / new requirements / new sources, each with the quote it rests on. HSE accepts items one by one; accepted items go through the normal services and rules, history kind “AI suggestion accepted” with the source and quote. **The AI cannot set compliance status or validated applicability**: new entries start “to validate” and “not assessed”.

## Real GPS data (dev database)

Imported the Rev00 workbook: **94 rows, no errors** — 21 sources, 36 obligations, 12 other requirements, 8 renewals, 8 decisions, 9 workbook actions → tracked actions CA-2026-0005…0013. Export → import and re-importing the original: 94 unchanged.

- All 48 requirements **not assessed**; 41 applicability **to validate** (the 7 company/ISO other requirements are Direct); all 8 renewals **DATE MISSING** (no certificates entered yet).
- **Workbook actions ACT-LEG-005, -006, -007 appear linked one row off**: 005 (wiring certification) names LAW16 / GPS-LR-028 (metrology), 006 (legal metrology) names LAW17 / GPS-LR-030 (waste), 007 (contaminated waste) names LAW04–05 / GPS-LR-010:011 (first aid). Imported as written; the tracked actions should be relinked to GPS-LR-023, GPS-LR-028 and GPS-LR-030.
- **HSP-613's results have no “Partially compliant”**; the workbook has it. The app keeps it and counts it as a gap (never as met).
- LAW20 and LAW21 are noted as superseded by Act 1124 (LAW17) but the workbook has no “superseded by” column; set it in the app (sources show them struck through from their verification text meanwhile).
- Not imported: 09 Legacy traceability and 10 HSE App Fields (reference sheets). The dashboard's “Legacy sources = 21” is a typed number.

## Permissions

Read and ask: `registers.view`. Write, evaluate, review, import, propose and accept AI updates: `ohs.manage` (API and services). Management observers and staff: no access.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **278 tests, OK** (259 at M9): 19 new in `apps/legal/tests/test_legal.py`; tenant-isolation, permission-matrix and related-field tests moved to the new endpoints |
| Mutation check (14) | 11 caught; 3 refused at a second layer (label without date and file “Not assessed” are rejected by the evaluation service; readers writing by the service's manager check) |
| Real workbook | 94 rows, no errors; both round trips unchanged |
| typecheck, lint, build, `makemigrations --check` | Clean; main bundle 478 kB (151 kB gzip) |
| Browser, HSE desktop | Register, search “fire kumasi” → 1, status colours, sort, every tab, obligation page, evaluation rule message, source page, filters, overview |
| Browser, AI screens (responses simulated) | Ask with cited entries and “show in table”; AI updates with before/after and quotes |
| Browser, phone | Register page |
| Console | No errors apart from the deliberate rule check (400) |

Also fixed: cards on the context, HIRA and legal pages had no inner padding (`.card` has none); they now use `p-4 sm:p-5` like the other pages.

## Database changes and rollback

| Migration | Notes |
|---|---|
| `legal.0002_gps_legal_register` | New tables. **Refuses to run if the old tables have rows.** |
| `corrective_actions.0007_source_reference`, `0008_source_legal_requirement` | Action source reference; the legal link points at a requirement (no actions were linked) |
| `legal.0003_remove_old_register` | Drops the old tables |
| `context.0007_legal_register` | “legal” register and the evaluated / AI event kinds |

Applied to the local dev database only. Rollback: export first, then `migrate legal 0001`, `migrate corrective_actions 0006`, `migrate context 0006`.

## Next milestone — proposal

Incidents and investigations per GPS-HSP-102, or objectives (HSP-620). The HIRA validation findings (V01–V12) and the relinking of ACT-LEG-005…007 are small follow-ups.

# Milestone 12 — Approved issues register (GPS-HSF-410-001 Rev 03) and a simpler context page

Branch `gps/m12-context-issues` (from `gps/m11-objectives`).

## Approved issues register

`GPS-HSF-410-001_Issues_Rev03_Controlled.xlsx` was imported into the dev database. Its 30 issues (18 internal, 12
external) were already in the app word for word, so no issue changed. What is new is the register's **document control**,
which the app now keeps for the issues, interested parties and risks registers (`RegisterControl`, `apps/context/control.py`):

- Read from the workbook cover on import: document number, revision, revision date and reason, prepared / checked /
  approved by with their functions, approval date, and the cover's revision table.
- Rev 03: approved by Aaron Luri (MD), prepared by Jewel Bansah (HSE Manager), checked by William Agyepong (Operations
  Manager), revision date 6 Nov 2026, reason "Assigned lead and supporting departments to all OH&S issues".
  **The cover says the approval date was not recorded**: the app shows "approval date not recorded" and does not invent one.
  HSE can enter it (Edit, beside the approval line).
- Rules: an older revision never replaces a newer one; a new revision starts as Draft until its cover says approved; an
  approval date needs the Approved status, a named approver, and cannot be in the future. Every change is in the history.
- Export writes the cover in the GPS layout, so an exported file imports back unchanged (checked with the real data).
- Default document numbers are now GPS-HSF-410-001, -420-001, -610-001 (the controlled files' numbers).
- API: `GET/PATCH /api/v1/context/control/<issues|parties|risks>/`; the summary carries `controls`. Read
  `registers.view`, write `ohs.manage`.

## Context page

Kept only what is used day to day:

- One header: title, **Import / export** and **Add …** (HSE), tabs with counts (Issues, Interested parties, Risks &
  opportunities, Reviews & scope; a dot when the annual review is due), and one line of document control
  (number · revision · approval) with Details and Edit.
- Toolbar: search, All / Internal / External (risks: All / Internal / External / Interested parties / Other, plus the
  Q1–Q4 year), and Full text.
- Tables show **the workbook's columns only** (issues: 8). Internal/external and SWOT columns were dropped (the section
  rows show them), and so were the app's owner / review / to-complete columns (on the entry page).
- Removed from the page: the attention cards (the Overview has them), the SWOT, status and priority drop-downs, the
  "missing details" / "review due" toggles and the scroll hint. Overview links still filter the page (`?due=1`,
  `?incomplete=1`, `?quarter_due=1` …), shown as a removable chip.
- Phones: cards (ref, status, issue) in the same sections, instead of a sideways table.
- Entry pages: no tab row; a back link and a one-line "still to complete".

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | 313 tests, OK (308 at M11); 5 new document-control tests |
| `makemigrations --check`, typecheck, lint, build | Clean |
| Real file | Preview: 30 unchanged, document control new; applied; export → import unchanged |
| Browser (desktop 1440, phone 390) | All tabs, Details, Internal/External switch, overview filter chip, entry page, phone cards with no sideways scroll; no console errors; observer still refused |

## Database

`context.0009_register_control`. Dev DB dump before migrating: `~/Documents/Projects/OHS-MS-backups/ohsms-dev-before-m12.dump`.

## Still to do

- Import the approved 420 (Rev 01) and 610 (Rev 00) workbooks the same way; their covers are in the same layout. The 610
  cover records an approval on 22 Oct 2026 for an earlier issue only, and its revision table lists rev 1 as a historical
  draft while the cover says revision 00.
- The Rev 03 cover's revision-table row has "Review date unrecorded" in the **Checked** column, so the app shows it as
  written.
- INT-18 is not in Rev 03 (INT-17 is followed by INT-19); it was never in the app either. Refs are not reused.

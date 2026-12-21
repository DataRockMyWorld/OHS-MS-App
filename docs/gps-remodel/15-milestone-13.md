# Milestone 13 — Approved HIRA register (GPS-HSF-612-001 Rev 00)

Branch `gps/m13-hira-approved` (from `gps/m12-context-issues`).

## The approved register

`GPS-HSF-612-001_HIRA_Rev00_Controlled.xlsx` consolidates the earlier Operations Rev02 workbook (HO/PW/FW sheets) into
one register: 70 assessments under **master IDs GPS-HIRA-001 … 070**, in seven activity tabs (A Field & Station 7,
B Technical Works 17, C Driving & Fleet 8, D Stores & Loading 13, E Office & Welfare 8, F HSE & Assurance 15,
G Contractors 2). Its bands agree with the app matrix (Acceptable 1–5, Medium 6–15, High 16–25).

Approved by Aaron Luri (MD), recorded approval 25 Oct 2026. The revision date is not recorded on the cover, so the app
does not invent one. The close-out sheet says the actual approval date was not supplied; the cover's date is used.

## What changed in the app

- **Master IDs.** The importer matches on Master ID. If a master ID is new to the app, it finds the Rev02 entry it came
  from by (source reference, activity, hazard, event), or by the only entry with the same source reference and activity,
  and carries it over: the entry takes the master ID, its old ID is kept as **Previous ID** (`previous_ref`), and its
  history, control verification, acceptance and tracked actions stay with it. New IDs continue as GPS-HIRA-NNN once
  any master ID exists.
- **New columns:** Category, Source area, Original source, Previous ID. Workbook header names are matched by name:
  Initial P/E, Current or forecast residual P, Residual E, Additional controls / actions, Action owner,
  Status / verification.
- **Activity tabs** (`HazardAssessment.code` A–G) come from the "A - Field & Station" tab names. An area that still has
  live entries cannot be retired.
- **Document control** for the HIRA, read from its cover like the context registers (`RegisterControl`,
  `register='hira'`). API: `GET/PATCH /api/v1/context/control/hira/`; the HIRA summary carries `control`.
- **Validation actions** (the workbook's VALIDATION ACTIONS sheet): `ValidationAction` (number, area, action, owner,
  status pending / in progress / deferred / done, note). HSE updates them on the HIRA page; marking one done needs the
  evidence written with it (the workbook's own note is not evidence). Any open one can be raised as a tracked action.
  Every change writes a `ContextEvent` (ref "Validation NN"). Open ones count in the HIRA attention
  (`validation_open`). API: `/api/v1/hira/validation/` (read `registers.view`, write `ohs.manage`).
- **Export** writes the approved layout: Cover, START HERE, GPS 5x5 RISK MATRIX, one sheet per tab ("A - Field &
  Station" …, header row 4) in the 23 GPS columns then the app's columns (Previous ID, severity basis, acceptance,
  owner, next review), PROCESS & SOURCE MAP, VALIDATION ACTIONS. Ratings are formulas with the GPS fills. An exported
  file imports back unchanged (checked with the real data).

## Pages

- **HIRA page:** the context page pattern. One header (Import / export, Add assessment), tabs Register · Validation
  actions (open count) · Six-monthly reviews (dot when due), and the document-control line. The matrix folds away
  (it opens when a cell filter is set). Toolbar: search, activity tab, risk band, Full text; Overview and matrix links
  show as removable chips. The table shows the workbook's columns in order, sectioned by tab; phones get cards.
- **Assessment page:** the context entry layout: a header card (master ID, previous ID, tab, initial and residual
  ratings, verification and acceptance), the assessment in the main column; control verification, source,
  responsibility and tracked actions beside it; history last. Sticky save bar while editing.

## Applied to the dev database

Backed up to `ohsms-dev-before-hira-612.dump`. The import gave 20 new and 50 changed entries (50 carried over from
Rev02), 7 tabs, 10 validation actions and the approved control. The 23 Rev02 entries not in the approved register
(PW-008…017, FW-008…020) were deleted (kept in history; IDs never reused) and the empty HO, PW and FW areas retired.
The 50 carried over are HO-001…021 (→ 001–021), PW-001…007 (→ 022–028) and FW-001…007, FW-021…035 (→ 029–050);
051–070 are new HSE & Assurance and other rows.
HO-002's control verification and conditional acceptance moved to GPS-HIRA-002.

## Points in the workbook to confirm

1. The approval date: the cover records 25.10.2026, the close-out sheet says the actual date was not supplied.
2. The close-out sheet spells the checker "William Agyapong"; the correct name is **William Agyepong** (confirmed by
   the user). The app stores Agyepong; fix the close-out sheet in the next revision.

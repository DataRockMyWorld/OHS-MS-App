# Milestone 17: Competence and training from GPS-HRF-720-004, task authorization, invitations

Branch `gps/m17-training`, from `gps/m16-sops`.

HSP-720 Rev 01 (approved 07-12-2026) makes the workbook **GPS-HRF-720-004 Competence & Training Management (Multi-Year)** the competence matrix of record. Task authorization is kept on **GPS-HRF-720-009**: tasks T01–T15, assessed on 720-007 against the criteria in 720-008. The M6 module was built for Rev 0 and held only sample data. This milestone:

- brings the workbook's people, competencies, role matrix, live assessment, plan and 2026 delivery into the app;
- adds the 720-009 authorization register;
- makes app access invitation-only.

## What GPS gets

| Need | In the app |
|---|---|
| The matrix of record | **Training & competence** is a register in five tabs, following the M12/M14 pattern. <ul><li>**Matrix:** the Live Assessment. Employees run down the side, competencies across in category groups. Each cell shows the workbook code as a symbol and a word (✓ Closed, ✕ Gap, — N/A, ○ not assessed, ? assign or N/A), with the role level (M/C/A). A dot marks "evidence date needed".</li><li>**Employees:** the employee register.</li><li>**Competencies:** the catalogue and role matrix.</li><li>**Plan:** the programme by year; past years show the delivery record.</li><li>**Authorizations:** the 720-009 register.</li></ul> One status line (closed, gaps with critical counted, not assessed, to assign or N/A, evidence dates needed); each figure filters the matrix. |
| Rev 01 codes | <ul><li>**Closed** is verified competence.</li><li>**Gap** is unmet. Development under supervision stays a Gap.</li><li>**N/A** needs a reason.</li><li>**Blank** is not assessed.</li><li>**Conditional (C)** applies only once the employee is assigned the activity; until then the cell reads "assign or N/A".</li></ul> Attendance never closes a gap: a completed session records training only. |
| Individual profile | Each employee's page lists their competencies by status, then their task authorizations and restrictions. Clicking a competency opens the record panel: <ul><li>training or evidence;</li><li>competence assessment (verified needs assessor, method and date; no self-assessment);</li><li>assign or mark N/A, with a reason.</li></ul> **My training** shows the signed-in member their own profile. |
| Task authorization (720-009) | One row per employee × task scope, with the 720-007 assessment, HSE verification and Operations decision. **Current status** is computed with the register's formula, never stored: Authorized, Supervised only, Restricted, Hold / verify, Review overdue, Pending, Superseded. <ul><li>**Authorized** needs a rating of 2 or 3, critical criteria passed, HSE verification passed with reviewer and date, the approver, decision date and reference, both review dates and evidence.</li><li>A decided row is never edited. **Record a new decision** carries the assessment forward and supersedes the old row, which is kept.</li></ul> The task catalogue with technical and critical criteria sits under the register. |
| Invitation-only access | The HSE Manager opens an employee and sends an **invitation** to their email. <ul><li>The login is created with Staff access and the employee's job role, and linked to the employee.</li><li>The email holds a one-time **set your password** link, valid 3 days.</li><li>The employee sets a password and signs in with that email.</li><li>The inviter also sees the link to share if the email doesn't arrive, and can send it again.</li></ul> **Forgot password?** on the sign-in page sends the same kind of link; its answer never reveals whether an email has an account. Team page invitations use the same flow, so temporary passwords on screen are gone. |
| Workbook in and out | **Import / export** (HSE Manager) previews a 720-004 or 720-009 file as a rolled-back dry run, then applies it. <ul><li>Rows match on permanent IDs (E-, TR-, T-numbers).</li><li>Only sheets present change, blank cells never erase anything, and nothing is deleted.</li><li>Anything to check in the workbook is listed.</li></ul> Export writes both workbooks in their GPS layout and re-imports with no changes. The cover's document control is a `RegisterControl` (`register='training'`), shown under the tabs. |

## Technical notes

- **Models:**
  - **New `Employee`:** a permanent `employee_id`, job role, previous role, roster status, duties/location, and an optional `user` (OneToOne).
  - `CompetenceRecord`, `WorkerApplicability` and `SessionAttendee` point to `Employee` instead of `User`.
  - `CompetenceRequirement` gains `code`, `category`, `basis` and `in_programme`. `RoleRequirement` gains `level` (M/C/A; N/A is no row).
  - `TrainingSession` gains `programme_year`, `plan_ref`, `target_group`, `baseline_gaps`, `budget`, `expected_attendance`, `actual_attendance`, `evidence` and `date_is_month`. `planned_date` is nullable, for Not scheduled.
  - **New `AuthorizationTask`, `TaskAuthorization` and `AuthorizationEvent`.** The M6 per-requirement authorization fields are removed.
- **Migrations:**
  - `training.0003` creates an employee (U001…) for every user with training rows and links it to the login. Any M6 authorization becomes a `TaskAuthorization`, so no row is lost.
  - `training.0004` then removes the user fields.
  - `context.0010` adds the training register.
- **Services:**
  - `services.evaluate()`, `matrix()`, `gaps()`, `summary()` and `attention()` work per employee. The monthly report and the Overview still read them. Held sessions with head counts only add to attendance.
  - `EmployeeService` (save, invite, resend), `AuthorizationService` (record with supersede, update while Pending) and `authorization_status()` / `authorization_missing()`.
- **`apps/training/workbook.py`:** import and export of 720-004 and 720-009.
  - Live Assessment columns are matched by competency name.
  - Its source is the Assessment Archive's latest snapshot date.
  - An app-side catalogue rename is kept when the file's own assessment and plan use the app's name.
- **`apps/accounts/invites.py`:** set-password links use Django's reset tokens (`PASSWORD_RESET_TIMEOUT` is 3 days), and passwords pass Django's validators. The API:
  - `GET/POST auth/set-password/<uid>/<token>/` is public. POST is throttled (`password_link`, 10/hour); the link check is not.
  - `POST auth/forgot-password/` always returns 200.
- **Email settings:** `EMAIL_*`, `DEFAULT_FROM_EMAIL` and `FRONTEND_URL` come from `.env`. Dev uses the console backend, so links appear in the backend log.
- **API:**
  - Endpoints: `/training/overview/`, `matrix/`, `requirements/`, `employees/` (+ `invite/`, `resend/`, `profile/`), `me/`, the record steps, `authorizations/`, `sessions/?year=`, `workbook/import/` and `workbook/export/?file=720-004|720-009`.
  - Permissions: the catalogue, role matrix, import and invitations need `ohs.manage`; records, employees, sessions and authorizations need `training.maintain`. No new capability.
- **Frontend:**
  - `features/training` was rewritten: `TrainingPage` (tabs), `EmployeePage` (also My training), `CompetencyPage`, `AuthorizationPage`, `SessionPage` / `NewSessionPage`, `ImportPage`, `MatrixGrid`, `RecordPanel`, `SessionForm`.
  - Public pages `/set-password/:uid/:token` and `/forgot-password` share `AuthShell` with the login page.
  - The Overview links go to the matrix filtered by `?status=`, the plan tab and the authorizations tab.

## Checks run

| Check | Result |
|---|---|
| Backend tests, run in two parallel halves | **361 tests, OK** (343 before). New tests: <ul><li>Rev 01 matrix rules: C needs assignment, supervised stays a Gap, evidence date needed;</li><li>the authorization decision rule and supersede history;</li><li>sessions by year and head counts;</li><li>workbook preview with nothing saved, the code mapping, blank cells not erasing, re-import with no changes, export round trip;</li><li>invite, email, set password, link used once, sign-in, My training; expired and tampered links; forgot-password reveals nothing;</li><li>permission matrix and tenant isolation for the new endpoints and models.</li></ul> |
| `makemigrations --check`, typecheck, lint, build | Clean |
| Migration on a copy of dev | All 4 M6 records, 3 attendees and 5 events kept; employees U001–U003 linked to their logins |
| Real workbooks | <ul><li>**720-004:** 22 employees, 37 competencies, 9 new job roles, role matrix, 1 training record, 456 assessment cells (311 Closed, 132 Gap), 32 plan rows, 12 delivery rows, cover.</li><li>**720-009:** 15 tasks; the register itself is empty.</li><li>Export, then re-import: no changes.</li></ul> |
| Headless browser | <ul><li>**HSE, read only:** tab counts; status line; matrix 22 × 37; gap, role and category filters; cell panel; employee page with invite box; competencies with role columns; plan 2026 (12) and 2027 (31); session page; authorization tab with 15 tasks; import preview; export download.</li><li>**Phone:** employee cards, no sideways scroll on any tab.</li><li>**Staff without an employee record:** sent to My training with an explanation.</li><li>**Writes, removed afterwards:** invite E022 → set-password page → weak password refused → set → sign in → My training shows E022 → the link works once. Authorization refused at rating 1, Authorized at rating 2, a new decision keeps the assessment and supersedes the old row.</li></ul> No console errors. |

## Dev database

- Backed up first:
  - `~/Documents/Projects/OHS-MS-backups/ohsms-dev-before-m17-training.dump`
  - `~/Documents/Projects/OHS-MS-backups/ohsms-dev-before-m17-import.dump` (just before the import)
- **Removed:** the M6 sample training data: 12 starter requirements, TRN-2026-0001, 4 records and their events, employees U001–U003.
- **Job roles:**
  - The 10 GPS roles are in place: 9 new from the workbook, plus Technician, kept with its PI target.
  - **Administration** and **Management** are retired: inactive, with their assignments and sample PI targets ended on 22-12-2026. The sample logins still work.
- **Imported:** 720-004 and 720-009 as above.
  - TR-22 is renamed from "Pump Mechanics Training" to **Weights and Measurements**, keeping its levels. Its assessment cells and the 2027 plan row link to it.
  - E003 and the cover's checker and approver are corrected to **William Agyepong**.
- **Standing after import:**
  - 309 closed and 123 gaps (107 critical);
  - 12 not assessed and 18 to assign or N/A;
  - 32 N/A with "reason to be recorded";
  - 308 closed cells with "evidence date needed".

## Policies (loaded 24-12-2026)

Three signed policies were registered from the PDFs carrying their new GPS IDs, after backup `ohsms-dev-before-policies.dump`. Each signed PDF is both the controlled copy and the approval evidence; the text was not retyped. All are approved by Aaron Luri (Managing Director), owned by the HSE Manager, and visible to all staff.

| ID | Formerly | Title | Rev | Approved and effective | Review due |
|---|---|---|---|---|---|
| GPS-POL-01 | HSSEF01 | HSSE Policy | 1 | 20-06-2025 | 20-06-2027 (24 months) |
| GPS-HSE-POL01 | HSSEF04 | Personal Protective Equipment (PPE) Policy | 0 | 14-04-2024 | **14-04-2025, overdue** (annual, as the policy states) |
| GPS-HSE-POL02 | HSSEF02 | HSSE Awards Policy | 0 | 14-04-2024 (signature date; the PDF prints 01-02-2024) | **14-04-2026, overdue** (24 months) |

- The HSSE Policy's Rev 0 and the reason for Rev 1 are not held; its revision history says so.
- No code change was needed (a one-off load script, like the importers): the register's existing Policy type (MD approval) and `legacy_id` were used.

## Points for GPS

- **11 cells are assessed where the role matrix says N/A:**
  - E004 TR-11 Closed, E004 TR-16 Gap;
  - E005 TR-14 Gap, E005 TR-22 Gap;
  - E007 TR-13 Gap, E007 TR-17 Closed;
  - E009, E017, E018 and E020 TR-29 Gap;
  - E012 TR-16 Gap.

  They are kept but not counted, which is why the app shows 123 gaps against the workbook's 132. Either the role matrix or an assignment on the employee should say they apply.
- **TR-25 Power Changeover** has no Live Assessment column, so its required cells show as not assessed.
- **TR-38 Vibration Awareness** (2028 plan) isn't in the catalogue. It is planned without a competency link.
- **2026 First Aid** is marked Completed with 0 attended.
- **The cover gives no approval date.** Record it in the document control line when known.
- **The workbook still spells "Agyapong"** on the Employees sheet and the cover. Importing it again would undo the correction, so fix the spelling in the workbook too.
- **308 closed cells need their evidence date.** They have no expiry until it is entered.
- **32 N/A entries need their reason recorded.**

## Rollback

Restore the code to `gps/m16-sops` and the database from `ohsms-dev-before-m17-training.dump`. `training.0004` removes the user columns, so the migrations are not meant to be reversed on live data.

# Milestone 18: Training and competence, run in the app

Branch `gps/m18-training-review` (from `gps/m17-training`). A review of the M17 module. Everything that was loaded from
the GPS-HRF-720-004 workbook can now be done in the app, and the parts that added little were taken out.

## Decisions (24-12-2026)

| Question | Decision |
|---|---|
| Task authorization | Keep, lean, on the employee's profile. HSP-720 §8 requires Operations to authorize independent specialist work and supervisors to see it before dispatch. The 21-column 720-009 register tab goes. |
| Training numbers (TR-01…) | Hidden from pages, tables and matrix headers; still stored for the workbook export and ordering. Employee IDs show only on the employee page. Plan IDs hidden too. |
| Excel | Export only. The import page and import code go; "Export workbook" produces GPS-HRF-720-004 from the records. |
| Delete | Deleted if nothing was ever recorded against it; otherwise retired (competency inactive, employee off the roster), records and evidence kept. A completed session is a training record and is never deleted. |

## What the HSE Manager / record keeper can do in the app

- **Onboard**: Add employee (next E-number), set the job role (which sets the required competencies), then invite them
  by email or link a member who already has a login ("Link their login").
- **Assign training**: on the profile, Assign training lists competencies the role does not already require; pick one,
  give the reason, then record the training with evidence (reference and file) and, separately, the competence
  assessment. Conditional (C) competencies are assigned the same way.
- **Competencies**: add, edit (name, category, critical, refresher, criteria, role levels), delete or retire, restore.
- **Plan**: plan, edit, mark completed, evaluate, cancel, and delete a session that has not been held.
- **Authorize work**: competency, scope, decision (Authorized / Supervised only / Restricted), approver, date, review
  due, restrictions, evidence file. Authorized is refused until the competence is verified and in date. A new decision for
  the same competency and scope supersedes the last; earlier decisions stay under "Earlier decisions".

## Removed

- `AuthorizationTask` (the T01–T15 catalogue) and the 720-007 / 720-009 columns: assessment ref/date/assessor, rating,
  critical result, HSE verification, authorization ref, separate reassessment and annual review dates, credential expiry,
  evidence ref. Migration `training.0005` links any M6-era rows to their competency and stops, rather than losing data,
  if a row cannot be linked. The dev database held none (backup `ohsms-dev-before-m18-training.dump`); the 15 imported
  tasks went with the catalogue.
- Workbook import (`/training/workbook/import/`) and the 720-009 export; the Authorizations tab and page; the Import page.
- The overview's "authorizations on hold" queue became "task authorizations due for review" (review date passed).

## Pages

Four tabs: Matrix, Employees, Competencies, Plan. Employees show name, role, duties, gaps, app access; a Retired filter.
Competencies show name, category, critical, refresher, role levels, criteria; a Retired filter. The profile folds the
Closed and Not applicable groups so open work comes first.

## Checks

Backend 363 tests (three parallel parts), no missing migrations; frontend typecheck, lint, build. Browser (Playwright):
four tabs and no TR codes or E-numbers in lists, export download, phone widths without sideways scroll; add and delete a
competency; add an employee, assign Permit to Work outside the role, record training with an evidence file, Authorized
refused before verification, Supervised only recorded, Remove retires an employee with history; delete a planned
session. Test rows removed afterwards (22 employees, 37 competencies, 0 authorizations remain).

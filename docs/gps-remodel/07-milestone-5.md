# Milestone 5 — monthly OHS reports

Branch `gps/m5-monthly-reports` (from `gps/nav-groups`).

Follows the prototype's monthly report screen (wireframe 1k): readiness, locked figures, an editable narrative, HSE approval, a frozen snapshot, and corrections as a new revision.

## What GPS gets

- **One report per month** (`/monthly-reports/YYYY-MM`), in the prototype's six sections:
  1. Executive summary
  2. Statistics
  3. Activities
  4. Resource needs
  5. PI league
  6. Next month
- **Figures are computed, never typed.** Section 2 comes from the records:
  - **Potential incidents:** submitted, accepted, unique issues, participation, members on target.
  - **Incidents** (by date of incident): total, recordable injuries, lost-time injuries, fatalities, first aid, near misses, property damage, spills.
  - **Rates:** LTIFR and TRIFR per 1,000,000 hours worked.
  - **Actions:** raised, closed, open at month end, overdue at month end.
  - **Investigations:** opened and closed.
  - **Documents:** revisions taking effect, reviews overdue at month end, change requests received.

  A wrong figure is corrected at its source; the draft updates until approval.
- **Monthly inputs** cover figures the app doesn't capture. The defaults are jobs completed, toolbox talks held, permits to work issued and hours worked.
  - The HSE Manager can add or retire inputs; retired inputs keep their past values.
  - **A missing input is "not entered", never 0.** "Not applicable" needs a reason.
  - Every change is kept in a history.
  - LTIFR and TRIFR show "Needs hours worked" until hours are entered.
- **Readiness checks** block approval until:
  - the month has ended;
  - every PI submitted in the month has been reviewed;
  - each input is entered or marked not applicable;
  - the executive summary is written.
- **Baselines** show the previous month and a 12-month average, both from approved reports only. Draft figures from other months are never used.
- **"Draft from the figures"** writes a factual first summary from section 2 for HSE to review and edit. It runs on the server; nothing is sent to an outside AI service.
- **Preview PDF:** the draft as a PDF, built from live figures and watermarked DRAFT.
- **Approve & lock** (HSE Manager):
  - freezes figures, inputs, league, narrative, readiness and baselines into an immutable snapshot (Rev 1);
  - notifies everyone with `reports.view`;
  - generates the PDF in the background on the Celery worker. The PDF is stored privately with its SHA-256 and never re-rendered. If generation fails it shows "Try again".
- **Changed since approval:** if a record or input for an approved month changes later, the report lists what differs from the approved figures, for example "Lost-time injuries 0 → 1". It also suggests starting a correction.
- **Corrections:** "Start correction" needs a reason and opens Rev 2 as a draft. Rev 1 stays in force, and is what viewers see, until Rev 2 is approved. Both revisions keep their PDFs.
- **Who sees what:** management observers (`reports.view`) see approved revisions and their PDFs only; drafts and inputs are the HSE Manager's. Staff have no access.
- **Navigation:** Check & improve now has **Monthly reports** and **Safety analytics** (the existing date-range reports page, previously "Reports").

## Data model (`apps/monthly_reports`)

| Model | Notes |
|---|---|
| `InputDefinition` | Per organization: code (fixed once created, since snapshots refer to it), label, unit, active. GPS defaults are created on first use. |
| `MonthlyInput`, `MonthlyInputHistory` | One value per input per month, or not applicable with a reason. A constraint stops a value and "not applicable" being set together. History keeps every change. |
| `MonthlyReport` | One per organization and month. Status (draft or approved), revision being drafted or last approved, narrative sections, correction reason. |
| `ReportSnapshot` | One per approved revision: frozen JSON, approver, time, PDF, SHA-256, PDF status. Read-only in admin. |
| `ReportHistory` | Started, approved, correction, PDF generated. |

The PDF is built with ReportLab on the server from the snapshot data, and served only through the API with access checked: `organizations/<org>/monthly-reports/<YYYY-MM>/…`.

## Permissions

| Action | Who |
|---|---|
| Approved reports and PDFs | `reports.view` (HSE, Management Observer) |
| Drafts, live figures, inputs, narrative, preview, approve, correct, input settings | `ohs.manage` (checked in the API and again in the services) |

## Other changes

- **New dependency:** `reportlab==4.2.2` (server-side PDF).
- **`kombu==5.4.2` pinned.** Rebuilding the image pulled a newer kombu that needs redis-py 6.1+, so the Celery worker wouldn't start. This was a hidden problem in the existing requirements; it showed up on the first rebuild. Pinning keeps the versions that already worked; nothing is upgraded.
- **`docker-compose.yml`:** the Celery worker now mounts the same `media_files` volume as the backend. Before, files saved by tasks landed in `backend/media` on the host and the backend couldn't serve them.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **175 tests, OK** (162 at M4), with 13 new tests covering inputs, figures, readiness, approval, the PDF, corrections, baselines and access |
| Mutation check (13 rule removals) | All caught: approval ignoring readiness; missing input, unfinished month or pending PIs treated as ready; narrative editable after approval; correction without a reason; first aid counted as recordable; rates shown as 0 without hours; observers seeing drafts; not applicable without a reason; no change detection; overdue ignoring the target date; inputs entered by non-HSE through the service |
| `makemigrations --check`, typecheck, lint, build | Clean. The report pages load on demand; the main bundle is 476 kB (150 kB gzip) |
| Browser, HSE desktop (October 2026, dev data) | Start report → readiness lists the missing inputs and 3 PIs awaiting review → PIs reviewed → jobs 142, toolbox talks 8, hours 12,000, permits not applicable with a reason → summary drafted from figures and saved → preview PDF → Approve & lock → snapshot Rev 1; PDF generated by the real Celery worker and served (2 pages, checked visually) |
| Browser, Management Observer (phone) | List shows October 2026 "Approved · Rev 1" with its PDF; the report is read-only with no inputs; September shows "not approved yet" |
| Browser, staff | Access denied |
| Browser, correction | "Start correction" with a reason → Rev 2 draft; the observer still sees Rev 1 |
| Console | No errors, apart from the expected 404 response for the unapproved month |

## Database changes, data migration and rollback

| Migration | Kind | Notes |
|---|---|---|
| `monthly_reports.0001` | Schema, new tables only | No existing rows are touched. Default inputs are created per organization on first use, not by migration. |

Applied to the local dev database only. For live use, back up first (`pg_dump -Fc`), and rebuild the backend and worker images for ReportLab and the kombu pin.

**Rollback:** `migrate monthly_reports zero`. This drops reports, snapshots and inputs (PDF files stay in storage), so export the approved PDFs first.

## Known limitations

- **Approval is by the HSE Manager.** There's no second approver (for example the MD) and no signature on the PDF.
- **No GPS logo on the PDF** yet. The organization name is in the title and footer.
- **No historical baselines from before the app.** The prototype's "2025 average (historical baseline)" isn't there; averages start once reports are approved in the app.
- **Approved reports aren't filed as records automatically.** They could be filed in the M4 records register under a retention class.
- **Hours worked is entered for the whole organization,** not per site, so rates are company-wide.
- **Recordable injuries means** injury, medical treatment, lost-time injury or fatality; first aid is excluded. Confirm this matches how GPS reports.
- **Figures for the current month** reflect the records as they are now. "Open or overdue at month end" is worked out from close dates, so an action reopened later can make past figures differ. The approved snapshot keeps the figures as they stood at approval.
- **Local dev data:** the three October 2026 PIs were accepted during the check; October 2026 has Rev 1 approved and Rev 2 being drafted as a correction, with synthetic inputs and narrative.

## Next milestone — proposal

Training and competence (prototype: required courses by role, training matrix, sessions, expiring training), or PPE requests and issue. Training also feeds the overview's "Training gaps" figure.

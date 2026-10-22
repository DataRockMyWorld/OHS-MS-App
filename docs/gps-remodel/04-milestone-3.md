# Milestone 3 — potential incidents, issues, targets and the league

Branch `gps/m3-potential-incidents` (from `gps/m2-permissions-actions`).

## What GPS gets

- **Report a potential incident (PI)** from a phone in four short steps, following the prototype's mobile flow:
  1. When and where?
  2. What did you see? Unsafe act / unsafe condition / near miss / quality; impacts; short title; description.
  3. What did you do? Immediate action; up to 5 photos.
  4. Check and send.

  "Report" in the phone tab bar now opens this form. Incident reporting stays on the Incidents page.
- **Poor connectivity:**
  - The draft is saved on the phone as it is typed.
  - Pressing Send puts the report in an on-device outbox (IndexedDB, photos included), which delivers it when there is a connection: immediately, on reconnect, and every 30 s while anything is waiting.
  - A report shows "Submitted" **only after the server confirms it**. Until then it reads "Saved on this phone · will send when connected".
  - The header shows "N waiting to send".
  - Photos are downscaled on the phone (longest side 1600 px, JPEG) before storing and sending.
- **No duplicates from retries:**
  - Each report carries a device-generated `client_submission_id`; a retry returns the original report (HTTP 200 instead of 201).
  - Each photo carries a `client_upload_id`.
  - Database unique constraints back both, so a concurrent retry also resolves to the original.
- **HSE review** (desktop screen per the prototype):
  - **Accept** creates an issue.
  - **Link to issue** is offered for possible duplicates (open issues of the same type at the same site). It accepts the report onto that issue: the reporter is still credited and the issue and its actions are shared.
  - **Request info** and **Reject**: the reason is shown to the reporter.
  - **Reopen review** undoes a decision and removes its credit.
  - The reporter answers an info request from the report page. Every step is in the report's history, and the reporter is notified of each decision.
- **Issues:** one record per real hazard, with its linked reports and actions.
  - Actions are raised from the issue through the shared action tracker: `source_type = issue`, validated and tenant-scoped like the other sources.
  - An issue closes only with a resolution note and no open actions.
- **Credit and targets:**
  - Only accepted reports count, in the month they were **submitted**, even if accepted later.
  - Targets are per job role and effective-dated from the first of a month. Scheduling a change ends the current target the day before, so past months keep the target that applied.
  - A default target (no job role) covers members whose job role has none.
  - A member's target is the one for the job role they held on the month's last day (today, for the current month).
- **League** (every member can see it):
  - It ranks by achievement %. Ties share a rank and sort alphabetically, as the prototype specifies.
  - Members without a target are listed unranked.
  - The company summary shows participation (accepted up to each member's target ÷ total target), members on target, accepted reports, unique issues and the number awaiting review.
  - The staff home page shows the prototype's compliance ring ("2 of 2 accepted in Oct 2026 · N pending review").
- **HSE target screen** (`/pi-targets`): target history and "Schedule target change".
- **Code-splitting:** pages load on demand, so the first download fell from 2.96 MB (894 kB gzip) to 471 kB (148 kB gzip). The PDF library loads only on the investigation page.
  - The PI pages stay in the main bundle so a report can be finished and sent after the connection drops.
  - Home, Actions and the league are prefetched in the background after sign-in.
  - A missing page while offline shows a plain "needs a connection" screen, instead of the router's developer error page.

## Data model (`apps/observations`)

| Model | Notes |
|---|---|
| `PotentialIncident` | Per-organization reference `PI-YYYY-NNNN`, `client_submission_id` (unique per reporter), type, impacts, title, description, immediate action, site, location, `occurred_at`, `submitted_at`, `credit_month`, status, issue, `is_duplicate`, reviewer, `review_note` |
| `PIPhoto` | Private path `organizations/<org>/potential-incidents/<pi>/…` (255 chars), `client_upload_id` unique per report, images only, ≤ 10 MB, ≤ 5 per report, upload throttle `uploads` |
| `PIStatusHistory` | Every status change |
| `Issue` | `ISS-YYYY-NNNN` per organization; open/closed with closure note |
| `PITarget` | Organization, job role (null = default), monthly target, `effective_from` (1st of a month), `effective_to` |

Per-organization references lock the organization row while numbering, so concurrent submissions in one tenant can't draw the same number. Older modules still number with `count()+1`.

Also added:
- `GET /sites/`: active sites for the report form. Sites are managed in Django admin for now.
- `CorrectiveAction.source_issue`.
- Vite proxies `/media` in development, so photos display. Production serves signed S3 URLs (M2 settings).

## Permissions

| Action | Who |
|---|---|
| Submit a PI | `incidents.report` (Staff, Management Observer, HSE) |
| See PIs | Own reports; everyone's with `records.view_all` |
| Accept / reject / request info / reopen review | `ohs.manage` |
| Answer an info request | The reporter |
| Issues (read) | `records.view_all`; create, close, reopen: `ohs.manage` |
| League, targets (read) | Every member; scheduling targets: `ohs.manage` |

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **127 tests, OK** (102 at M2): 25 new PI tests, and PIs and issues added to the tenant-isolation suite |
| Mutation check | All caught: accepted-only credit, duplicate linking, staff see own reports, HSE-only review, effective-dated targets, shared ranks. The idempotency pre-checks are backed by the database constraint and race fallback; removing a pre-check alone is (correctly) still idempotent. Removing the race fallback, or the photo pre-check plus fallback, fails the tests. |
| `makemigrations --check`, typecheck, lint, build | Clean |
| Headless browser, phone viewport | Staff report with photo → "Submitted · pending review". Connection dropped while the form was open → "Saved on this phone", offline banner, header count. Reconnected → delivered once, with its photo. |
| Headless browser, HSE | Accept → issue `ISS-2026-0001`; the second report shows "Possible duplicate" → linked and credited ("duplicate"); league ranks 1 / 2 / 2 |
| Route sweep, all three profiles | Nav and guards as specified; no console errors |

## Database changes, data migration and rollback

| Migration | Kind | Notes |
|---|---|---|
| `observations.0001` | Schema, new tables | PIs, photos, history, issues, targets |
| `observations.0002` | Data | For each existing organization: creates job roles Technician, Management and Administration (if missing) and targets 2 / 1 / 1 from the **first day of the month the migration runs**, so earlier months, before PIs existed, don't count as missed. Backward deletes only those targets (tagged by note); the job roles are kept because members may be assigned to them. |
| `corrective_actions.0004` | Schema, additive | `source_issue` |

No existing rows are changed. Applied to the local dev database only. For live use, back up first (`pg_dump -Fc`).

**After migrating:** assign job roles on the Team page. Members without a job role have no target unless HSE sets a default.

**Rollback:** `migrate corrective_actions 0003` then `migrate observations zero`. This drops all PIs, photos (database rows; files remain in storage), issues and targets, so export them first.

## Known limitations

- **Cold start offline.** There's no service worker, so the app can't be *opened* without a connection. It must already be loaded, for example a tab left open, when the connection drops. Reports in the outbox are safe across reloads and send on the next visit. A service worker (installable PWA) is the next step for field use.
- **Draft photos** are kept in memory until Send; closing the form before Send loses them, while the text draft survives. After Send, photos are stored on the device until delivered.
- **Shared phones.** Outbox entries belong to the member who created them and are only sent with that member's session. Another member signing in on the same phone doesn't send or see them.
- **Mid-month joiners** get the full monthly target. The prototype proposes proration "as a default"; it's not implemented and is waiting for a decision.
- **New organizations** created after the migration get no default job roles or targets; HSE sets them.
- **Near-miss identity.** PI near misses and incident near misses aren't linked yet (the "shared event identity" item in the assessment).
- **Possible duplicates** are suggested only by matching type and site. There's no text similarity.
- **No HSE dashboard card for PIs.** The review count is on the PI list, but the HSE dashboard has no "PIs awaiting review" attention card yet; that belongs with the overview dashboard rebuild.
- **Local dev data:**
  - two synthetic sites;
  - job roles assigned to the three dev accounts (staff = Technician, observer = Management, admin = Administration);
  - five synthetic PIs and one issue from the browser checks.

## Next milestone (M4) — proposal

Choose one, depending on what GPS needs first:
- **Controlled documents**: permanent identity, PDF revisions, approval evidence recorded by HSE, release with effective and review dates, audience, archive. Needs private storage, which M2 already requires in production.
- **Monthly reports**: inputs where "missing ≠ 0", readiness checks (all PIs reviewed, jobs entered), HSE approval, a frozen snapshot, server-side PDF via Celery, revisions. The PI figures from this milestone feed it.

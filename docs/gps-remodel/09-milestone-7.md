# Milestone 7 — Overview (attention queue)

Branch `gps/m7-overview` (from `gps/m6-training`, after the sidebar heading commit d671c20).

Follows the prototype's Overview and wireframe **1a, "Attention queue — work first, figures second"**: a list of what is waiting on the viewer, then the month at a glance, each linked to its source list.

## What GPS gets

- **Needs your attention.** Each row is a count from its source module, with a one-line detail, linked to that module's list already filtered. Rows show only to members who can act on them, and only when there is something to do. Decisions others are waiting on come first, then dated work.

  | Row | Counted from | Who sees it | Opens |
  |---|---|---|---|
  | PIs awaiting review (oldest age) | PIs `submitted` | `ohs.manage` | `/potential-incidents?status=submitted` |
  | Incident reports to review | Incidents `reported` (drafts excluded) | `ohs.manage` | `/incidents?status=reported` |
  | Actions with completion evidence to verify | Actions `implemented` | `ohs.manage` | `/corrective-actions?status=implemented` |
  | Effectiveness reviews to record | Actions `verified`, review required | `ohs.manage` | `/corrective-actions?status=verified` |
  | Overdue actions (most overdue) | Past target, not completed | `records.view_all` | `/corrective-actions?overdue=1` |
  | Investigations past target date | Open investigations | `records.view_all` | `/investigations` |
  | Documents due for review within 30 days; approved revisions ready to release; change requests to decide | `documents.services.attention()` | `documents.maintain` | Register (filtered), change requests |
  | Competence gaps (critical, expired); assessments pending; evaluations due; planned sessions past their date | `training.services.attention()` | `training.maintain` | Matrix, sessions |
  | Last month's report to approve (what is still needed), or a correction to approve | Monthly report readiness | `ohs.manage` | `/monthly-reports/YYYY-MM` |

- **At a glance** for the chosen month (‹ › switcher, no future months), labelled "Live figures, not a report". Accepted PIs / target, unique issues, overdue actions, training gaps, recordable incidents, lost-time injuries, each monthly input (toolbox talks, permits, jobs) and LTIFR. The figures come from the monthly report's `compute()`, so the overview and the report never disagree. **A missing input shows "⚠ Not entered", never 0**; LTIFR shows "—, needs hours worked".
- **Report status** for the month: approved (revision and date, link to the snapshot), not approved yet, or in progress.
- **Management observers** see the figures and report status only. Links to lists they can't open (records, drafts) are withheld; the report link appears only once a revision is approved.
- **Staff** keep their own home (my PIs, my training, my actions, my reports), unchanged.

## API

`GET /api/v1/dashboard/?month=YYYY-MM` (`dashboard.view`) returns `{attention: [...], glance: {month, rows, report}}`. The old executive dashboard payload (KPIs, trend, funnels) is replaced; nothing else used it. Logic is in `apps/dashboard/services.py`; nothing is stored.

## Fixes found on the way

- **List filters were silently ignored.** Axios sent arrays as `status[]=open`, which django-filter doesn't read, so the status, type and priority selects on the incident and action lists had no effect. `lib/axios.ts` now sends repeated keys (`status=open`).
- **"Overdue" meant three different things.** The model's `is_overdue` counts past-target actions not yet completed; the list's `?overdue` filter also counted completed actions awaiting verification; the monthly report counted every action not closed with a target before month end (for the current month, including actions due later in the month). All three now use the model's rule: past target and not completed, as of month end, or today for the month in progress. This can lower the "Actions overdue at month end" figure for draft reports; approved snapshots are unchanged.
- **Lists accept links.** Incidents: `?status`, one or more `?incident_type`, `?date_from`/`?date_to` (shown as a chip, cleared with Clear). Actions: `?status`, `?overdue=1`. PIs: `?status`. PI league: `?month`.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **208 tests, OK** (191 at M6), with 17 new tests in `apps/dashboard/tests/test_overview.py`; the dashboard tenant-isolation test was rewritten for the new payload |
| `makemigrations --check`, typecheck, lint, build | Clean; main bundle 478 kB (151 kB gzip) |
| Browser, HSE desktop and phone (dev data) | Queue: October Rev 2 correction to approve, 1 effectiveness review, 4 competence gaps (4 critical), 2 assessments pending. "Effectiveness review" opened the action list filtered to `status=verified` (1 row). October at a glance matched the approved report (jobs 142, toolbox talks 8, permits not applicable with its reason, LTIFR 0); "Recordable incidents" opened the incident list filtered to the four types and 1–31 Oct |
| Browser, Management Observer | Figures and report status only; no queue, no links to records or drafts |
| Console | No errors, no failed API calls |

## Database changes

None.

## Known limitations

- **No sidebar badges.** The prototype shows counts beside PIs, Actions and Documents in the sidebar; not added yet.
- **Investigations past target** opens the whole investigation list; that list has no URL filters yet.
- **Monthly inputs show "not entered" until the month's inputs are typed**, so the current month always shows warnings until HSE fills them in. This is deliberate (missing ≠ 0).
- **Observers see live figures.** M5 restricted live report figures to HSE; the overview shows observers the same live figures the old dashboard did, labelled as live. Confirm this is wanted, or limit observers to approved snapshots.
- The old charts (incident trend, investigation funnel, action pipeline) are gone from the home page; date-range charts remain under **Safety analytics**.

## Next milestone — proposal

HIRA per GPS-HSP-612 (versioned 25-cell matrix, controls, acceptance decision), legal and compliance per HSP-613, or incidents and investigations per HSP-102. PPE is waiting on a procedure.

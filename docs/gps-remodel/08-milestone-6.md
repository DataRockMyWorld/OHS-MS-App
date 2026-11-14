# Milestone 6 — competence, training and awareness

Branch `gps/m6-training` (from `gps/m5-monthly-reports`).

The module follows **GPS-HSP-720 Competence, Training and Awareness** (Rev 0, effective 1 October 2026), ISO 45001 clauses 7.2 and 7.3, and the prototype's training matrix ("role-required courses × technicians").

## What GPS gets

| HSP-720 | In the app |
|---|---|
| §4 Determine competence | **Competence requirements**: induction, awareness, training course, practical task competence, or licence/certificate. Each records its criteria (critical safe steps), source (HIRA, law, customer, SOP, manufacturer), whether competence is **assessed**, whether **authorization** for independent work is needed, whether it is **critical**, and a refresher or reassessment interval set from risk (empty = no fixed expiry). Requirements are assigned to job roles. Practical task competence must be assessed; the app refuses "attendance only". |
| §4 Starting points | "Add HSP-720 starter requirements" creates the §4/§5 list (induction, PPE, fuel and ignition hazards, isolation/LOTO, task risk assessment and PTW, pump and tank-top safe methods, driving entitlement, vehicle and journey, toolbox-talk delivery, office fire and welfare, storage and handling). They have **no roles and no intervals** until HSE and Operations confirm them, as §12 requires. |
| §4 Matrix and states | **Training matrix** per job role: workers × requirements, critical requirements first. Each cell shows, in symbols and words (never colour alone): ✓ current to a date, ✕ expired, ○ not completed, or — not required / not applicable. Beneath that are the competence state (not assessed, gap identified, development under supervision, competence verified), authorization (authorized / not authorized) and ⚠ restricted. **Training, competence and authorization are kept separate.** |
| §4 Applicability | A requirement can be added for one worker (customer or site specific), or marked not applicable to them **only with a reason**. |
| §5 Induction and supervised work | Supervised development needs its supervisor and limits recorded. Restrictions show on the matrix, on the worker's record and on the staff home page, so they can be checked before dispatch. |
| §6 Plan and tracker | **Training sessions** (TRN-YYYY-NNNN), each linked to the requirements it addresses, with intended outcome, trainer and trainer competence checked, method and location. **Plan session for gaps** (per matrix column) invites the workers who don't meet that requirement. Marking a session held needs **attendance for every invitee** and a **follow-up date** for evaluation at work. Attendees get the training recorded; absentees are listed for catch-up. |
| §6, §8 Attendance ≠ competence | A held session records completion only. Where a requirement needs assessment it stays "competence pending" (shown as "Trained, competence assessment pending" in the attention list). |
| §8 Assessment | A verified assessment records assessor, method and date. **A worker can't assess themselves.** Practical skills need a practical demonstration, workplace observation, or recognised existing qualification (written questions are refused). A gap needs a development action and due date. Assessment sheets can be attached. Losing verified competence **withdraws authorization automatically**. |
| §5, §8 Authorization | Operations' permission for independent work is recorded with who, when and the tasks and limits covered. It is refused until competence is verified. Withdrawing it needs a reason. |
| §8 Evidence validity | Completion or assessment sets "valid until" from the requirement's interval. A licence takes its own expiry date. Expired evidence makes the cell ✕ and the requirement not met; anything expiring within 60 days is flagged. |
| §6, §10 Effectiveness | After the follow-up date, the session's **effectiveness at work** is recorded (effective / not effective, what was observed), separately from attendance and competence. Sessions due an evaluation are flagged. |
| §10 Monthly review | Attention list: gaps (critical counted separately), expired, expiring within 60 days, assessments pending, planned sessions past their date, evaluations due. The **monthly report** gains a "Competence and training" section: sessions held, attendance (attended ÷ invited), competence gaps, critical gaps. |
| §7 Awareness | Each member has **My training**: their requirements, status, restrictions and authorization scope, with a reminder to raise uncertainty before starting a task. A summary card is on the staff home page. |
| §11 Records | Every change writes a history entry, which can carry an evidence file. Files are private and served only to the worker and to matrix viewers. Records can't be edited in Django admin. |

Screens:
- **Training matrix** (`/training`): role picker, attention strip, matrix, cell panel.
- **My training** (`/training/me`).
- A worker's record (`/training/workers/:id`).
- **Plan & tracker** (`/training/sessions`, `/training/sessions/:id`).
- **Requirements** (`/training/requirements`).

"Training & competence" is in the sidebar under Support (7).

## Permissions

New capability **`training.maintain`**: keep training, assessment and authorization records. `ohs.manage` implies it. Grant it on the Team page to the Administrative Officer/HR function, and to senior technicians who record assessments.

| Action | Who |
|---|---|
| Own training record (My training) | Every member |
| Matrix, any worker's record, sessions, requirements (read) | `team.view` or `training.maintain` |
| Record completion and evidence, assessments, authorizations, restrictions, applicability; plan, hold, cancel and evaluate sessions | `training.maintain` |
| Define requirements and role assignments; add the starter set | `ohs.manage` |

## Data model (`apps/training`)

| Model | Notes |
|---|---|
| `CompetenceRequirement`, `RoleRequirement` | As above; unique name per organization |
| `WorkerApplicability` | Added for this worker, or not applicable, with a reason |
| `CompetenceRecord` | One per worker × requirement, holding three separate parts: completion/evidence (date, reference, session, valid until); assessment (state, date, assessor, method, notes, gap action, owner, due); and authorization (by, date, scope). Plus restrictions. |
| `CompetenceEvent` | History with an optional evidence file (`organizations/<org>/training/<user>/…`) |
| `TrainingSession`, `SessionAttendee` | Plan and tracker; attendance invited, attended or absent; effectiveness pending, effective or not effective |

Matrix cells, gaps and attention are computed from these records; nothing derived is stored.

Also changed: the monthly report computes training figures; the home page has a "My training" card; `RequireCapability` usage is unchanged.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **191 tests, OK** (175 at M5). 15 new training tests; training sessions added to the tenant-isolation suite; `training.maintain` added to the permission matrix |
| Mutation check (15 rule removals) | All caught: completion treated as competence; authorization not needed for compliance; self-assessment; written test for a practical skill; gap without action; supervision without limits; authorization before verified competence; authorization kept after a downgrade; not applicable without a reason; absentees credited; held without full attendance; expiry ignored; staff seeing other workers; effectiveness before the session is held; practical requirement without assessment |
| `makemigrations --check`, typecheck, lint, build | Clean; training pages load on demand; main bundle 478 kB (151 kB gzip) |
| Browser, HSE desktop | Starter set (12) → induction assigned to all three roles; LOTO and fuel to Technician (24 months) → Technician matrix shows every cell "○ Not completed, competence pending" → **Plan session for gaps** on induction invited the 3 workers with a gap → held, all attended, follow-up in 30 days → induction cell "✓ Current, competence pending" → assessment verified → "competence ✓" → LOTO recorded as supervised with limits → authorization refused ("only after competence is verified") → cell "under supervision · not authorized · ⚠ restricted" |
| Browser, staff phone | Home "My training: 2 of 3 requirements not yet met" with the LOTO restriction shown; `/training` goes to My training; sessions refused |
| Monthly report (live, Nov 2026) | Training sessions held 1 · Attendance 100% · Competence gaps 4 · Critical gaps 4 |
| Console | No errors apart from the intended 400 (authorization refused). A 403 from the matrix request when staff opened `/training` was found and fixed. |

## Database changes, data migration and rollback

| Migration | Kind | Notes |
|---|---|---|
| `training.0001` | Schema, new tables only | No existing rows are touched; there is no data migration. Starter requirements are added only on request. |

Applied to the local dev database only. For live use, back up first (`pg_dump -Fc`).

**Rollback:** `migrate training zero`. This drops requirements, records, history, sessions and attendance (evidence files stay in storage), so export first. The monthly report's training figures need the `training` app; rolling back the code to `gps/m5-monthly-reports` removes both together.

## Known limitations

- **Legacy matrix import.** GPS's existing Training Plan/Tracker and skill-profile workbooks aren't imported. HSP-720 §12 says legacy "Closed" entries aren't verified competence, so records should be entered as they are verified.
- **Assessors are recorded by name.** The app can't check that an assessor is competent in the task (§8); that remains a judgement recorded in the notes. Senior technicians record assessments in the app only if granted `training.maintain`.
- **Authorization is recorded, not given in the app.** Operations' decision is recorded by a record keeper with optional evidence, as with document approvals.
- **No expiry notifications.** Expiring and expired items appear in the attention list and on the worker's record, but nobody is notified automatically yet. That needs a scheduled task (Celery beat), which isn't set up.
- **Contractors and outsourced transport (§9)** and the **Drill Plan (§6)** aren't covered yet.
- **Matrix by role.** The matrix shows one job role at a time. Workers without a job role appear only through their own record. Customer- or site-specific requirements are added per worker, not per site.
- **Monthly report gaps are as recorded when the report is prepared**, not reconstructed for past months.
- **Local dev data:**
  - the 12 starter requirements;
  - induction assigned to all roles, LOTO and fuel to Technician;
  - session TRN-2026-0001 held with 3 attendees;
  - Sample Staff: induction verified, LOTO supervised with a synthetic restriction.

## Notes on HSP-720

1. §11 lists the Training Plan and Drill Plan under the same code, HRF-720-004 (flagged in §12). The app's sessions replace the tracker side; register the new forms or records under GPS-HSP-750 with unique IDs.
2. §8 asks for immediate and follow-up evaluation dates. The app requires the follow-up date when a session is marked held.

## Next milestone — proposal

PPE requests, issue and stock (prototype PPE screen and "PPE request awaiting finance evidence"), or the Overview dashboard rebuild. The prototype's attention queue now has real sources: PIs to review, actions to verify, document reviews, training gaps and report readiness.

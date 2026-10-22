# GPS OHS Management — repository assessment

Assessed 2026-10-21 on branch `gps/m1-foundation` (from `main` @ `f072464`).
The repository was treated as authoritative; `OHS-MS-App-Summary.pdf` was checked against it (§2).
Target requirements: the GPS remodel brief plus `GPS_OHS_Claude_Backend_Prompt.md` (kept outside the repo).
Design reference: `reference/gps-design/` (copied from the Claude Design export; it was not in the repo before).

No live/production data was available or touched. The only database used is the local Docker
Postgres volume, which held a single locally seeded admin account. Nothing here claims ISO 45001
compliance: the app maps modules to clauses, which is not conformity.

---

## 1. What exists

| Layer | Facts verified in code |
|---|---|
| Backend | Django 4.2.13, DRF 3.15.1, SimpleJWT, django-filter, drf-spectacular, Celery 5.4 (configured but unused), Postgres. 11 apps under `backend/apps/`. ~8.3k lines. |
| Frontend | React 18.3, TS 5.5, Vite 5.4, Tailwind 3.4, TanStack Query 5, react-hook-form + zod, @react-pdf/renderer (client-side PDFs), recharts. Feature folders under `frontend/src/features/`. |
| Tests | None existed in either codebase before M1. |
| Settings | `config/settings/{base,development}.py`. **`config/wsgi.py` points at `config.settings.production`, which does not exist**, so a gunicorn/WSGI deploy fails at import. |

## 2. Summary PDF vs. actual code

| PDF claim | Verdict | Evidence |
|---|---|---|
| Incident → investigation → CA flow, statuses as listed | ✅ Accurate | `apps/*/constants.py` `VALID_STATUS_TRANSITIONS` |
| Investigation/CA statuses auto-advance when fields are filled | ✅ Accurate, **and bypass role checks** | `InvestigationService.auto_advance`, `CorrectiveActionService.auto_advance` (`bypass_role_check=True`, actor = lead investigator / assignee) |
| Fully-effective review auto-closes the CA | ✅ Accurate | `CorrectiveActionService.add_effectiveness_review` (docstring says the opposite; code wins) |
| Last CA closing closes the investigation | ⚠️ Partly | Only when the investigation is already `recommendations_issued`, and only via the effectiveness-review path; a manual `transition → closed` does not cascade (`corrective_actions/services.py`) |
| Assignment sends an in-app notification | ⚠️ Over-fires | `corrective_actions/signals.py` notifies on **every** full `save()` with an assignee, so every PATCH re-notifies |
| Employees only see their own incidents | ✅ Accurate | `IncidentViewSet.get_queryset` |
| Supervisors+ open investigations and CAs | ⚠️ Backend lets employees create CAs | `CAPermission.has_permission` allows any non-auditor member |
| HSE managers+ create register entries | ❌ Not enforced by the backend | context, legal, HIRA, audits, objectives views use `IsAuthenticated` only (§6.3) |
| Super admins span all organisations | ❌ Not implemented | Querysets filter `organization=user.organization`; a super admin has no organization and sees nothing |
| Deletes are soft | ⚠️ Mostly | Incidents/investigations/CAs/audits/legal/HIRA soft-delete; context/objectives "delete" changes status; **audit findings, hazards and incident attachments (with their files) are hard-deleted** |
| JWT stored in the browser | ✅, refresh unused | Refresh token stored but never used; users are logged out when the 60-min access token expires |
| Celery worker missing config | ✅ Confirmed, fixed in M1 | `config/celery.py` absent; worker exited on start |
| No automated tests | ✅ Confirmed (now 38 backend tests) | — |

## 3. Design export — effective theme

The shared stylesheet `_ds/classical-…/styles.css` is the "Classical" system with a **gold** accent
(`--color-accent: #b68235`, gold 100–900 ramp). The prototype (`GPS OHS Prototype.dc.html`) overrides
the accent ramp inline with **blue** OKLCH values. The effective tokens are therefore:

| Token | Effective value | Source |
|---|---|---|
| Ground / surface / ink | `#f3f2f2` / `#eae9e9` / `#201f1d` | styles.css (unchanged) |
| Divider | `rgba(32,31,29,.16)` | styles.css `color-mix` |
| Neutral ramp 100–900 | `#f8f4f4` … `#2d2b2b` | styles.css |
| Accent | `oklch(.55 .13 250)` = `#2a75ba` | prototype override |
| Accent 100–900 | `#e8f6fe #cceafc #a4d5f7 #66abe5 #3a84ca #1e65aa #154d8c #12366a #0a224a` | prototype override (converted) |
| Sidebar | `linear-gradient(165deg, #e3fafe 0%, #b9e6fb 45%, #8fc3f5 100%)`, right border accent-300 | prototype inline |
| Logo halo | `radial-gradient(120% 90% at 30% 20%, #fafeff, #e7f9fe 55%, transparent)` | prototype inline |
| Header | `linear-gradient(90deg, #f4fcff, #f3f2f2)`, 18px 32px padding, 30px heading | prototype inline |
| Type | Cormorant Garamond headings, Lora body 15/1.55; only 400 and 600 are loaded, so the prototype's `500` headings render with the 400 cut | styles.css `@import` |
| Radii / shadows | 2 / 4 / 7px; ink-tinted whisper shadows | styles.css |
| Components | Outlined (never filled) buttons; bordered white panels; tinted tags; kicker labels; 2px accent tab underline; 3px accent left edge on attention rows | styles.css + prototype |

OKLCH → sRGB used the CSS Color 4 matrices. Only two near-white stops clip, by under one 8-bit unit.
Gradients interpolate in sRGB by default, so hex stops render the same as the prototype.

**Prototype-only behaviour that must not reach production** (none was carried over): the
"PROTOTYPE · SAMPLE DATA" bar and persona switcher; sample people (Akosua Mensah, Kwame Asante, …);
every figure (31/38, 19 issues, nav badges 4/3/4, …); the month switcher and "Live figures" tag (no-op);
`noop` buttons and their "Not wired in this prototype" toast; the simulated offline/"server confirmed"
timer; the mock WhatsApp delivery log; the phone frame and 09:41/4G status bar.

## 4. Startup and checks (before M1 changes)

| Check | Result |
|---|---|
| `docker compose up --build` | db, redis, backend and frontend up. **celery exited**: `The module config.celery was not found.` `backend/.env` was missing (created from `.env.example` during setup). |
| `manage.py check` | No issues |
| `makemigrations --check` | No changes |
| `manage.py test` | `Ran 0 tests` |
| `npm run typecheck` | Pass (in container; the host has no `node_modules`) |
| `npm run lint` | **Fail**: ESLint 9 found no `eslint.config.js` |
| `npm run build` / `vite build` | Pass; a single 2.96 MB JS chunk (894 kB gzip), too heavy for poor connectivity |
| Probe: second tenant's first incident | **IntegrityError** `incidents_incident_reference_number_key`. Run inside a rolled-back transaction. |

## 5. Module plan: reuse / adapt / add / defer

| Target module | Decision | Existing paths | Reason |
|---|---|---|---|
| Tenant core (orgs, sites) | **Reuse + fix** | `apps/core/models.py`, per-view `get_queryset` | Scoping pattern is sound; fixed the reference-number collision and anonymous-reporting flag in M1. Still needed: clients/OMCs, assets, a shared tenant-scoping mixin. |
| Identity, job roles, permissions | **Adapt** (M2) | `apps/accounts/models.py` `User.role`, `lib/permissions.ts` | One enum conflates job role and app permission. GPS needs membership + job role (effective-dated) + capability grants (HSE Manager / Staff / Management Observer + explicit extras). Keep `role` during transition. |
| Invite-only, phone login, optional email | **Adapt** (auth milestone) | `UserInviteView` (returns a temp password in the API response), `USERNAME_FIELD='email'` | Needs phone-normalised identity, expiring single-use invitations and a real verification provider. This is an auth rewrite, so it was explicitly out of scope here. |
| Potential incidents (PI) | **Add** `apps/observations` | Photo upload pattern in `IncidentService.add_attachment` | Review states, credit and idempotency rules differ from incidents. `IncidentType` lacks `quality`. Don't overload `Incident`. |
| Issues (deduplicated hazards) | **Add** | — | Many credited PIs link to one issue and one action set. |
| Shared action tracker | **Adapt** | `apps/corrective_actions/*` | Has history, effectiveness reviews and a service layer. Needs internal/external responsibility, GPS follow-up owner, external-notification records, technician site verification, HSE verification separate from completion, effectiveness-required/N/A, validated source links (issue, HIRA, legal evaluation, objective, meeting, drill, training, audit finding), assignee-only visibility for staff. Also: no investigation auto-close, no notification spam. |
| Incidents and investigations | **Adapt** | `apps/incidents`, `apps/investigations` | Keep records and history. Add restricted affected-persons access (`persons_involved` is readable by everyone who can read the incident), shared event identity with PI near misses, immediate/underlying causes, closure conditions. Two parallel status machines need reconciling. |
| Controlled documents | **Add** `apps/documents` | — | Nothing exists. Requires private storage first: in DEBUG, `config/urls.py` serves `/media/` without authentication. |
| PI targets and league | **Add** | `apps/objectives/services.py:get_league_table` is a different concept | Effective-dated targets per job role (technician 2, management/admin 1). Accepted-only credit, duplicates credited. |
| Context, interested parties, risks and opportunities | **Adapt** | `apps/context/*` | Good base (SWOT tags, categories). Needs backend role checks, related-field tenant validation, annual review history and source links. |
| Objectives | **Adapt** | `apps/objectives/*` | Baseline/target/measurements/linked metrics exist. Needs quarterly 0–3 effectiveness, programme actions via shared tracker, budget, successor links. |
| Legal requirements and evaluations | **Adapt** | `apps/legal/*` (`LegalComplianceReview` exists) | `compliance_status` is directly writable on the requirement. Compliance must come only from a dated evaluation with evidence. Imports need an "unverified" state. |
| HIRA | **Adapt** | `apps/risk_assessments/*` | Uses generic score bands (`compute_risk_level`: ≤4 low, ≤9 medium, ≤16 high). GPS requires a versioned 25-cell matrix (e.g. L5×S1 = 5 is *Moderate*, L2×S3 = 6 is *Low*), human/environment/asset ratings, preventive/protective controls, an acceptance decision, finalise validation. |
| Audits | **Reuse + fix** | `apps/audits/*` | `RaiseCAfromFindingView` creates a CA without `CorrectiveActionService` (no history row). Add role checks and FK validation. |
| PPE requests and stock | **Add** `apps/ppe` | — | Ledger-based stock, partial approvals/receipts/issues, finance evidence recorded by HSE. |
| Training matrix, meetings, drills | **Add** `apps/training` | — | Role-required courses, validity, competence evidence separate from attendance. |
| Monthly reports | **Add** `apps/reporting` | `apps/dashboard/reports_views.py` (metric queries reusable) | Inputs with "missing ≠ 0", readiness checks, HSE approval, frozen snapshot, server PDF via Celery, revisions. |
| Overview dashboard | **Adapt** | `apps/dashboard/views.py`, `features/dashboard` | Rebuild around the attention queue and "at a glance" with source-linked figures. |
| AI executive-summary draft | **Defer** (after reporting) | — | Must only draft from a verified snapshot. |
| Notifications / WhatsApp | **Adapt / defer** | `accounts.Notification`, signals | Fix duplicate notifications. Outbox + provider adapter later. No fake deliveries. |
| Offline / poor connectivity | **Add** (with PI) | — | Client outbox and draft states, server idempotency keys, upload sessions. Code-split the 2.9 MB bundle. |
| Anonymous public reporting | **Adapt (done in M1)** | `apps/incidents/public_*.py`, `pages/AnonymousReportPage.tsx` | Now off per organization by default; see §8. |
| ISO 45001 reference page | **Reuse** | `features/standard` | Paraphrased guidance, not clause text. Label it as guidance, not authority. |
| App shell and theme | **Adapt (done in M1)** | `components/layout/*`, `components/ui/*` | — |

## 6. Risks

### 6.1 Migration and data
- **Reference numbers** were globally unique but numbered per tenant. Fixed in M1 with a per-organization constraint; rollback caveat in the M1 record. CA, AUD and LEG use global sequences, so they don't collide but they leak other tenants' volume. Generation is `count()+1`, so concurrent creates can raise IntegrityError and need a retry or sequence table.
- **Role model change** (M2): map each existing `role` to the new permission sets with a reversible data migration; keep the column until both sides switch.
- **Email → phone identity:** `USERNAME_FIELD='email'` with `unique=True`. Optional email needs a new username field, a backfill and a careful auth cut-over.
- **Action statuses:** the new lifecycle must map existing `implemented` / `closed` rows and keep `CorrectiveActionStatusHistory` intact.
- **HIRA:** existing `risk_level_*` values come from the generic bands. Don't silently reclassify. Store a matrix version and mark legacy assessments for review.
- **Attachments:** hard deletion removes files. Before adding documents or PI photos, switch to soft-delete plus private storage, and migrate existing files.
- `Incident.investigation_id` is a bare UUID, not a FK, so it isn't referentially enforced.

### 6.2 Cross-tenant (remaining after M1)
- **Related-field validation is missing** in `ContextIssueWriteSerializer` (identified_by, interested_party), `LegalRequirementWriteSerializer` (department, responsible_person), `AuditCreateSerializer` (department, lead_auditor) and `HazardAssessmentCreateSerializer` (department, assessed_by, reviewed_by). Another tenant's user or department ID is accepted. Incidents, CAs and investigations validate correctly (now tested). *(Fixed in M2. Correction: objective `owner_id` is read-only in the serializer, so it was never writable cross-tenant; it cannot be set at all, see `03-milestone-2.md`.)*
- `/media/` is served without authorization in DEBUG; in production, presigned S3 links last an hour and there is no download authorization layer.
- The public report endpoint has no throttling.

### 6.3 Permission mismatches (frontend gate vs. backend enforcement)
| Surface | Frontend | Backend |
|---|---|---|
| Context, legal, HIRA, audits, objectives, reports, dashboard | View: supervisor+; write: HSE+ | **Any authenticated member can read and write (incl. delete)** |
| Create CA | supervisor+ | Any non-auditor member |
| CA list | — | Employees see **all** org CAs (GPS: own/assigned only) |
| Incident assign/reassign | Shown to supervisors | HSE Manager+ → 403 for supervisors |
| Auditor | Ranked above employee; "Report incident" shown | Read-only; incident create → 403 |
| Team list | supervisor+ route | Any member can list colleagues incl. phone numbers |
| KPI measurements | supervisor+ | Any member |
| Grant `super_admin` | — | Org admins could grant it (**fixed M1**) |
| Anonymous report review | — | Any member could read reporter contacts (**fixed M1**) |

### 6.4 Workflow conflicts with GPS rules
- A fully-effective review closes the CA in the same step, and the CA cannot close at all without one. GPS requires completion, HSE verification and effectiveness review to be separate, plus an explicit "effectiveness not applicable" closure.
- Last CA closed auto-closes the investigation with no investigation review (§7).
- Auto-advance moves records forward on field presence, bypassing role checks.
- `actions_implemented` on incidents is set by hand and isn't derived from actions.
- Legal compliance can be set without an evaluation.
- HIRA classification comes from score bands.
- Investigation PDFs are generated client-side from live data (not from approved snapshots) and include only the first 25 CAs.

## 7. Celery and automatic closures
- **Celery:** `config/celery.py` was missing, so the worker exited. Fixed in M1; the worker now reports `ready`. No task exists yet; it'll be needed for report PDFs and the notification outbox.
- **Automatic closures (verified):**
  1. `add_effectiveness_review(fully_effective)` sets the CA to `closed` directly. It writes history but skips `transition_status`.
  2. It then calls `InvestigationService.check_cascade_close`. When the investigation is `recommendations_issued` and all linked CAs are closed, the investigation is set to `closed` with `bypass_role_check=True` and actor = lead investigator.
  3. `auto_advance` on investigations and CAs moves statuses forward on field presence.

  These are pinned by `apps/corrective_actions/tests/test_workflow.py` and should change in M2: closure requires the investigation review/decision.

## 8. Anonymous public reporting
- Routes: frontend `/report/:orgSlug` (`pages/AnonymousReportPage.tsx`); backend `POST /api/v1/public/report/<slug>/` (no auth); review at `/api/v1/anonymous-reports/` (+ `/<uuid>/`).
- Before M1: open for every active organization; review readable by any member, including reporter contact details; the page offered incident types the backend rejects; the page said "your safety team has been notified" (no notification exists).
- After M1: `Organization.anonymous_reporting_enabled` (default **False**, so GPS is disabled). The public GET/POST return the same 404 as an unknown slug. Review needs HSE Manager+. Existing reports are kept and remain reviewable. The page shows an "unavailable" state. The flag can be switched on per organization in Django admin for future optional use.

## 9. Recommended first milestone (implemented as M1)
Startup blockers, regression tests (tenant isolation, record visibility, changed workflows), the GPS
theme and application shell, with every existing route kept working. See `02-milestone-1.md`.

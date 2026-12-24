# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

An ISO 45001:2018 Occupational Health & Safety Management System (OHS-MS). Multi-tenant SaaS: a
Django REST Framework API (`backend/`) and a React + TypeScript SPA (`frontend/`), backed by
Postgres, Redis, and Celery.

## Commands

### Local dev via Docker (recommended — runs db, redis, backend, celery, frontend together)

```bash
docker compose up --build
```

Backend on `:8000`, frontend on `:5173` (Vite proxies `/api` to the backend), Postgres on `:5432`,
Redis on `:6379`.

### Backend, run standalone

```bash
cd backend
cp .env.example .env        # first time only
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # first time only
python manage.py runserver
```

Settings are split under `config/settings/`: `base.py` (shared) and `development.py`
(`DEBUG=True`, browsable API, local file storage). `manage.py` defaults
`DJANGO_SETTINGS_MODULE` to `config.settings.development`. Config values (DB creds, secret key,
`USE_S3`, CORS origins, etc.) are read from `backend/.env` via `python-decouple` — see
`backend/.env.example` for the full list.

After changing any `models.py`, generate a migration:

```bash
python manage.py makemigrations <app_name>
```

API docs (Swagger UI, drf-spectacular): `http://localhost:8000/api/docs/`.

Backend tests (Postgres required — Django creates a throwaway `test_<DB_NAME>` database):

```bash
docker compose exec backend python manage.py test --settings=config.settings.test
# single module: ... test apps.incidents.tests.test_anonymous_reporting --settings=config.settings.test
```

Tests live in `apps/<app>/tests/`; shared fixtures (two-tenant orgs/users, `client_for`) are in
`apps/core/testing.py`. Every new tenant-owned resource should be added to
`apps/core/tests/test_tenant_isolation.py`.

### Frontend, run standalone

```bash
cd frontend
npm install
npm run dev         # Vite dev server on :5173
npm run build        # tsc typecheck + production build
npm run typecheck    # tsc --noEmit only
npm run lint         # eslint src (max-warnings 0)
```

There is no test runner configured in `frontend/package.json` and no `*.test.*`/`*.spec.*` files
exist yet. With Docker, `node_modules` lives only in the container: run checks with
`docker compose exec frontend npm run typecheck` / `npm run lint`.

### GPS remodel

The app is being remodelled into GPS OHS Management in milestones; read
`docs/gps-remodel/` (assessment, milestone records) before changing workflows. Visual reference is
`reference/gps-design/` — the effective theme is the prototype's **blue** accent override, not the
shared stylesheet's gold. Tokens live in `frontend/src/theme/tokens.js` (single source for Tailwind
and the `--color-*`/`--gradient-*` CSS variables); new code uses `accent-*`, `neutral-*`, `canvas`,
`paper`, `ink`, `divider`. The `slate/gray/stone/primary` names are a legacy bridge for old pages.
Shell navigation is `frontend/src/components/layout/navigation.ts`: `NAV_GROUPS` groups modules by
the work (Report & respond, Plan, Support, Check & improve — PDCA order, ISO clauses as a hint); new
modules join a group. Keep each item's `capability` in sync with the `<RequireCapability>` guards in
`router.tsx`, and list only routes that exist. The ISO reference page derives its module links from
the same list (`moduleStatus`).

## Architecture

### Two codebases, one API contract

`backend/` is a Django project (`config/`) with one Django app per OHS-MS domain under
`backend/apps/`: `core` (Organization/Site/Department), `accounts` (User, roles, notifications),
`incidents`, `investigations`, `corrective_actions`, `context` (ISO clauses 4.1/4.2 register),
`risk_assessments`, `audits`, `legal`, `objectives`, `dashboard`, `observations` (potential
incidents, issues, PI targets and league), `documents` (controlled documents, external documents,
change requests, records retention — GPS-HSP-750), `monthly_reports` (monthly OHS report, inputs,
approved snapshots and PDFs), `training` (employees, competencies, matrix, plan, task authorization — GPS-HSP-720). All API routes are mounted under
`/api/v1/` in `config/urls.py`, each app owning its own `urls.py` included there.

`frontend/` mirrors this with a feature-folder layout: `src/features/<domain>/{api,hooks,pages,types,components}`.
Route wiring lives in one place, `src/router.tsx`. Path alias `@/` → `frontend/src/` (configured in
both `vite.config.ts` and `tsconfig.json`).

### Multi-tenancy

Every tenant-owned model carries an `organization` FK. Views scope querysets to
`request.user.organization` in `get_queryset()` — there is no shared cross-tenant data access.
`User.organization` is nullable only for `super_admin`, who spans all tenants. When adding a new
model/viewset, follow this pattern (see `apps/incidents/views.py` `IncidentViewSet.get_queryset`
for a worked example, including row-level narrowing for the `employee` role).

Soft deletes are used instead of hard deletes on tenant data (`is_deleted` / `deleted_at` /
`deleted_by` fields, filtered out in querysets, set via a service method rather than `.delete()`).

### Capability-based access, mirrored on both sides

Permissions are capabilities, separate from job roles (`backend/apps/accounts/capabilities.py`).
A member's effective capabilities = their access profile's defaults (HSE Manager, Staff,
Management Observer) + explicit, revocable `CapabilityGrant` rows; `ohs.manage` implies the
viewing/working capabilities. `super_admin` (legacy `User.role`) holds everything across tenants.
`User.role` is kept in step for rollback but must not drive new checks. Job roles
(`JobRole`/`JobRoleAssignment`) are effective-dated and grant nothing.

- **Backend**: `user.has_capability(...)`; shared DRF classes in `apps/core/permissions.py`
  (`requires(read=..., write=...)`, `HasCapability.of(...)`); per-app classes for row-level rules
  (e.g. `apps/incidents/permissions.py`); status machines use `TRANSITION_REQUIRED_CAPABILITY`.
  Members without `records.view_all` see only their own records (narrowed in `get_queryset`).
- **Frontend**: `frontend/src/lib/permissions.ts` (`CAPABILITIES`, `hasCapability`, `can.*`) and
  `<RequireCapability>` route guards in `router.tsx`; `/auth/me/` returns `capabilities`.

Add a capability in both files, and cover it in `apps/core/tests/test_permission_matrix.py`.

Write serializers with related fields use `TenantScopedSerializerMixin`
(`apps/core/serializers.py`) and must receive `context={'request': request}`; models without a
direct `organization` FK declare `TENANT_LOOKUP`.

### Business logic lives in `services.py`, not views or serializers

Each app with real workflow logic has a `services.py` (e.g. `CorrectiveActionService`,
`IncidentService`, `InvestigationService`). Views only orchestrate HTTP concerns (parse request,
call service, map exceptions → status codes); serializers only validate/shape data. Services:

- Wrap multi-step writes in `@transaction.atomic`.
- Raise typed exceptions (subclasses of a per-app `*ServiceError`) that views catch and translate
  to 4xx responses — see the `try/except InvalidStatusTransitionError` pattern in
  `apps/incidents/views.py`.
- Enforce state machines defined declaratively in each app's `constants.py`
  (`VALID_STATUS_TRANSITIONS`, `TRANSITION_REQUIRED_CAPABILITY` — see `apps/corrective_actions/constants.py`;
  the action tracker lifecycle is documented in `docs/gps-remodel/03-milestone-2.md`).
- Write an audit trail row (a `*StatusHistory` model) on every status transition.
- Cascade across apps by importing sibling services directly, e.g.
  `corrective_actions/services.py` calls `InvestigationService.actions_closed(...)` when
  closing the last open CA on an investigation (it notifies; investigations never auto-close —
  closing needs a `closure_review`). When wiring new cross-app effects, follow this
  same direct-service-call convention rather than signals, unless the effect is fire-and-forget
  (those use Django `signals.py`, present in `incidents`, `investigations`, `corrective_actions`).

### Auth

JWT via `djangorestframework-simplejwt`. Access/refresh tokens are stored in `localStorage` on the
frontend. `frontend/src/lib/axios.ts` attaches the bearer token to every request and, on a 401 from
a non-auth endpoint, clears tokens and dispatches a `auth:token-expired` `window` event;
`AuthContext` (`frontend/src/contexts/AuthContext.tsx`) listens for that event to update React
state and let `RequireAuth` redirect to `/login`. The current-user profile is fetched from
`/api/v1/auth/me/` (`apps/accounts/views.py: MeView`).

Access is by invitation only (`apps/accounts/invites.py`): an invite creates the user with an unusable password and emails
a one-time set-password link (Django reset token, `PASSWORD_RESET_TIMEOUT`, `FRONTEND_URL`); the public
`auth/set-password/<uid>/<token>/` and `auth/forgot-password/` views never reveal whether an email has an account. Never show
or email a password. Dev sends email to the console (backend log).

### Public/anonymous surface

`apps/incidents/public_urls.py` + `public_views.py` expose an unauthenticated incident-reporting
endpoint, routed by org slug at `/report/:orgSlug` on the frontend
(`frontend/src/pages/AnonymousReportPage.tsx`). Keep this path free of `IsAuthenticated` and of any
tenant-scoping assumptions that rely on `request.user`. It only works for organizations with
`Organization.anonymous_reporting_enabled` (default off; GPS has it off) — otherwise it returns the
same 404 as an unknown slug. Reviewing submissions (`/anonymous-reports/`) requires HSE Manager+.

### Potential incidents and poor connectivity

PI submissions and photo uploads are idempotent: the client sends `client_submission_id` /
`client_upload_id` (unique per reporter / per report) and a retry returns the original. The
frontend outbox (`frontend/src/features/observations/outbox.ts`, IndexedDB) holds reports until
the server confirms them; never show "Submitted" before that. The PI pages are imported eagerly
in `router.tsx` (everything else is `lazy`) so reporting works after the connection drops. Credit
counts accepted reports in their submission month; targets are effective-dated per job role.
See `docs/gps-remodel/04-milestone-3.md`.

### Documented information (GPS-HSP-750)

`apps/documents`: one `Document` (permanent ID, never reused; ID/title/type locked after first
release) with many `DocumentRevision`s. Stored status is draft/approved/released/cancelled;
scheduled/current/superseded/expired/withdrawn are derived from dates by
`services.revision_states()` — never store them. Approval is recorded by HSE with evidence (author
can't be sole reviewer and approver; a non-default approver needs a delegation reference). Files are
served only through API views that check access (`can_read_revision_file`): members get the current
revision's PDF; drafts, superseded files, sources and evidence are for `documents.maintain`. The
frontend fetches files as blobs (`documentsApi.file`). See `docs/gps-remodel/05-milestone-4.md`.

Documents can also be written in the app (M15): `DocumentRevision.content` holds sections → blocks (`content.py`,
`**bold**` markup), editable only while draft. `pdf.py` (ReportLab, Carlito font shipped under `fonts/`) prints the GPS
layout: cover, revision history (`RevisionHistoryEntry` rows from Word, then released revisions) and the Prepared /
Reviewed / Approved footer, all filled from the revision record, never from the text. The controlled PDF is produced
by `record_approval` and then fixed; previews of drafts carry a DRAFT mark. `docx_import.py` reads GPS Word files; import
records approval and release (HSE Manager). See `docs/gps-remodel/17-milestone-15.md`.

Approved documents whose Word file is gone are imported from their PDF (M16, `pdf_import.py`, pdfplumber; same result
shape as the Word reader, the PDF kept as evidence). SOPs and work instructions (`SOP_LAYOUT_CATEGORIES`) print the SOP
layout: Contents page, numbered sub-sections, ID in the footer band; sections may be appendices (`"appendix": true`,
unnumbered). The MD may approve any document without a delegation (`_may_approve`). The register's SOP department comes
from the ID code (OPS/HSE/FIN). See `docs/gps-remodel/18-milestone-16.md`.

### Monthly reports

`apps/monthly_reports`: figures are computed by `services.compute()` from the records — never typed
into the report; a missing monthly input is `None` ("not entered"), never 0. Approval freezes a
`ReportSnapshot` (JSON + PDF via the Celery task `render_snapshot_pdf`, ReportLab) and is never
edited; corrections bump `revision_number`. Report viewers see snapshots only. Tests run Celery eagerly;
wrap approvals in `captureOnCommitCallbacks(execute=True)` to get the PDF. After changing task code,
restart the `celery` container. See `docs/gps-remodel/07-milestone-5.md`.

### Competence and training (GPS-HSP-720)

`apps/training` (HSP-720 Rev 01): the app is the record; GPS-HRF-720-004 is exported from it (`workbook.py`, export
only — the M17 import was used once to load the workbook). People are `Employee` rows (permanent E-numbers shown only on
the employee page; a login is invited or an existing one linked); records, applicability and attendance hang off the
employee. Codes: Closed = verified, Gap = unmet (supervised stays a Gap), N/A needs a reason, blank = not assessed; role
levels M/C/A, C applies only once assigned, and any competency can be assigned to one employee beyond their role.
Training evidence and competence assessment are separate — attendance never verifies competence. Matrix cells, gaps and
attention are computed by `services.evaluate()`/`gaps()`, never stored. TR codes stay stored (export, ordering) but are not
shown. Task authorization (`TaskAuthorization`, §8) is a short record against a competency: "Authorized" needs that
competence verified and in date plus a review date; supervised/restricted need the limits; status by
`authorization_status()`, never stored; a decision is superseded, never edited. Delete removes a competency, employee or
unheld session only when nothing was recorded against it, otherwise retires it. Every record change writes a
`CompetenceEvent`. See `docs/gps-remodel/08-milestone-6.md`, `19-milestone-17.md` and `20-milestone-18.md`.

### Context, interested parties, risks and opportunities (GPS-HSP-400, HSP-610)

`apps/context`: three registers mirroring the GPS workbooks (410 issues, 420 parties, 610 risks &
opportunities). Refs are permanent (issues INT-/EXT-, parties IP-I-/IP-E-, risk entries take their
source's ref). Bands come from the per-organization 5×5 `MatrixCell` table, never stored on entries.
Each register's document control (cover page: number, revision, approval) is a `RegisterControl`, read from the cover on import
(`control.py`; an older revision never replaces a newer one). Excel import (`importer.py`) finds headers by name and previews as a rolled-back dry run; only columns
present change and nothing is deleted. Export (`exporter.py`) writes the GPS layout and round-trips.
Every change writes a `ContextEvent`. See `docs/gps-remodel/10-milestone-8.md` and `14-milestone-12.md`.

### HIRA (GPS-HSP-612)

`apps/risk_assessments`: activity tabs (`HazardAssessment`, code A–G) and assessments (rows) under permanent master IDs
(GPS-HIRA-001…; the approved register GPS-HSF-612-001 replaced the Rev02 HO-/PW-/FW- IDs, kept as `previous_ref`, with
their history, verification and actions). The importer matches on master ID and carries a Rev02 entry over to its
master ID. Uses the context app's matrix, `ContextEvent` history, document control (`register='hira'`) and import/export
flow. Missing scores are "not scored", never 0; a High residual can't be accepted; residual ratings are indicative until
controls are verified. `ValidationAction` mirrors the workbook's VALIDATION ACTIONS sheet (done needs fresh evidence).
Frontend `features/hira` reuses the context `RegisterTable`, `DocumentControl` and entry layout. See
`docs/gps-remodel/11-milestone-9.md` and `15-milestone-13.md`.

### Legal and other requirements (GPS-HSP-613)

`apps/legal`: sources (LAW01…), requirements (legal GPS-LR-…, other OR-…), evaluations (CE-…, never edited; the
requirement shows the latest), renewals (status by the workbook's formula, never stored), applicability decisions
and quarterly / six-monthly reviews. Compliance only by evaluation with evidence; a label imported without date and
evidence is not carried forward. Workbook actions become tracked actions once (`CorrectiveAction.source_reference`).
Uses the context import/export flow (`register='legal'`) and `ContextEvent`. `ai.py` (Anthropic SDK, model from
`LEGAL_AI_MODEL`, off unless `ANTHROPIC_API_KEY`; runs in Celery, the page polls): answers cite register IDs;
proposed updates are accepted one by one through the services and can never set compliance or validated
applicability. See `docs/gps-remodel/12-milestone-10.md`.

### Objectives, targets and programmes (GPS-HSF-620)

`apps/objectives`: one `ObjectiveYear` per year (proposed → approved → closed, then read-only) with objectives,
indicators, figures, programme steps and quarterly 0–3 scores. Two workbook layouts: `record` (2026) and `register`
(2027 on). Assessments are computed by `services.assess()`, weighted scores by `weighted_score()`, never stored; a
missing figure is never 0. After approval, plan changes need a `reason`. `Indicator.source='pi_accepted'` takes its
figure from the PI tracker (accepted only, capped per member) for HSE to confirm. Uses the context import/export flow
(`register='objectives'`) and `ContextEvent`. See `docs/gps-remodel/13-milestone-11.md`.

### Register pages (frontend)

Context, HIRA, legal and objectives share one pattern: a header with Import / export and Add, tabs with counts, one status
line, a short toolbar, the workbook's columns only, phone cards. Filters that arrive from links show as removable chips. New
registers use `RegisterTabs`/`RegisterToolbar` (`features/context/components/RegisterPage.tsx`) and `EntryLayout` for entry
pages. See `docs/gps-remodel/16-milestone-14.md`.

### Overview

`apps/dashboard/services.py`: the attention queue (each row counted from its source module, shown only
to members who can act on it, linked to that module's list pre-filtered) and "at a glance", taken from
the monthly report's `compute()` so the two never disagree. A new workflow queue joins `attention()`;
list pages read their filters from the URL (`?status=`, `?overdue=1`, …). Axios sends arrays as
repeated keys (`status=a&status=b`) for django-filter. See `docs/gps-remodel/09-milestone-7.md`.

### Errors

All DRF error responses are normalized by `apps/core/exceptions.py: custom_exception_handler`
(registered as `REST_FRAMEWORK['EXCEPTION_HANDLER']`) to `{"detail": "...", ...}`. Unhandled
exceptions are logged and turned into a generic 500 rather than leaking a traceback.

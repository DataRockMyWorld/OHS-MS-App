# Milestone 1 — foundation

Branch `gps/m1-foundation`. Scope: fix verified startup blockers; add regression tests for
tenant isolation, record visibility and the workflows changed here; establish the GPS theme and
application shell; keep every existing route working. The assessment is in
`01-repository-assessment.md`.

## What changed

### Startup and tooling
| File | Change |
|---|---|
| `backend/config/celery.py`, `backend/config/__init__.py` | Celery app (`celery -A config.celery`). The worker now starts and reports `ready`. |
| `backend/config/settings/test.py` | Test settings: same Postgres server (Django creates `test_<db>`), MD5 hasher, temp media/static, eager Celery. |
| `frontend/eslint.config.js` | ESLint 9 flat config using only plugins already in `devDependencies`. `npm run lint` runs again. |
| `frontend/src/vite-env.d.ts` | Vite client types (asset imports). |
| `useInvestigationReport.ts`, `InvestigationReportDocument.tsx` | Lint fix that exposed a real type mismatch: report CAs are list rows (`CAListItem`), not detail records. The report only reads list fields; behaviour is unchanged. |

### Backend behaviour (all covered by tests)
| File | Change |
|---|---|
| `apps/core/models.py` + `core/migrations/0002_…` | `Organization.anonymous_reporting_enabled`, default `False`. |
| `apps/core/admin.py` | Organization, Site and Department in Django admin, so the flag can be switched per organization. |
| `apps/incidents/public_views.py` | Public GET (availability) and POST return 404 unless the flag is on. Disabled and unknown slugs return the same 404. Review endpoints now need HSE Manager+. |
| `apps/incidents/models.py`, `apps/investigations/models.py`, `apps/risk_assessments/models.py` + migrations `incidents/0003`, `investigations/0002`, `risk_assessments/0002` | Reference numbers are unique per organization instead of globally. Before this, a second tenant could not create its first incident, investigation or HIRA. |
| `apps/incidents/serializers.py` | Incident **update** now rejects another tenant's site/department, as create already did (shared mixin). |
| `apps/accounts/serializers.py`, `apps/accounts/views.py` | Only a super admin can grant `super_admin`. Team update rejects another tenant's department. |

### Frontend theme and shell
| File | Change |
|---|---|
| `src/theme/tokens.js` | The effective prototype tokens (blue accent override, not the stylesheet's gold) as exact hex, plus gradients, fonts, radii and shadows. Single source for Tailwind and CSS variables. |
| `tailwind.config.js` | GPS tokens as utilities (`accent-*`, `neutral-*`, `canvas`, `surface`, `ink`, `paper`, `divider`, `bg-gps-*`), emitted as `--color-*`/`--gradient-*` on `:root`. A legacy bridge re-points `slate/gray/stone/zinc` and `primary` at the GPS palette so existing pages re-theme without rewrites. Radii and shadows follow the design system. |
| `index.html`, `src/index.css` | Cormorant Garamond + Lora (400/600, matching the export), base type, focus ring, selection, `.card`, `.kicker`, `.link`. |
| `components/layout/{AppShell,Sidebar,BrandMark,navigation}.tsx/ts` | Desktop: 232px gradient sidebar with logo halo, prototype nav rows, header gradient with section title. Phone/tablet (<1024px): top bar, bottom tabs (Home, Report, Actions, More), drawer with the full menu. Nav entries mirror the `RequireRole` guards. Only existing routes are listed. |
| `src/assets/gps-logo.jpg` | The logo cropped exactly as the prototype frames it; 44 KB instead of the 1.1 MB source. |
| `components/ui/*` | Buttons outlined (primary/secondary/ghost/danger), hairline white panels, tag-style badges, kicker section labels, 2px accent tab underline, design-system dialog, form labels/focus. |
| `features/auth/pages/LoginPage.tsx` | GPS branding on the sidebar gradient. Marketing claims removed. |
| `pages/AnonymousReportPage.tsx` | Checks availability first and shows an "unavailable" state. Only incident types the backend accepts. No false "your team has been notified". |

Not carried over from the prototype: persona switcher, sample names and figures, nav badges, the
month switcher and "Live figures" tag, no-op buttons, the simulated offline timer and mock WhatsApp.

## Checks run

| Check | Result |
|---|---|
| `docker compose exec backend python manage.py test --settings=config.settings.test` | **38 tests, OK** |
| Mutation check: the 4 changed backend files stashed, suite re-run | 12 failures, which shows the tests detect each fix; files restored |
| `manage.py check`, `makemigrations --check` | No issues, no drift |
| `docker compose exec frontend npm run typecheck` | Pass |
| `docker compose exec frontend npm run lint` | Pass (0 warnings) |
| `vite build` | Pass (bundle still 2.96 MB — see limitations) |
| Headless browser: login + all 24 static routes inside the new shell | All render, no console errors |
| Side-by-side with the prototype rendered headlessly (1440px desktop, 390px phone) | Sidebar gradient, logo framing, nav rhythm (35px), header, type and colours match |

Test files: `apps/core/tests/test_tenant_isolation.py` (12 resources × list/detail/guessed-ID,
write attempts, dashboard counts, related-object validation, per-tenant references),
`apps/incidents/tests/test_visibility.py`, `apps/incidents/tests/test_anonymous_reporting.py`,
`apps/accounts/tests/test_role_grants.py`, `apps/corrective_actions/tests/test_workflow.py`.

## Database changes, data migration and rollback

All four migrations are schema-only: **no rows are rewritten**, so IDs, relationships,
attachments and history are untouched.

| Migration | Forward | Backward | Rollback risk |
|---|---|---|---|
| `core.0002` | Add boolean column, default False | Drop column | None. All organizations lose public reporting (already the default). |
| `incidents.0003`, `investigations.0002`, `risk_assessments.0002` | Drop global `UNIQUE(reference_number)`; keep a plain index; add `UNIQUE(organization_id, reference_number)` | Drop the composite constraint; re-add global unique | **Fails if two organizations by then share a reference** (e.g. both have `INC-2026-0001`). Rolling back after a second tenant exists needs renumbering first. |

Applied to the local dev database only. **Before applying to any live database:**
1. Take a backup: `pg_dump -Fc`.
2. Check existing duplicates (expected: none, because the old constraint prevented them):
   `SELECT organization_id, reference_number, count(*) FROM incidents_incident GROUP BY 1,2 HAVING count(*) > 1;`
   Run the same query for `investigations_investigation` and `risk_assessments_assessment`.
3. Run `manage.py migrate`. Each migration is transactional on Postgres.
4. **Behaviour change to announce:** anonymous reporting turns off for every existing organization. Re-enable it in Django admin wherever it's wanted.
5. To roll back, only while a single organization holds data (otherwise restore the backup), run one app per command:
   `manage.py migrate incidents 0002`, `manage.py migrate investigations 0001`,
   `manage.py migrate risk_assessments 0001`, `manage.py migrate core 0001`.

## Known limitations
- **Existing pages are re-themed, not redesigned.** They pick up the palette, type, radii and outlined buttons through the token bridge. Page-specific styles remain: the colourful dashboard KPI tiles, pill-style filled tabs on Planning, red/green/amber status hues, 32px side padding on phones. On list pages the page `<h1>` repeats the shell header title.
- The bundled logo is GPS's. When a second tenant is onboarded, branding should come from `Organization.logo`.
- Fonts load from Google Fonts, as in the export. Self-hosting is better for poor connectivity.
- In dev builds, the React Query devtools button covers the "More" tab on phones (production builds don't render it).
- `StandardPage` nests a `<main>` inside the shell's `<main>` (pre-existing).
- Frontend has no test runner yet. Nav role-gating mirrors `RequireRole`, but it's verified only by typecheck and manual/headless rendering.
- Not fixed here (scheduled in M2): backend role enforcement on the register modules, related-field validation in register serializers, CA visibility for staff, investigation auto-close, duplicate CA notifications, missing `config/settings/production.py`.
- Headless Chromium (Playwright) was installed under `~/Library/Caches/ms-playwright` for the screenshots; delete it if it isn't wanted.

## Next milestone (M2) — permissions and the shared action tracker
1. **Capability-based permissions:** add membership, job role (effective-dated) and capability grants (HSE Manager, Staff, Management Observer + explicit extras), with a reversible mapping from `role`. Enforce them in a shared DRF permission class on **every** module, including context, legal, HIRA, audits, objectives, reports and dashboard. Mirror them in `lib/permissions.ts` and the nav.
2. **Tenant validation sweep:** a reusable related-field validator for all write serializers, plus tests per field.
3. **Shared action tracker:** internal/external responsibility; GPS follow-up owner; external notification records; technician site verification → HSE closure; completion, HSE verification and effectiveness as separate steps, with an N/A policy; validated source links; staff see only assigned actions; no auto-close of investigations without the investigation review; fix duplicate notifications; audit-finding CAs go through the service. Update `test_workflow.py` from "pinned current behaviour" to the new rules.
4. Production settings module, upload throttling and private media before any deployment.

Tests for M2: a permission matrix per capability × endpoint (read/write/delete); cross-tenant FK rejection per register field; external notification cannot close; technician verification then HSE closure; completion ≠ effectiveness; investigation stays open until reviewed; one notification per assignment.

# Milestone 2 — permissions and the shared action tracker

Branch `gps/m2-permissions-actions` (from `gps/m1-foundation`). Two commits: M2a (capability
permissions, tenant validation sweep) and M2b (shared action tracker, investigation closure,
notifications, production settings).

## 1. Permissions: access profiles + explicit grants, separate from job roles

**Model** (`apps/accounts/capabilities.py`, the single backend vocabulary; mirrored in
`frontend/src/lib/permissions.ts`):

| Capability | Meaning |
|---|---|
| `incidents.report` | Report incidents (later: PIs) |
| `records.view_all` | See all incidents, investigations and actions (otherwise: own / assigned only) |
| `investigations.contribute` | Open investigations; work on those you lead or are on the team of |
| `actions.raise` | Raise corrective actions |
| `registers.view` | Read context, interested parties, R&O, objectives, HIRA, legal, audits |
| `dashboard.view` / `reports.view` | Organization dashboard / reports |
| `team.view` | Team directory with contact details |
| `ohs.manage` | HSE Manager: write every register, triage, verify, review, close. Implies all of the above except `org.administer` |
| `org.administer` | Invite/edit members, grant access, job roles |

| Access profile | Defaults |
|---|---|
| HSE Manager | `ohs.manage` |
| Staff | `incidents.report` (sees own records and assigned actions) |
| Management Observer | `incidents.report`, `dashboard.view`, `reports.view` |

Anything else is an explicit `CapabilityGrant` (who granted it, when; revoking keeps the row).
`super_admin` (legacy role) holds every capability across tenants.

**Job roles** (`JobRole`, `JobRoleAssignment`) are effective-dated and grant nothing.
`AccessService.job_role_on(user, date)` is ready for the PI-target milestone.
"Membership" stays `User.organization` (one organization per user) until the
invite/phone-identity milestone.

**Enforcement:** `apps/core/permissions.py` (`requires(read=…, write=…)`, `HasCapability.of(…)`)
on context, legal, HIRA, audits, objectives, dashboard, reports and team. Incidents,
investigations and actions were rewritten on capabilities, and the status machines now use
`TRANSITION_REQUIRED_CAPABILITY`. Org-wide `/stats/` endpoints need `records.view_all`.

**Frontend:** `/auth/me/` returns `access_profile`, `capabilities`, `job_role`.
`<RequireCapability>` replaces `<RequireRole>`, and the nav uses the same capabilities. The
Team page edits the profile, extra permissions and job role. Members without
`dashboard.view` get a "My work" home: assigned actions and their own reports.

### Legacy role mapping (migration `accounts.0004`, reversible)

| Legacy role | Profile | Explicit grants |
|---|---|---|
| super_admin, org_admin | HSE Manager | `org.administer` |
| hse_manager | HSE Manager | — |
| supervisor | Staff | records.view_all, investigations.contribute, actions.raise, registers.view, dashboard.view, reports.view, team.view |
| auditor | Management Observer | records.view_all, registers.view |
| employee | Staff | — |

`User.role` is kept and updated in step (`legacy_role_for`), so reverting the code leaves
sensible access. Accounts created with only a `role` (createsuperuser, older clients) are
mapped by a post-save signal. The team API still accepts `role` and maps it the same way.

**Deliberate access changes — announce these before deploying:**
- **Auditors** can now submit reports (GPS: observers submit PIs).
- **Employees (Staff)** no longer see:
  - the organization dashboard (they get "My work" instead);
  - objectives;
  - organization-wide stats;
  - the team directory;
  - other people's actions: the list shows only actions assigned to them, raised by them or followed up by them.
- **Supervisors** keep their access, with two exceptions:
  - they can edit their own incidents only while the incident is a draft (previously also while "reported");
  - KPI measurements are logged by HSE only.
  - The incident triage controls they saw before always returned 403; they are now hidden.
- **Investigation leads and team members** without `records.view_all` can now see the investigations they work on.

## 2. Tenant validation sweep

`TenantScopedSerializerMixin` (`apps/core/serializers.py`) narrows every writable related field
to the member's organization. Another tenant's ID gets the same "does not exist" error as an
unknown ID. Models without a direct `organization` declare `TENANT_LOOKUP`
(`AuditFinding`, `LegalComplianceReview`). The mixin **fails closed**: an unscoped model raises
`ImproperlyConfigured`.

Applied to context, R&O, legal, HIRA (+ hazards), audits, KPI measurements, team, incidents,
investigations and actions.

Correction to the assessment (§6.2): the objective `owner_id` / `risk_or_opportunity_id` fields
are read-only in the serializer, so they were never writable cross-tenant. The real bug is that
they cannot be set at all. Left for the objectives milestone.

## 3. Shared action tracker

Lifecycle: `open → in_progress → implemented (completed) → verified (HSE) → closed`, plus
`reopened`. Every step is an explicit transition with a history row. Editing never moves the
status: CA auto-advance was removed.

- **Completion ≠ verification ≠ effectiveness.**
  - The assignee, creator or follow-up owner marks the action complete; this needs a description of the work.
  - HSE then verifies it (`completed_by/at`, `verified_by/at`, `verification_notes`).
  - The effectiveness review comes after verification. It never closes the action on its own: "fully effective" lets HSE close; partial or not effective sends it back to In Progress and clears the completion and verification.
  - Closing needs a fully-effective review recorded **since the latest verification**, or `effectiveness_requirement = not_applicable` with a reason.
- **External actions** (`responsibility = external`) need an external party and a GPS follow-up owner.
  - `ExternalNotification` records are evidence only: they never change the status.
  - A `SiteVerification` with outcome "corrected", recorded by the follow-up owner or HSE, completes the action. Direct completion is refused.
  - HSE verification requires the latest visit to be "corrected".
- **Source links are validated** (`SOURCE_LINK_FIELDS`): the link required by the source type must be present, and no others. New links: audit finding, HIRA, legal compliance evaluation, objective. Issues, meetings, drills and training get theirs when those modules exist.
- **Audit-finding actions** go through `CorrectiveActionService.create_ca`, so they get a history row and a link.
- **Visibility:** staff see actions assigned to them, raised by them or followed up by them.
- **Notifications:** one per assignment, on create or when the assignee or follow-up owner actually changes. The cause of the duplicates was that every full `save()` re-notified. The same fix applies to investigation leads.

**Investigations no longer auto-close.**
- Closing the last action notifies the lead investigator instead.
- Closing an investigation needs a `closure_review` (HSE only) and no open linked actions.
- Reopening clears the review and keeps the old text in the history comment.
- Investigation auto-advance now runs as the editing user and never bypasses capability checks.

**UI:**
- Action detail has a progress card with next-step buttons. The backend computes `allowed_transitions` per user.
- External actions get an "External" tab for notifications and site visits.
- The raise form gains assignee, responsibility, external party, follow-up owner and effectiveness decision fields.
- Investigation detail has a closure-review card.
- The shared `Modal` now has `role="dialog"`, `aria-modal`, a labelled title and scrolls on small screens.

## 4. Deployment readiness

- `config/settings/production.py` (`config/wsgi.py` already defaulted to it; it didn't exist). It refuses to start without:
  - a real `SECRET_KEY`;
  - explicit `ALLOWED_HOSTS`;
  - `USE_S3=True` (private bucket, 5-minute signed URLs).

  It also enables secure cookies, HTTPS redirect behind a proxy, a conservative HSTS (3600 s) and the Redis cache for throttles.
- **Throttles:**
  - public report submissions: `10/hour` per IP (the availability check is free);
  - incident uploads: `120/hour` per user. Both rates can be set with `THROTTLE_*` env vars.
- **Bug fixed:** incident attachment uploads always failed (HTTP 500). The org/incident upload path is about 120 characters against the default 100-character limit. `max_length` is now 255 (`incidents.0004`).

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **102 tests, OK** (38 at M1) |
| Mutation check (7 rules broken one at a time, suite re-run) | Every mutation caught: external completion guard 1, effectiveness before closure 2, investigation closure review 1, one notification per assignment 1, tenant-scoped related fields 26, capability permission 34, staff action visibility 2 failing tests. The external guard was initially masked; its test was tightened. |
| `manage.py check`, `makemigrations --check` | Clean |
| `npm run typecheck`, `npm run lint`, `vite build` | Pass |
| Headless browser: every route as HSE Manager, Staff, Management Observer | Nav and guards match; no console errors |
| Headless browser: internal action raise → start → complete (staff) → verify → review → close (HSE); external action notify → site visit (staff follow-up owner) → verify (HSE) | Each step lands in the expected status; staff never see HSE buttons; no page errors |

New tests: `accounts/tests/test_capabilities.py`, `core/tests/test_permission_matrix.py`,
`core/tests/test_related_fields.py`, `core/tests/test_deployment.py`; `corrective_actions/tests/test_workflow.py`
rewritten from "pinned M1 behaviour" to the GPS rules.

## Database changes, data migration and rollback

| Migration | Kind | Notes |
|---|---|---|
| `accounts.0003` | Schema, additive | `access_profile`, `CapabilityGrant`, `JobRole`, `JobRoleAssignment` |
| `accounts.0004` | Data | Maps every user's role (table above). Reverse deletes only the grants it created (tagged by note) and clears the profile. |
| `corrective_actions.0002` | Schema, additive | Responsibility, follow-up owner, completion/verification, effectiveness requirement, four source links, `ExternalNotification`, `SiteVerification`. No status value is renamed: `implemented` keeps its stored value. |
| `corrective_actions.0003` | Data | Backfills `source_audit_finding` from the existing `AuditFinding.corrective_action` link. Reverse clears the new field only. |
| `investigations.0003` | Schema, additive | `closure_review` |
| `incidents.0004` | Alter | Attachment path `max_length` 100 → 255 |

No IDs, relationships, attachments or history rows are rewritten. Applied to the local dev
database only.

**Effect on live data (announce before applying):**
- Actions currently `implemented` (old meaning: "awaiting review") now need **HSE verification** before the effectiveness review.
- Open investigations need a closure review before they can close.
- Access changes as listed in §1.

**Before applying to a live database:**
1. Back up: `pg_dump -Fc`.
2. `manage.py migrate`. Each migration is transactional on Postgres.
3. Review the mapped access on the Team page. In particular, decide whether employees should get any extra permissions.

**To roll back** (after restoring code from `gps/m1-foundation`):
1. Before reversing, set any action in the new `verified` status back to `implemented`. The old code doesn't know `verified`: `UPDATE corrective_actions_correctiveaction SET status='implemented' WHERE status='verified';`
2. Then run:
   - `migrate corrective_actions 0001`
   - `migrate investigations 0002`
   - `migrate incidents 0003`
   - `migrate accounts 0002`

   This **drops** external notification and site-verification records, closure reviews, job roles and grants. Export them first if they matter (restoring the backup is simpler).
3. Shrinking the attachment path back to 100 characters is safe only while no stored path is longer. None could exist, because uploads failed.

## Known limitations

- **Membership** is still `User.organization`. Multi-organization membership and invite-only phone onboarding are the auth milestone.
- **Job roles** have no seed data: create Technician, Management and Administration per organization in Django admin or with `POST /job-roles/`. PI targets that use them come with the PI milestone.
- **Source pickers:** actions can be linked to HIRA, legal evaluations and objectives via `?risk_assessment=`, `?legal_review=` or `?objective=` on the raise form, but those pages don't have a "Raise action" button yet. Audit findings use their own button.
- **Investigation auto-advance** still moves status on field presence (now as the editing user, with capability checks). Replacing it with explicit steps belongs with the investigation remodel.
- **Investigation report PDFs** still include only the first 25 actions and are generated in the browser.
- **Notifications:** the investigation "all actions closed" notice goes to the lead investigator only. There is no outbox or WhatsApp yet.
- **Signed URLs:** the 5-minute lifetime assumes pages re-fetch file URLs. Long-open pages may show expired links until refreshed.
- **Local dev data:** the local dev database now has synthetic staff and observer accounts (`staff@ohsms.local`, `observer@ohsms.local`, password `Dev@12345`), three job roles, and the synthetic actions and investigation created by the browser checks.

## Next milestone (M3) — proposal

Potential incidents (PI) and issues:
- `apps/observations` with unsafe act / unsafe condition / near miss / quality and photos;
- HSE review states;
- accepted-only credit (accepted duplicates still credited, linked to one shared issue and its actions);
- idempotency keys so network retries never duplicate a submission or credit;
- effective-dated monthly targets per job role (technician 2, management/admin 1) and the company league;
- client draft/pending states for poor connectivity, and code-splitting the 2.9 MB bundle.

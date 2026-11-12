# Milestone 4 — documented information (controlled documents, external documents, records)

Branch `gps/m4-documents` (from `gps/m3-potential-incidents`).

The module follows **GPS-HSP-750 Control of Documented Information** (draft, Rev 0 proposed), ISO 45001 clause 7.5, and the prototype's document screen ("one identity, many revisions").

## What GPS gets

| HSP-750 | In the app |
|---|---|
| §4 Permanent IDs | Each document has a permanent ID. The app suggests one from the §4 pattern once the HSE Manager sets the prefix (for example `GPS`): `GPS-HSP-750` from the clause, `GPS-OPS-SOP01`, `GPS-OPS-WI01`, `GPS-HSE-SOP01`, and forms after their parent (`GPS-HSF-750-01` or `GPS-OPS-SOP01-F01`). IDs are unique per organization and never reused. The ID, title and type are locked once a revision is released. An existing GPS ID can be kept as "formerly …". |
| §4 Rev numbering | Rev 0 is the first approved issue, then +1 per revision. A cancelled draft gives its number back. Only one revision can be in preparation at a time. |
| §3, §5 Review and approval | Approval happens outside the app; the HSE Manager records it with evidence (signed page, approval email or photo). The record holds the technical or process-owner review (named per type), the HSE Manager's OHS review and the approver, each with a date. The type's approval authority applies by default (MD for policies, manual and system procedures; Operations Manager for operational SOPs and WIs; HSE Manager for forms). A different approver needs the delegation or approval-matrix reference recorded. **The author may not be the sole reviewer and approver.** An editorial correction needs a documented delegation. |
| §5 Drafts have no authority | Drafts, approved-but-unreleased revisions and scheduled releases are visible only to document controllers. Staff never see them. |
| §6 Release, master register | The HSE Manager releases with an effective date. The revision is *scheduled* until then, *current* from that date, and *superseded* once a later revision takes effect. Staff keep seeing the current revision until a scheduled one starts. Releasing notifies the audience (all staff, or chosen job roles) and records each person as a recipient. Editorial changes don't notify. |
| §6 Files | The controlled copy is a PDF, checked as a real PDF and fingerprinted (SHA-256). It can't be changed once approval is recorded; returning to draft voids the approval. An optional editable source file is kept for controllers. Files are served only through the API, with access checked each time; they are never linked from storage. The viewer says that printed or downloaded copies are uncontrolled. |
| §6 Superseded copies | Superseded revisions stay in the archive, restricted to document controllers. |
| §6 Offline and printed copies | The HSE Manager authorizes dated controlled copies (holder, location, replacement arrangement). When a newer revision takes effect, copies of the old one are flagged "replace or withdraw" until they are recorded as withdrawn. |
| §6 Distribution | Release notifications are recorded per recipient. Controllers add other distribution (email or link, briefing). |
| §5 Temporary instructions | These need recorded authorization and a validity period. After the period ends they show as *expired*, leave the library, and are flagged until incorporated or withdrawn. |
| §7 Reviews | The review due date is the effective date plus the review period (default 24 months, set per document). A review records the trigger (scheduled, law, ISO, customer, equipment, work method, hazard, incident, audit, organization). A no-change review moves the next review date; "revision required" needs a note. Reviews due within 30 days are flagged. |
| §7 External documents | A separate register view lists external documents: issuer, optional customer station or project, and a link or the file. Each edition records who checked the source and edition, and what changed. External documents are checked, not approved. |
| §5 Change requests (GPS-HSF-750-01) | Any member can ask for a change to a document, or for a new one; HSE Managers are notified. The HSE Manager accepts or declines with a reason. Accepting a change to an existing document starts the next draft from the request. A request for a new document is accepted by registering it. Releasing the revision marks the request implemented. The requester is notified at each step. |
| §8 Records and retention | The retention schedule has no blanket period: each record class has an owner, storage location, retention rule (optionally in months), basis and disposal method. Records (scans of completed forms, permits and similar) can't be changed. A correction adds a file and keeps the original, recording who made it and when. Disposal is allowed only after the retention period and with the owner's authorization recorded. It destroys the files and keeps the entry and fingerprint as the disposal log. |
| §6 Withdrawal | Withdrawing a document cancels drafts and scheduled releases, removes it from the library and notifies the audience. Outstanding copies are then flagged. |
| Audit trail | Every register change writes a history row. |

**Screens:**
- **Documents** (every member): the library. Lists current documents only, with search, type groups and "For my role". Each document shows its PDF, approval details and a "Request a change" button. Works on phones.
- **Master register** and **External documents** (`registers.view` or `documents.maintain`): status, current revision, review due, next revision. Document controllers also get a "Needs attention" list: reviews due, revisions in preparation, copies to replace, change requests to decide, expired temporary instructions, records past retention. The HSE Manager sets the ID prefix and default review period here.
- **Document page:** revision list with states; PDF preview; the revision workflow (draft details and uploads → record approval → release, with the steps Draft → Approval recorded → Scheduled → Current); and the Control panel (reviews, copies, distribution, withdrawal, history).
- **Change requests**, **Records**, **Retention schedule**.

## Permissions

New capability **`documents.maintain`**: maintain the document register and distribution. `ohs.manage` implies it. Grant it to the HSE Officer on the Team page; HSP-750 says the officer "supports register upkeep, issue, distribution… does not independently approve".

| Action | Who |
|---|---|
| Library: current documents and their PDFs; change requests (own) | Every member |
| Whole register, revision history and states (no restricted files) | `registers.view` |
| Register documents, edit drafts, upload files, record reviews, distribution, copy withdrawals; see drafts, superseded files, evidence and history | `documents.maintain` |
| Record approval, release, return to draft, cancel approved or scheduled revisions, withdraw documents, authorize controlled copies, decide change requests, set numbering, maintain the retention schedule, record disposal | `ohs.manage` (HSE Manager) |
| Records (read) | `records.view_all`; filing and correcting: `documents.maintain` |

## Data model (`apps/documents`)

| Model | Notes |
|---|---|
| `DocumentControlSettings` | Per organization: ID prefix, default review period |
| `Document` | Permanent `doc_number` (unique per org), title, type, `legacy_id`, parent (forms), owner, approval authority, review period, master location, retention class, audience (all or job roles), external fields (issuer, link, site, customer or project), withdrawal |
| `DocumentRevision` | Number, edition (external), status (draft, approved, released, cancelled), change type and summary, change request, author, PDF and source file, SHA-256, review and approval record, evidence file, effective date, review due, valid until, release and cancellation details. Constraints: unique live revision number; one revision in preparation. Scheduled, current, superseded, expired and withdrawn are **derived from dates**, so nothing has to run at midnight. |
| `DocumentReview`, `DocumentChangeRequest` (`DCR-YYYY-NNNN`), `ControlledCopy`, `DistributionRecord`, `DocumentHistory` | As above |
| `RecordClass`, `Record` (`REC-YYYY-NNNN`), `RecordFile` | Retention schedule, records, files with SHA-256 and correction links |

Files are stored privately under `organizations/<org>/documents/<doc>/rev-<n>/…` and `organizations/<org>/records/<record>/…`.

Also changed:
- `next_reference` moved from `observations.services` to `apps/core/numbering.py`, shared by PIs, issues, change requests and records.
- `RequireCapability` accepts a list ("any of").
- Documents added to the navigation.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test` | **162 tests, OK** (127 at M3): 34 new document tests; documents, change requests, record classes and records added to the tenant-isolation suite; `documents.maintain` added to the permission matrix |
| Mutation check (14 rule removals) | All caught: staff reading non-current files, author as sole approver, approver outside the authority without a delegation, files editable after approval, superseded treated as current, HSE Officer recording approval, audience ignored, disposal before the retention period ends, drafts in the library, missing evidence, effective date before approval, copies not flagged, review not moving the date, records open to staff |
| `makemigrations --check`, typecheck, lint, build | Clean. The initial bundle is unchanged (473 kB, 149 kB gzip); the document pages load on demand |
| Headless browser, HSE desktop | Set prefix `GPS` → register `GPS-HSP-750` (from the clause, formerly `HSE-PROC-07`) → upload PDF → approval form asks for a delegation when the role differs → approval recorded with evidence → released → Current, review due in 2 years |
| Headless browser, staff phone | Library shows `GPS-HSP-750` Rev 0 only; the PDF loads; change request sent. The register is refused. |
| Headless browser, HSE | Change request accepted → Rev 1 draft "from DCR-2026-0001" → approved → scheduled in 7 days; staff still see only Rev 0. Printed copy authorized. Record class added; record `REC-2026-0001` filed with its keep-until date. |
| Route sweep, all three profiles | Guards as specified; no console errors |

## Database changes, data migration and rollback

| Migration | Kind | Notes |
|---|---|---|
| `documents.0001` | Schema, new tables only | No existing rows are touched, and there's no data migration. |

Applied to the local dev database only. For live use, back up first (`pg_dump -Fc`).

**Rollback:** `migrate documents zero`. This drops the register, revisions, change requests, copies, the retention schedule and records (database rows only; uploaded files stay in storage), so export first. Code rollback to `gps/m3-potential-incidents` also needs `next_reference` back in `observations.services`, which that branch already has.

## Known limitations

- **Approval is recorded, not given, in the app.** The MD and managers approve on paper or by email, and HSE records it with evidence, as in the prototype. In-app electronic approval by the approver is a possible next step.
- **Drafts are prepared by document controllers.** Authors and technical reviewers who aren't controllers don't edit drafts in the app; they work on the source file, which HSE uploads.
- **No read acknowledgements.** Release notifications are recorded as distribution, but nobody confirms they have read a document.
- **Offline.** The library needs a connection; controlled offline copies are HSP-750's answer for field teams. A service worker could cache current documents later (the M3 open decision).
- **No watermark on downloads.** The "uncontrolled when printed" warning is shown on screen; the PDF itself isn't stamped.
- **Archive disposal of superseded master documents** isn't automated. Their retention class is shown, but superseded revisions aren't disposed of from the app.
- **Records** are uploaded files (scans and photos). Records the app already holds (incidents, investigations, actions, PIs) aren't linked to the retention schedule yet.
- **Patterns without an HSP-750 rule.** Policies, the manual, temporary instructions and "other" have no ID pattern in HSP-750, so the HSE Manager enters those IDs by hand. Department codes need reserving, as §4 says.
- **Local dev data:**
  - prefix `GPS`;
  - `GPS-HSP-750`, with synthetic PDFs: Rev 0 current, Rev 1 scheduled;
  - change request `DCR-2026-0001`;
  - one printed copy;
  - one record class and record `REC-2026-0001`.

## Notes on the HSP-750 draft

These came up while building:
1. HSP-750 is itself a draft. Once the MD approves it, register it as `GPS-HSP-750` Rev 0 with the signed approval page as evidence. The register then holds its own procedure.
2. §4 gives no ID pattern for policies, the manual or temporary instructions; consider adding them (for example `GPS-POL-NN`).
3. §3 says the HSE Manager approves forms. Where the HSE Manager also writes the form, the process owner's "practical use" confirmation is the second person; the app enforces that.
4. §9 lists the Master Document Register, Document Change Request, External Document Register, distribution and withdrawal evidence, revision and approval history, and the records retention schedule. The app now produces each of these, so the §9 items can point to it.

## Next milestone (M5) — proposal

**Monthly reports** (the other M4 option): inputs where "missing" is never treated as 0, readiness checks, HSE approval, a frozen snapshot, server-side PDF through Celery, and revisions. The PI and document figures feed it (for example reviews overdue and change requests open).

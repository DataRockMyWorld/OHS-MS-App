# Milestone 15: system procedures written in the app, printed as GPS PDFs

Branch `gps/m15-document-authoring`, from `gps/m14-simpler-registers`.

Until now the documents module (M4, GPS-HSP-750) controlled documents only as uploaded PDFs. Now a document can be written and revised in the app. The controlled PDF is produced in the GPS layout:

- **Cover:** logo, title, document type and number, and revision history.
- **Body:** numbered sections.
- **Every page:** the Prepared / Reviewed / Approved band, plus "Revision · Effective date · Controlled document · Page x of y".

This milestone covers system procedures. SOPs, policies, forms and templates use the same editor and PDF later.

## What GPS gets

| Need | In the app |
|---|---|
| Write and edit a document | **Text** tab on the document page (document controllers). Sections are listed on the left and the editor is on the right. A section holds paragraphs, sub-headings, bullet lists and tables (the first row is the header). Blocks can be added, moved and deleted. Text in `**double stars**` prints bold. Save keeps the changes; Cancel discards them. |
| See it as it prints | **Preview PDF** (controllers). A draft prints a diagonal "DRAFT – not approved" mark. Its footer shows "Approval: To be confirmed", "Effective date: To be confirmed" and "Approval confirmation required". |
| The controlled PDF | Produced when approval is recorded, using the recorded names, roles and dates. It is then fingerprinted (SHA-256) and fixed. Release, library, copies and distribution work as in M4. Returning a revision to draft deletes the PDF, because it printed the voided approval. |
| Revise | "Start draft" copies the current text into the next revision. The approved revision's PDF and text never change (HSP-750 §6). |
| Cover and footer | Filled from the record, never typed into the text. **Prepared by** is the author, role and date; **Reviewed by** is the technical reviewer; **Approved by** is the approver. A missing date prints "Not separately recorded". The revision history shows earlier rows from the Word cover, then each revision released in the app, latest at the bottom, with at least four rows as in the template. |
| Existing Word documents | **Import from Word** (HSE Manager). The preview lists the number, title, type, revision, Prepared / Reviewed / Approved with dates, the effective date, the cover's history rows, the sections, and anything that couldn't be read. Missing dates must be entered; they are never guessed. A revision after Rev 00 with no history row needs a description. Import records the revision as approved and released on those dates, with no notifications because it is already in use. The signed PDF can be attached as the approval evidence. The first import's logo becomes the cover logo; it can be replaced under Settings. |
| Uploaded documents | Unchanged: forms and external documents keep the PDF upload. A draft can switch to "Write in the app", which replaces its uploaded draft PDF. |
| Register | Follows the M14 pattern: tabs by kind (System procedures, SOPs and instructions, Policies, Forms and templates, External, plus Other when used), counts that follow the filters, one status line, search and status filter, and phone cards. Settings (prefix, review period, logo) stay at the bottom. Old `?external=1` links open the External tab. |

## Rules

- Text is checked before saving:
  - limits on sections, blocks, rows (120), columns (8) and length;
  - every row of a table has the header's width;
  - column widths must match the columns.
- **Editing.** Only a draft can be changed. An authored revision refuses a PDF upload, because its PDF is produced.
- **Approval.** An authored revision needs the author's name and role, which are printed. All of M4's approval rules still apply: evidence, the authority or a delegation, and the author not being the sole reviewer and approver.
- **Import:**
  - Only the HSE Manager (`ohs.manage`) imports, because it records approval and release.
  - An ID already registered is refused.
  - The effective date cannot be before the approval date.
- **Permissions:**
  - Text, preview and logo (read): `documents.maintain`.
  - Logo (change): `ohs.manage`.
  - Staff still get only the current PDF.

## Technical notes

- **`apps/documents/content.py`:** the sections → blocks structure and `clean()`.
- **`pdf.py`:** ReportLab, US Letter, 0.75 in margins as in the Word files.
  - Two passes, so "Page x of y" is correct.
  - Body text is **Carlito**, an open font with Calibri's metrics (SIL OFL, shipped in `apps/documents/fonts/` with its licence). The cover and footer use Helvetica in place of Arial.
  - Body tables use the light grey header from HSP-500, as you chose; HSP-102's navy tables now print grey too.
  - A 7-page procedure renders in about 0.3 s, so it is rendered on request with no Celery job.
- **`docx_import.py`:** uses `python-docx` (new requirement). It reads:
  - numbered `Heading 1` paragraphs (or a typed "1. ") as sections;
  - unnumbered headings and short all-bold lines as sub-headings;
  - bold runs as `**…**`, and tables with their grid widths;
  - the cover's REVISION HISTORY table;
  - the footer table.
- **Services:** `save_content`, `pdf_data`, `render_revision_pdf`, `import_docx`, `set_logo`.
  - `start_revision` copies the text into the new draft.
  - `record_approval` produces the PDF, and `return_to_draft` deletes it.
- **API:**
  - `GET/PUT document-revisions/{id}/content/`
  - `GET document-revisions/{id}/preview/`
  - `POST documents/import-docx/`: a preview unless `apply=true`
  - `GET/POST document-settings/logo/`
- **Migration `documents.0002`:** adds `DocumentRevision.content`, `author_role` and `prepared_on`; `DocumentControlSettings.logo`; and the new `RevisionHistoryEntry`. It only adds fields and tables.
- **Frontend:**
  - new: `components/ContentEditor.tsx`, `pages/ImportDocxPage.tsx` (`/documents/import`);
  - changed: `DocumentDetailPage` (Overview / Text tabs), `RevisionWorkflow` (Prepared by name, role and date; Preview PDF), `RegisterPage` (rewritten).
  - `RegisterToolbar` takes `fullText={false}`.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test --parallel 4` | **336 tests, OK** (319 before). 17 new in `test_authoring.py`. Text endpoints were added to the tenant-isolation suite, and the import and logo to the permission matrix. |
| `makemigrations --check`, typecheck, lint, build | Clean |
| Real Word files | All 11 parse. Each generated PDF was compared with the original PDF, page by page as images. 8 of 11 have the same page count. HSP-610 and HSP-612 are one page shorter because Word's tall table rows reflow; HSP-900 is one page longer. Cover, footer, tables and page numbers match. |
| Headless browser, HSE (writes blocked) | Register tabs and counts, search, External tab and old link, HSP-500 overview and read-only text (8 sections, 6 tables), preview served, import preview of HSP-610 refused as already registered. No console errors and nothing written. |
| Headless browser, HSE, throwaway GPS-HSP-999 (deleted afterwards with its notifications) | Write in the app, add a table, section and bullets, save; Cancel discards; preview works only after saving; Prepared by; record approval with evidence; PDF produced; release; text becomes read-only |
| Observer | Library lists the procedures; the PDF loads; no Text tab or editor; nothing written |
| Phone (390 px) | Register cards, text tab and import page, with no sideways scroll |

## Dev database

- Backed up first: `~/Documents/Projects/OHS-MS-backups/ohsms-dev-before-m15-docs.dump`.
- **Removed:** the synthetic M4 GPS-HSP-750 (fake Rev 0 and Rev 1 PDFs), with its change request DCR-2026-0001, one controlled copy, six distribution rows and its files.
- **Kept:** the synthetic record class and record REC-2026-0001.
- **Imported**, all released, with their generated PDFs and the original PDFs as approval evidence (except HSP-102):

| ID | Rev | Approved | Effective | Note |
|---|---|---|---|---|
| GPS-HSP-102 Incident Investigation, Nonconformity and Corrective Action Procedure | 01 | 08-12-2026 | 08-12-2026 | Dates as you said. The Word file has no revision history, so Rev 01 says "Revised and reissued following management and technical review." Prepared and reviewed dates print "Not separately recorded", as in the source. The original PDF was not attached as evidence because it says approval is to be confirmed. Source: `SOPs/OHS/…Rev01.docx`. |
| GPS-HSP-400 Context of the Organization | 00 | 08-12-2026 | 08-12-2026 | The cover history row is dated 10-10-2026; the app's cover now uses the approval date, 08-12-2026 |
| GPS-HSP-500 Leadership Procedure | 00 | 10-10-2026 | 08-12-2026 | |
| GPS-HSP-610 Risks and Opportunities Procedure | 00 | 10-10-2026 | 08-12-2026 | |
| GPS-HSP-612 Hazard Identification, Risk Assessment and Control Procedure | 00 | 10-10-2026 | 08-12-2026 | |
| GPS-HSP-613 Legal and Other Requirements and Evaluation of Compliance Procedure | 00 | 10-10-2026 | 08-12-2026 | |
| GPS-HSP-720 Competence, Training and Awareness Procedure | 01 | 07-12-2026 | 07-12-2026 | Rev 00's row is kept from the cover. Rev 01 uses the generic description, as you chose. |
| GPS-HSP-740 Communication, Participation and Consultation Procedure | 00 | 01-10-2026 | 01-10-2026 | |
| GPS-HSP-750 Control of Documented Information Procedure | 00 | 08-12-2026 | 08-12-2026 | |
| GPS-HSP-800 Operational Planning and Control Procedure | 00 | 01-10-2026 | 01-10-2026 | The footer said 08-12-2026, which would put the effective date before approval. You chose 01-10-2026, from the history row. Prepared and reviewed dates were set to the same day. |
| GPS-HSP-900 Performance Evaluation Procedure | 00 | 08-12-2026 | 08-12-2026 | |

## Rollback

`migrate documents 0001` drops the new fields and table: the text, the cover history rows and the logo reference. Generated PDFs stay on the revisions as ordinary files. The code rollback is to `gps/m14-simpler-registers`.

## Known limitations and next steps

- **Formatting is deliberately plain.** The editor supports paragraphs, bold, sub-headings, bullet lists and tables; there are no merged cells, images in the body, italics or colours. None of the 11 procedures needs more.
- **No "Operational controls" tab yet.** HSP-750 has no category for it. When operational controls come next, decide whether they are a type of their own or SOPs and work instructions.
- **Policies:** HSP-500 §8 names the policy `GPS-OHS-POL-001`. Use that ID when policies are added.
- **Approval is still recorded, not given, in the app**, as in M4.
- **Generated PDFs are about 650 kB**, compared with about 360 kB for the Word PDFs. The difference is the embedded font and logo.

# Milestone 16: Operations SOPs, read from their approved PDFs

Branch `gps/m16-sops`, from `gps/m15-document-authoring`.

The nine Operations SOPs (GPS-OPS-SOP01–09, Rev 00, approved 14-11-2026, effective 01-12-2026) existed only as PDFs. The Word files in *SOPs/Operations* are November drafts in an older template, and their text differs from what was approved. So this milestone does two things:

- reads approved GPS PDFs back into the editor;
- prints SOPs in the layout those PDFs use.

## What GPS gets

| Need | In the app |
|---|---|
| Bring in an approved document whose Word file is gone | **Import document** now takes a Word file *or the approved PDF*. The PDF is read for: <ul><li>the cover: title, type, number, revision history;</li><li>the footer: Prepared / Reviewed / Approved, revision, effective date;</li><li>the body: numbered sections, numbered sub-sections, paragraphs with bold words, bullets, tables (including ones running over a page), appendices.</li></ul> The PDF itself is kept as the approval evidence. Scanned PDFs with no text are refused. |
| SOPs printed as approved | SOPs and work instructions print as the GPS-OPS-SOP PDFs: <ul><li>a **Contents** page after the cover;</li><li>sub-sections numbered 8.1, 8.2 …;</li><li>8 pt tables;</li><li>bullets at the margin;</li><li>the first appendix on a new page;</li><li>the **document number at the start of the footer band**.</li></ul> The cover type reads "OPERATIONS STANDARD OPERATING PROCEDURE". System procedures keep their M15 layout. Table headers stay light grey everywhere, as you chose. |
| Appendices | Any section can be marked **Appendix**. It is printed unnumbered under its own heading ("Appendix A — …"), listed in Contents and shown with "·" in the outline. |
| SOPs by department | The *SOPs and instructions* tab has a **Department** column and filter, and phone cards are grouped by department. The department comes from the code in the ID (HSP-750 §4): OPS is Operations, HSE is OHS, FIN is Finance & Stores. Nothing new is stored. |
| Approval above the required authority | HSP-750 keeps the Operations Manager as the approver of operational SOPs. The Managing Director may approve any document without a delegation. The import history records "approved by … (Managing Director, above the required authority (Operations Manager))". Any other approver still needs the delegation or approval-matrix entry. |
| Owner | Imported Operations SOPs and work instructions are owned by the Operations Manager. Other imports are owned by the preparer's role, as before. |

## Technical notes

- **`apps/documents/pdf_import.py`** (pdfplumber):
  - Gives the same result as `docx_import.parse`, so the import service, preview and API are shared.
  - Text sizes are compared with the body size, which is the commonest size above the footer:
    - bold and at least 2.5 pt larger: a section, or an appendix when it starts "Appendix";
    - bold and larger: a sub-heading, with its "8.1" stripped.
  - Lines starting with "•" are bullets. Paragraphs join wrapped lines; a line-end hyphen joins without a space.
  - A paragraph left open at the foot of a page continues on the next page unless it ended a sentence.
  - Ruled tables become table blocks with their column widths. A table that continues on the next page is joined to the one before, and its repeated header is dropped.
- **Content:** a section may carry `"appendix": true`. `pdf.numbering()` gives "1", "2", … and "" for appendices.
- **`pdf.py`:** `layout='sop'` for `SOP_LAYOUT_CATEGORIES` (operational SOP, work instruction, OHS functional SOP), set by `pdf_data`.
- **Constants:**
  - `PRINTED_TYPE[operational_sop]` is "OPERATIONS STANDARD OPERATING PROCEDURE";
  - `DEFAULT_OWNER_ROLE`;
  - `TOP_APPROVAL_AUTHORITY`.
  - `services._may_approve()` is used by `record_approval` and the import.
- **API:** `POST documents/import-docx/` accepts `.pdf` as well. The preview gains `source` ('pdf' or 'docx'), and the import history says "imported from PDF".
- **New requirement:** `pdfplumber==0.11.4`. 0.11.11 needs Pillow 13 and the project pins Pillow 10.3. Images were rebuilt and `pip check` is clean.
- **Frontend:**
  - `ImportDocxPage` accepts .docx or .pdf. The separate signed-PDF field shows only for Word files.
  - `ContentEditor` has the Appendix tick box, unnumbered appendices, and numbered sub-headings for SOPs.
  - `RegisterPage` has the department column, filter and phone groups.
  - Helpers `sectionNumbers` and `SOP_LAYOUT` are in `format.ts`.

## Checks run

| Check | Result |
|---|---|
| `manage.py test --settings=config.settings.test --parallel 4` | **343 tests, OK** (336 before). New tests: <ul><li>appendix numbering;</li><li>SOP print: Contents, 2.1/2.2, ID in the footer, appendix on a new page;</li><li>system procedures keep their layout;</li><li>MD approves above the authority, the HSE Manager still can't;</li><li>a SOP rendered by the app and read back by the PDF reader gives the same text;</li><li>text-free and broken PDFs are refused;</li><li>API import from PDF: category, owner, dates, evidence, no delegation, history note.</li></ul> |
| `makemigrations --check`, typecheck, lint, build | Clean (no migration: the appendix flag lives in the text JSON) |
| Real PDFs | All 9 read with no warnings except the prepared and reviewed dates, which the PDFs give as "Not separately recorded". Section, appendix and sub-section counts match each PDF. The stored text equals a fresh read under the pinned pdfplumber. The app's PDFs were compared with the originals page by page: 7 of 9 have the same page count, and SOP05 and SOP06 are one page longer because lines wrap slightly differently. |
| Headless browser (HSE; writes blocked except the throwaway) | <ul><li>SOP tab: 9 documents, Department column and filter.</li><li>SOP01: owner and approver shown; text shows 8.1 numbering and an unnumbered appendix; preview served.</li><li>Import from the SOP01 PDF: preview with 13 sections, evidence note, no second file field, refused as already registered.</li><li>Throwaway GPS-OPS-SOP99: Appendix tick box, outline, saved flag, preview. Deleted afterwards.</li><li>Phone: grouped by department, no sideways scroll.</li></ul> No console errors. |

## Dev database

- Backed up first: `~/Documents/Projects/OHS-MS-backups/ohsms-dev-before-m16-sops.dump`.
- **Imported** from the approved PDFs, each as Rev 00:
  - released; approved 14-11-2026 by Aaron Luri (Managing Director); effective 01-12-2026;
  - prepared by Jewel Bansah and reviewed by William Agyepong, with no separate dates;
  - owner: Operations Manager; the original PDF kept as the approval evidence.
- **The SOPs:**
  - SOP01 Site Arrival and Pre-Work Procedure
  - SOP02 Preventive Maintenance Procedure
  - SOP03 Corrective Maintenance Procedure
  - SOP04 Testing, Restoration and Site Handover Procedure
  - SOP05 Fuel Dispenser Installation and Commissioning Procedure
  - SOP06 Fuel Dispenser Decommissioning, Removal and Disposal Procedure
  - SOP07 Spare-Parts, Removed-Components and Returns Procedure
  - SOP08 Spare-Parts and Removed-Component Control Procedure
  - SOP09 Contractor Safety Verification and Control
- **Not imported:** the November Word drafts (Rev01/Rev02 "For Approval"), the work instructions WI01–WI04, the method statement MS01 and the SOP forms.

## Points for GPS

- **SOP07 and SOP08 are the same document apart from the title, one reference and the last paragraph.** SOP07 cites GPS-WI-TECH-003 where SOP08 cites GPS-OPS-WI03, so SOP08 reads as a revised SOP07. If SOP08 replaces SOP07, withdraw SOP07 in the register with the reason.
- **The approved PDFs' cover history spells the reviewer "Agyapong".** The app prints the footer's spelling, Agyepong, in the history row it produces.
- **HSP-750 §3** names the Operations Manager as approver of operational SOPs, while these were approved by the MD. This is recorded as approval above the required authority. If the MD is meant to approve all SOPs, update §3 and the default.

## Rollback

There is no migration. Restore the code to `gps/m15-document-authoring`. Imported SOPs stay as ordinary documents. Without the SOP layout they print in the system-procedure layout, and their appendices print as numbered sections.

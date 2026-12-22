"""
Documents written in the app and printed as the GPS controlled PDF (milestone 15).
Synthetic data only: the Word files are built here.

Rules covered: the text is checked before it is saved and only a draft can be
changed; approval generates the PDF, fingerprints it and fixes it; returning to
draft voids it; a new revision starts from the current text; drafts print the
DRAFT mark and no approval; the cover and footer come from the revision record;
Word import reads the cover, body and footer, never guesses a missing date, and
records the approved revision as released.
"""
import base64
import io
import re
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from docx import Document as WordDocument
from docx.shared import Pt

from apps.accounts.capabilities import Capability
from apps.core.testing import client_for, make_member, make_org
from apps.documents.content import ContentError, clean
from apps.documents.docx_import import DocxImportError, parse
from apps.documents.models import Document, DocumentControlSettings, DocumentHistory, RevisionHistoryEntry
from apps.documents.services import DocumentService, DocumentServiceError, pdf_data, render_revision_pdf, title_case

from .test_documents import API, DocumentTestCase, pdf

TODAY = timezone.localdate()
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
)

TEXT = {'sections': [
    {'heading': 'Purpose and scope', 'blocks': [
        {'type': 'paragraph', 'text': 'Defines how **GPS** controls documents.'},
        {'type': 'subheading', 'text': 'Who it applies to'},
        {'type': 'bullets', 'items': ['All staff', 'Contractors']},
    ]},
    {'heading': 'Definitions', 'blocks': [
        {'type': 'table', 'rows': [['Term', 'Meaning'], ['Draft', 'Has no authority.']], 'widths': [1, 3]},
    ]},
]}


def page_count(content: bytes) -> int:
    return len(re.findall(rb'/Type /Page[^s]', content))


def word_file(*, number='GPS-HSP-999', revision='00', footer_dates=True, history=True, logo=True,
              name='GPS-HSP-999_Synthetic_Procedure_Rev00.docx') -> SimpleUploadedFile:
    doc = WordDocument()
    if logo:
        doc.add_picture(io.BytesIO(PNG))
    doc.add_paragraph().add_run('SYNTHETIC CONTROL PROCEDURE').bold = True
    for label, value in (('DOCUMENT TYPE', 'SYSTEM PROCEDURE'), ('DOCUMENT NUMBER', number.replace('-999', '- 999'))):
        doc.add_paragraph().add_run(label).bold = True
        doc.add_paragraph().add_run(value).bold = True
    doc.add_paragraph().add_run('REVISION HISTORY').bold = True
    cover = doc.add_table(rows=1, cols=6)
    for cell, text in zip(cover.rows[0].cells, ['REV.', 'DATE', 'DESCRIPTION / REASON', 'PREPARED BY',
                                                  'REVIEWED BY', 'APPROVED BY']):
        cell.text = text
    cover.add_row()  # a blank template row
    if history:
        row = cover.add_row().cells
        for cell, text in zip(row, ['00', '10-10-2026', 'Initial controlled issue.', 'Pat Preparer',
                                    'Rita Reviewer', 'Max Director']):
            cell.text = text
    doc.add_paragraph('1. Purpose and scope', style='Heading 1')
    para = doc.add_paragraph('Defines how ')
    para.add_run('GPS').bold = True
    para.add_run(' controls\tdocuments.')
    doc.add_paragraph('Who it applies to', style='Heading 1')  # no number: a sub-heading
    doc.add_paragraph('All staff and contractors.')
    doc.add_paragraph('2. Definitions', style='Heading 1')
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = 'Term', 'Meaning'
    table.rows[1].cells[0].text, table.rows[1].cells[1].text = 'Draft', 'Has no authority.'
    doc.add_paragraph('Escalation')  # short, all bold: a sub-heading
    doc.paragraphs[-1].runs[0].bold = True
    doc.add_paragraph('3. Records', style='Heading 1')
    doc.add_paragraph('Kept for five years.')

    footer = doc.sections[0].footer
    grid = footer.add_table(rows=3, cols=3, width=Pt(500))
    for cell, text in zip(grid.rows[0].cells, ['PREPARED BY', 'REVIEWED BY', 'APPROVED BY']):
        cell.text = text
    dates = ('Date: 10-10-2026', 'Date: 11-10-2026', 'Date: 12-10-2026') if footer_dates else (
        'Date: Not separately recorded', 'Date: Not separately recorded', 'Approval: To be confirmed')
    people = (('Pat Preparer', 'HSE Manager'), ('Rita Reviewer', 'Operations Manager'),
              ('Max Director', 'Managing Director'))
    for cell, (person, role), when in zip(grid.rows[1].cells, people, dates):
        cell.text = f'{person}\n{role}\n{when}'
    effective = '08-12-2026' if footer_dates else 'To be confirmed'
    grid.rows[2].cells[0].text = (f'Revision {revision}  Effective date: {effective}  '
                                  'Controlled document - uncontrolled when printed  Page 1 of 1')
    buffer = io.BytesIO()
    doc.save(buffer)
    return SimpleUploadedFile(
        name, buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )


class ContentRulesTests(DocumentTestCase):

    def test_text_is_checked_and_tidied(self):
        cleaned = clean({'sections': [{'heading': '  Scope ', 'blocks': [{'type': 'paragraph', 'text': ' a\r\nb '}]}]})
        self.assertEqual(cleaned['sections'][0], {'heading': 'Scope', 'blocks': [{'type': 'paragraph', 'text': 'a\nb'}]})
        for bad in (
            {'sections': []},
            {'sections': [{'heading': '', 'blocks': []}]},
            {'sections': [{'heading': 'A', 'blocks': [{'type': 'video'}]}]},
            {'sections': [{'heading': 'A', 'blocks': [{'type': 'table', 'rows': [['a', 'b'], ['c']]}]}]},
            {'sections': [{'heading': 'A', 'blocks': [{'type': 'table', 'rows': [['a']]}]}]},
            {'sections': [{'heading': 'A', 'blocks': [{'type': 'bullets', 'items': []}]}]},
            {'sections': [{'heading': 'A', 'blocks': [
                {'type': 'table', 'rows': [['a', 'b'], ['c', 'd']], 'widths': [1]}]}]},
        ):
            with self.assertRaises(ContentError):
                clean(bad)

    def test_only_a_draft_takes_text(self):
        document = self.register()
        revision = self.draft(document)
        DocumentService.save_content(revision=revision, content=TEXT, by=self.officer)
        revision.refresh_from_db()
        self.assertEqual(revision.content['sections'][1]['blocks'][0]['widths'], [1.0, 3.0])
        self.assertTrue(DocumentHistory.objects.filter(document=document, event='content_saved').exists())
        with self.assertRaises(DocumentServiceError):
            DocumentService.save_content(revision=revision, content={'sections': []}, by=self.officer)
        with self.assertRaises(DocumentServiceError):
            DocumentService.save_content(revision=revision, content=TEXT, by=self.tech)  # not a controller

    def test_titles_read_from_capitals(self):
        self.assertEqual(title_case('HAZARD IDENTIFICATION, RISK ASSESSMENT AND CONTROL PROCEDURE'),
                         'Hazard Identification, Risk Assessment and Control Procedure')
        self.assertEqual(title_case('OHS OBJECTIVES OF THE YEAR'), 'OHS Objectives of the Year')


class AuthoredLifecycleTests(DocumentTestCase):

    def written(self):
        document = self.register(number='GPS-HSP-500', title='Leadership Procedure')
        revision = self.draft(document)
        DocumentService.save_content(revision=revision, content=TEXT, by=self.hse)
        DocumentService.update_revision(revision=revision, data={
            'author_name': 'Pat Preparer', 'author_role': 'HSE Manager', 'prepared_on': TODAY - timedelta(days=5),
        }, by=self.hse)
        revision.refresh_from_db()
        return document, revision

    def test_draft_prints_the_draft_mark_and_no_approval(self):
        document, revision = self.written()
        data = pdf_data(revision)
        self.assertTrue(data['draft'])
        self.assertEqual(data['approved'], {'name': '', 'role': 'Managing Director', 'date': None})
        self.assertIsNone(data['effective_date'])
        self.assertEqual(data['revision_label'], '00')
        self.assertEqual(data['type_label'], 'SYSTEM PROCEDURE')
        self.assertEqual(data['history'][-1]['approved'], '')
        content = render_revision_pdf(revision)
        self.assertTrue(content.startswith(b'%PDF'))
        self.assertGreaterEqual(page_count(content), 2)  # cover + body

    def test_approval_generates_and_fixes_the_pdf(self):
        document, revision = self.written()
        self.approve(revision)
        revision.refresh_from_db()
        self.assertTrue(revision.file and revision.file_sha256)
        self.assertEqual(revision.file_name, 'GPS-HSP-500_Rev00.pdf')
        data = pdf_data(revision)
        self.assertFalse(data['draft'])
        self.assertEqual(data['approved']['name'], 'Synthetic MD')
        self.assertEqual(data['reviewed']['name'], 'Ops Reviewer')
        with self.assertRaises(DocumentServiceError):
            DocumentService.save_content(revision=revision, content=TEXT, by=self.hse)
        with self.assertRaises(DocumentServiceError):
            DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)

        DocumentService.release(revision=revision, effective_date=TODAY, by=self.hse)
        fingerprint = revision.file_sha256
        nxt = DocumentService.start_revision(document=document, by=self.hse, change_summary='§2 updated.')
        self.assertEqual(nxt.content, revision.content)  # the next draft starts from the current text
        changed = {'sections': TEXT['sections'][:1]}
        DocumentService.save_content(revision=nxt, content=changed, by=self.hse)
        revision.refresh_from_db()
        self.assertEqual(revision.file_sha256, fingerprint)
        self.assertEqual(len(revision.content['sections']), 2)
        history = pdf_data(nxt)['history']
        self.assertEqual([row['revision'] for row in history], ['00', '01'])
        self.assertEqual(history[0]['approved'], 'Synthetic MD')

    def test_approval_needs_who_prepared_it(self):
        document = self.register(number='GPS-HSP-501')
        revision = self.draft(document)
        DocumentService.save_content(revision=revision, content=TEXT, by=self.hse)
        with self.assertRaises(DocumentServiceError):
            self.approve(revision)

    def test_return_to_draft_voids_the_generated_pdf(self):
        _, revision = self.written()
        self.approve(revision)
        DocumentService.return_to_draft(revision=revision, reason='Wrong approver.', by=self.hse)
        revision.refresh_from_db()
        self.assertFalse(revision.file)
        self.assertEqual(revision.file_sha256, '')
        DocumentService.save_content(revision=revision, content=TEXT, by=self.hse)

    def test_writing_replaces_an_uploaded_draft_pdf(self):
        document = self.register(number='GPS-HSP-502')
        revision = self.draft(document)
        DocumentService.upload(revision=revision, kind='file', file=pdf(), by=self.hse)
        DocumentService.save_content(revision=revision, content=TEXT, by=self.hse)
        revision.refresh_from_db()
        self.assertFalse(revision.file)

    def test_text_and_preview_are_for_controllers(self):
        _, revision = self.written()
        url = f'{API}/document-revisions/{revision.id}'
        response = client_for(self.officer).get(f'{url}/preview/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertEqual(client_for(self.officer).get(f'{url}/content/').data['content'], revision.content)
        response = client_for(self.officer).put(f'{url}/content/', {'content': TEXT}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        for user in (self.tech, self.viewer):
            self.assertEqual(client_for(user).get(f'{url}/preview/').status_code, 404)
            self.assertEqual(client_for(user).get(f'{url}/content/').status_code, 404)
        self.assertIn(client_for(self.viewer).put(f'{url}/content/', {'content': TEXT}, format='json').status_code,
                      (403, 404))
        other = make_member(make_org('doc-other'), 'hse_manager', 'olga-doc')
        self.assertEqual(client_for(other).get(f'{url}/content/').status_code, 404)
        self.assertEqual(client_for(other).get(f'{url}/preview/').status_code, 404)


class WordImportTests(DocumentTestCase):

    def test_reads_cover_body_and_footer(self):
        parsed = parse(word_file())
        self.assertEqual(parsed['doc_number'], 'GPS-HSP-999')
        self.assertEqual(parsed['title'], 'SYNTHETIC CONTROL PROCEDURE')
        self.assertEqual(parsed['type_text'], 'SYSTEM PROCEDURE')
        sections = parsed['content']['sections']
        self.assertEqual([s['heading'] for s in sections], ['Purpose and scope', 'Definitions', 'Records'])
        self.assertEqual(sections[0]['blocks'][0], {'type': 'paragraph', 'text': 'Defines how **GPS** controls documents.'})
        self.assertEqual(sections[0]['blocks'][1], {'type': 'subheading', 'text': 'Who it applies to'})
        self.assertEqual(sections[1]['blocks'][0]['rows'], [['Term', 'Meaning'], ['Draft', 'Has no authority.']])
        self.assertEqual(sections[1]['blocks'][1], {'type': 'subheading', 'text': 'Escalation'})
        footer = parsed['footer']
        self.assertEqual(footer['revision_label'], '00')
        self.assertEqual(footer['effective_date'], date(2026, 12, 8))
        self.assertEqual(footer['prepared'], {'name': 'Pat Preparer', 'role': 'HSE Manager', 'date': date(2026, 10, 10),
                                              'date_text': '10-10-2026'})
        self.assertEqual(footer['approved']['date'], date(2026, 10, 12))
        self.assertEqual(parsed['history'][0]['description'], 'Initial controlled issue.')
        self.assertTrue(parsed['logo'])
        self.assertEqual(parsed['warnings'], [])

    def test_missing_dates_are_not_guessed(self):
        parsed = parse(word_file(footer_dates=False))
        self.assertIsNone(parsed['footer']['approved']['date'])
        self.assertIsNone(parsed['footer']['effective_date'])
        self.assertTrue(any('no date' in w for w in parsed['warnings']))
        with self.assertRaises(DocumentServiceError):
            DocumentService.import_docx(organization_id=self.org.id, parsed=parsed, by=self.hse)
        document = DocumentService.import_docx(
            organization_id=self.org.id, parsed=parsed, by=self.hse,
            overrides={'approved_on': date(2026, 12, 8), 'effective_date': date(2026, 12, 8)},
        )
        revision = document.revisions.get()
        self.assertIsNone(revision.prepared_on)  # printed as "Not separately recorded"
        self.assertIsNone(revision.technical_reviewed_on)

    def test_import_records_the_approved_revision(self):
        DocumentControlSettings.objects.filter(organization=self.org).update(logo='')
        document = DocumentService.import_docx(organization_id=self.org.id, parsed=parse(word_file()), by=self.hse,
                                               evidence=pdf('signed.pdf'))
        self.assertEqual(document.title, 'Synthetic Control Procedure')
        self.assertEqual(document.category, 'system_procedure')
        self.assertEqual(document.approval_authority, 'Managing Director')
        revision = document.revisions.get()
        self.assertEqual((revision.status, revision.revision_number), ('released', 0))
        self.assertEqual(revision.change_summary, 'Initial controlled issue.')
        self.assertEqual((revision.approver_name, revision.approved_on), ('Max Director', date(2026, 10, 12)))
        self.assertEqual(revision.effective_date, date(2026, 12, 8))
        self.assertTrue(revision.file_sha256 and revision.approval_evidence)
        self.assertEqual(RevisionHistoryEntry.objects.filter(document=document).count(), 0)  # its own row
        self.assertTrue(DocumentControlSettings.objects.get(organization=self.org).logo)
        with self.assertRaises(DocumentServiceError):  # IDs are never reused
            DocumentService.import_docx(organization_id=self.org.id, parsed=parse(word_file()), by=self.hse)
        nxt = DocumentService.start_revision(document=document, by=self.hse)
        self.assertEqual(nxt.revision_number, 1)
        self.assertEqual(nxt.content, revision.content)

    def test_later_revision_keeps_earlier_rows_and_needs_its_own(self):
        parsed = parse(word_file(number='GPS-HSP-998', revision='01'))
        self.assertTrue(any('no row for Rev 01' in w for w in parsed['warnings']))
        with self.assertRaises(DocumentServiceError):
            DocumentService.import_docx(organization_id=self.org.id, parsed=parsed, by=self.hse)
        document = DocumentService.import_docx(organization_id=self.org.id, parsed=parsed, by=self.hse,
                                               overrides={'change_summary': 'Responsibilities updated.'})
        revision = document.revisions.get()
        self.assertEqual(revision.revision_number, 1)
        rows = pdf_data(revision)['history']
        self.assertEqual([(r['revision'], r['description']) for r in rows],
                         [('00', 'Initial controlled issue.'), ('01', 'Responsibilities updated.')])

    def test_bad_files_are_refused(self):
        with self.assertRaises(DocxImportError):
            parse(SimpleUploadedFile('x.docx', b'not a zip'))
        empty = WordDocument()
        empty.add_paragraph('No sections here.')
        buffer = io.BytesIO()
        empty.save(buffer)
        with self.assertRaises(DocxImportError):
            parse(io.BytesIO(buffer.getvalue()))

    def test_api_preview_writes_nothing_and_only_hse_imports(self):
        url = f'{API}/documents/import-docx/'
        before = Document.objects.count()
        response = client_for(self.hse).post(url, {'file': word_file()}, format='multipart')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['doc_number'], 'GPS-HSP-999')
        self.assertEqual(response.data['suggested_title'], 'Synthetic Control Procedure')
        self.assertEqual(response.data['approved']['date'], '2026-10-12')
        self.assertEqual(Document.objects.count(), before)
        self.assertEqual(client_for(self.officer).post(url, {'file': word_file()}, format='multipart').status_code, 403)
        response = client_for(self.hse).post(url, {'file': word_file(), 'apply': 'true', 'title': 'Synthetic Procedure'},
                                             format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['title'], 'Synthetic Procedure')
        self.assertEqual(Document.objects.count(), before + 1)
        # Staff get the generated PDF once it is in effect.
        revision_id = response.data['revisions'][0]['id']
        file = client_for(self.tech).get(f'{API}/document-revisions/{revision_id}/file/')
        self.assertEqual(file.status_code, 200)

    def test_logo_is_set_by_hse(self):
        url = f'{API}/document-settings/logo/'
        logo = SimpleUploadedFile('logo.png', PNG, content_type='image/png')
        self.assertEqual(client_for(self.officer).post(url, {'file': logo}, format='multipart').status_code, 403)
        logo.seek(0)
        response = client_for(self.hse).post(url, {'file': logo}, format='multipart')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['has_logo'])
        self.assertEqual(client_for(self.officer).get(url).status_code, 200)
        self.assertEqual(client_for(self.tech).get(url).status_code, 403)


class CapabilityTests(DocumentTestCase):
    """The HSE officer (documents.maintain) writes; only the HSE Manager approves and imports."""

    def test_officer_writes_but_does_not_import(self):
        self.assertTrue(self.officer.has_capability(Capability.DOCUMENTS_MAINTAIN))
        with self.assertRaises(DocumentServiceError):
            DocumentService.import_docx(organization_id=self.org.id, parsed=parse(word_file(number='GPS-HSP-997')),
                                        by=self.officer)


SOP_TEXT = {'sections': [
    {'heading': 'Purpose', 'blocks': [
        {'type': 'paragraph', 'text': 'This procedure sets the minimum controls from receipt of a job instruction to the '
                                      'decision to start work, and prevents exposure to uncontrolled fuel hazards.'},
    ]},
    {'heading': 'Procedure', 'blocks': [
        {'type': 'subheading', 'text': 'Receive the assignment'},
        {'type': 'bullets', 'items': [
            'The Operations Manager reviews the request and designates the Chief of Worksite for the job, recording '
            'the designation in the existing job record before the team leaves.',
            'Confirm the station, equipment and work scope.',
        ]},
        {'type': 'subheading', 'text': 'Arrive and obtain authorisation'},
        {'type': 'paragraph', 'text': '**1.** Report to the station representative and obtain permission.'},
        {'type': 'table', 'rows': [['Record', 'Responsible'], ['Toolbox-talk form', 'Chief of Worksite'],
                                   ['Permit to work', 'HSE and Operations']], 'widths': [1, 1]},
    ]},
    {'heading': 'Appendix A — Decision guide (reference only)', 'appendix': True, 'blocks': [
        {'type': 'table', 'rows': [['Decision', 'Outcome'], ['Is the job clear?', 'Scope confirmed.']]},
        {'type': 'paragraph', 'text': 'This guide summarises the procedure.'},
    ]},
]}


def sop_pdf(number='GPS-OPS-SOP99', name='GPS-OPS-SOP99_Synthetic_Rev00.pdf') -> SimpleUploadedFile:
    """An approved SOP PDF in the GPS layout, made by the app's own renderer (the round trip of the PDF reader)."""
    from apps.documents import pdf as document_pdf
    people = {
        'prepared': {'name': 'Pat Preparer', 'role': 'HSE Manager', 'date': None},
        'reviewed': {'name': 'Rita Reviewer', 'role': 'Operations Manager', 'date': None},
        'approved': {'name': 'Max Director', 'role': 'Managing Director', 'date': date(2026, 11, 14)},
    }
    content = document_pdf.render({
        'organization': 'Synthetic Org', 'doc_number': number, 'title': 'Synthetic Site Arrival Procedure',
        'type_label': 'OPERATIONS STANDARD OPERATING PROCEDURE', 'revision_label': '00',
        'effective_date': date(2026, 12, 1), **people, 'content': SOP_TEXT, 'layout': 'sop', 'draft': False,
        'logo': PNG,
        'history': [{'revision': '00', 'date': date(2026, 11, 14), 'description': 'Initial controlled issue',
                     'prepared': 'Pat Preparer', 'reviewed': 'Rita Reviewer', 'approved': 'Max Director'}],
    })
    return SimpleUploadedFile(name, content, content_type='application/pdf')


def without_widths(blocks: list) -> list:
    return [{k: v for k, v in b.items() if k != 'widths'} for b in blocks]


class SopLayoutTests(DocumentTestCase):
    """SOPs print a Contents page, numbered sub-sections, appendices and the ID in the footer band."""

    def test_appendix_sections_are_kept_and_unnumbered(self):
        from apps.documents.pdf import numbering
        cleaned = clean(SOP_TEXT)
        self.assertTrue(cleaned['sections'][2]['appendix'])
        self.assertNotIn('appendix', cleaned['sections'][0])
        self.assertEqual(numbering(cleaned['sections']), ['1', '2', ''])

    def test_sop_prints_contents_numbered_subsections_and_its_id_in_the_footer(self):
        import pdfplumber
        content = sop_pdf().read()
        with pdfplumber.open(io.BytesIO(content)) as document:
            text = [page.extract_text() or '' for page in document.pages]
        self.assertTrue(text[1].startswith('Contents'))
        self.assertIn('Appendix A — Decision guide', text[1])
        body = '\n'.join(text[2:])
        self.assertIn('2.1 Receive the assignment', body)
        self.assertIn('2.2 Arrive and obtain authorisation', body)
        self.assertIn('GPS-OPS-SOP99 Revision 00', text[0])
        self.assertTrue(text[-1].lstrip().startswith('Appendix A'))  # appendices start a new page
        self.assertIn('OPERATIONS STANDARD OPERATING PROCEDURE', text[0])

    def test_system_procedures_keep_their_layout(self):
        document = self.register(number='GPS-HSP-500', title='Leadership Procedure')
        self.assertEqual(pdf_data(self.draft(document))['layout'], 'procedure')
        sop = self.register(number='GPS-OPS-SOP01', category='operational_sop', title='Site Arrival')
        self.assertEqual(pdf_data(self.draft(sop))['layout'], 'sop')

    def test_md_approves_above_the_required_authority(self):
        sop = self.register(number='GPS-OPS-SOP02', category='operational_sop', title='Preventive Maintenance')
        self.assertEqual(sop.approval_authority, 'Operations Manager')
        revision = self.draft(sop)
        DocumentService.save_content(revision=revision, content=SOP_TEXT, by=self.hse)
        DocumentService.update_revision(revision=revision, data={'author_name': 'Pat Preparer',
                                                                 'author_role': 'HSE Manager'}, by=self.hse)
        with self.assertRaisesMessage(DocumentServiceError, 'Operations Manager approves'):
            self.approve(revision, approver_role='HSE Manager')
        approved = self.approve(revision)  # the Managing Director, no delegation needed
        self.assertEqual((approved.status, approved.delegation_reference), ('approved', ''))


class PdfImportTests(DocumentTestCase):
    """Approved documents whose Word source is gone are read from their PDF."""

    def test_reads_cover_body_and_footer_from_the_pdf(self):
        from apps.documents.pdf_import import parse as parse_pdf
        parsed = parse_pdf(sop_pdf())
        self.assertEqual(parsed['doc_number'], 'GPS-OPS-SOP99')
        self.assertEqual(parsed['title'], 'SYNTHETIC SITE ARRIVAL PROCEDURE')
        self.assertEqual(parsed['type_text'], 'OPERATIONS STANDARD OPERATING PROCEDURE')
        footer = parsed['footer']
        self.assertEqual((footer['revision_label'], footer['effective_date']), ('00', date(2026, 12, 1)))
        self.assertEqual(footer['approved']['date'], date(2026, 11, 14))
        self.assertIsNone(footer['prepared']['date'])  # "Not separately recorded" is never guessed
        self.assertEqual(parsed['history'][0]['description'], 'Initial controlled issue')
        # The text comes back as written: numbers belong to the layout, not the text.
        sections = parsed['content']['sections']
        self.assertEqual([s['heading'] for s in sections],
                         ['Purpose', 'Procedure', 'Appendix A — Decision guide (reference only)'])
        self.assertTrue(sections[2].get('appendix'))
        for got, want in zip(sections, SOP_TEXT['sections']):
            self.assertEqual(without_widths(got['blocks']), without_widths(want['blocks']))

    def test_text_free_pdfs_are_refused(self):
        from reportlab.pdfgen import canvas
        from apps.documents.pdf_import import PdfImportError, parse as parse_pdf
        buffer = io.BytesIO()
        drawing = canvas.Canvas(buffer)
        drawing.rect(50, 50, 200, 200)
        drawing.save()
        with self.assertRaisesMessage(PdfImportError, 'no text'):
            parse_pdf(io.BytesIO(buffer.getvalue()))
        with self.assertRaises(PdfImportError):
            parse_pdf(io.BytesIO(b'%PDF-1.4 not really'))

    def test_api_imports_an_approved_sop_from_its_pdf(self):
        url = f'{API}/documents/import-docx/'
        response = client_for(self.hse).post(url, {'file': sop_pdf()}, format='multipart')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((response.data['source'], response.data['doc_number']), ('pdf', 'GPS-OPS-SOP99'))
        self.assertEqual(client_for(self.officer).post(url, {'file': sop_pdf()}, format='multipart').status_code, 403)
        response = client_for(self.hse).post(url, {'file': sop_pdf(), 'apply': 'true'}, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        document = Document.objects.get(pk=response.data['id'])
        self.assertEqual((document.category, document.owner_role, document.approval_authority),
                         ('operational_sop', 'Operations Manager', 'Operations Manager'))
        revision = document.revisions.get()
        self.assertEqual((revision.status, revision.approved_on, revision.effective_date),
                         ('released', date(2026, 11, 14), date(2026, 12, 1)))
        self.assertEqual(revision.delegation_reference, '')  # the MD approved, above the required authority
        self.assertEqual(revision.approval_evidence_name, 'GPS-OPS-SOP99_Synthetic_Rev00.pdf')
        self.assertTrue(revision.file_sha256)
        note = DocumentHistory.objects.get(document=document, event='imported').comment
        self.assertIn('imported from PDF', note)
        self.assertIn('above the required authority (Operations Manager)', note)
        bad = SimpleUploadedFile('notes.txt', b'hello', content_type='text/plain')
        self.assertEqual(client_for(self.hse).post(url, {'file': bad}, format='multipart').status_code, 400)

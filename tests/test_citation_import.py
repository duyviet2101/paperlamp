import io
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from pypdf import PdfWriter
from easyread import sources
from easyread.citations import graph_for
from easyread.library import Library
from easyread.server import Handler


def pdf(width):
    out = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=width, height=80)
    writer.write(out)
    return out.getvalue()


class CitationImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib = Library(Path(self.tmp.name))
        self.origin, _ = self.lib.create_from_pdf(pdf(60), 'source.pdf')
        self.origin.update('paper', lambda p: p.update({'references':[{'id':'1', 'text':'A reference without an identifier.'}]}))
        self.fingerprint = graph_for(self.lib, self.origin.id)['references'][0]['fingerprint']
        self.jobs = Mock()
        self.handler = object.__new__(Handler)
        self.handler.app = types.SimpleNamespace(lib=self.lib, jobs=self.jobs)
        self.handler._json = lambda status, data: (status, data)

    def request(self, action, body, query=''):
        self.handler.path = '/api/p/' + self.origin.id + '/' + action + query
        self.handler._body = lambda: body
        return self.handler._post()

    def import_reference(self, **fields):
        body = {'ref_id': '1', 'fingerprint': self.fingerprint, **fields}
        return self.request('citation-import', json.dumps(body).encode())[1]

    def test_url_import_links_existing_or_new_pdf_and_reports_reverse_edge(self):
        self.lib.fetch = Mock(return_value=(pdf(70), 'paper.pdf', {'title_en':'A Target Research Paper'}))
        body = json.dumps({'ref':'https://example.org/paper', 'ref_id':'1', 'fingerprint':self.fingerprint}).encode()
        status, result = self.request('citation-import', body)
        self.assertEqual(status, 200)
        self.assertTrue(result['new'])
        self.assertNotIn('citation_error', result)
        self.assertEqual(graph_for(self.lib, self.origin.id)['references'][0]['target'], result['id'])
        self.assertEqual(graph_for(self.lib, result['id'])['cited_by'][0]['id'], self.origin.id)
        args, kwargs = self.jobs.enqueue.call_args
        self.assertEqual(args[0].id, result['id'])
        self.assertEqual(kwargs, {'translate_after':False, 'scope':None, 'read':False, 'model':''})
        _, again = self.request('citation-import', body)
        self.assertEqual(again['id'], result['id'])
        self.assertFalse(again['new'])

    def test_direct_source_precedes_title_lookup_then_uses_verified_fallback(self):
        ref = 'https://example.org/reference.pdf'
        citation = 'Author. A Reference without an Identifier. 2025.'
        match = {'title': 'A Reference Without an Identifier', 'openAccessPdf': {'url': ref}}
        self.lib.fetch = Mock(return_value=(pdf(70), 'paper.pdf', {}))
        with patch.object(sources, 's2_search_title', return_value=match) as search, \
                patch.object(sources, '_pdf', return_value=pdf(70)) as download:
            direct = self.import_reference(ref=ref, citation_text=citation)
            self.lib.fetch.assert_called_once_with(ref)
            search.assert_not_called()
            self.lib.fetch.side_effect = sources.SourceError('PDF unavailable')
            fallback = self.import_reference(ref=ref, citation_text=citation)
            search.assert_called_once_with(citation)
            download.assert_called_once_with(ref)
        self.assertEqual(fallback['id'], direct['id'])
        self.assertNotIn('citation_error', fallback)

    def test_title_search_rejects_unverified_matches_before_downloading(self):
        with patch.object(sources, 's2_search_title', return_value={'title': 'Another Research Paper'}), \
                patch.object(sources, '_from_s2') as download:
            with self.assertRaises(sources.SourceError):
                self.import_reference(citation_text='Author. A Reference without an Identifier.')
            download.assert_not_called()
        self.jobs.enqueue.assert_not_called()

    def test_translate_choice_applies_to_links_and_local_pdf_retries(self):
        self.lib.fetch = Mock(return_value=(pdf(72), 'target.pdf', {}))
        result = self.import_reference(ref='https://example.org/target', translate=True)
        self.assertEqual(result['translation'], 'queued')
        self.assertTrue(self.jobs.enqueue.call_args.kwargs['translate_after'])
        query = '?' + urlencode({'name': 'target.pdf', 'ref_id': '1', 'fingerprint': self.fingerprint, 'translate': '1'})
        ws = self.lib.ws(result['id'])
        ws.update('paper', lambda p: p['meta'].update(pages=[{'n': 1}]))
        _, result = self.request('citation-import-pdf', pdf(72), query)
        self.assertEqual(result['translation'], 'queued')
        self.assertFalse(result['new'])
        self.assertTrue(self.jobs.enqueue.call_args.kwargs['translate_after'])

    def test_translation_status_distinguishes_active_busy_complete_and_source_only(self):
        data = pdf(72)
        target, _ = self.lib.create_from_pdf(data, 'target.pdf')
        target.update('paper', lambda p: p['meta'].update(pages=[{'n': 1}]))
        target.update('paper', lambda p: p['translation'].update(done_pages=[1]))
        self.lib.fetch = Mock(return_value=(data, 'target.pdf', {}))
        for job_type, state, expected in (
            ('translate', 'queued', 'active'),
            ('translate', 'running', 'active'),
            ('translate', 'confirm', 'active'),
            ('prepare', 'running', 'busy'),
            ('translate', 'done', 'complete'),
        ):
            with self.subTest(type=job_type, state=state):
                target.update('job', lambda j: j.update(type=job_type, state=state))
                result = self.import_reference(ref='https://example.org/target', translate=True)
                self.assertEqual(result['translation'], expected)
                self.assertFalse(result['queued'])
        self.jobs.enqueue.assert_not_called()
        for progress in ({'boundary_pending': [1]}, {'boundary_pending': [], 'en_pages': [1]}):
            target.update('paper', lambda p: p['translation'].update(progress))
            result = self.import_reference(ref='https://example.org/target', translate=True)
            self.assertEqual(result['translation'], 'queued')

    def test_uploaded_pdf_is_linked_and_changed_reference_is_not_mislinked(self):
        query = '?' + urlencode({'name':'chosen.pdf','ref_id':'1','fingerprint':self.fingerprint})
        _, result = self.request('citation-import-pdf', pdf(75), query)
        self.assertEqual(graph_for(self.lib, self.origin.id)['references'][0]['target'], result['id'])
        self.origin.update('paper', lambda p: p['references'][0].update(text='An entirely different reference.'))
        self.assertIsNone(graph_for(self.lib, self.origin.id)['references'][0]['target'])
        _, later = self.request('citation-import-pdf', pdf(76), query)
        self.assertTrue(later['new'])
        self.assertIn('citation_error', later)
        self.assertIsNotNone(self.lib.ws(later['id']))
        self.assertIsNone(graph_for(self.lib, self.origin.id)['references'][0]['target'])


if __name__ == '__main__':
    unittest.main()

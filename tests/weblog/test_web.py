import base64
import contextlib
import json
import tempfile
import threading
import types
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from easyread import engines, reader_files, server, sources
from easyread.build import build
from easyread.library import Library
from easyread.translate import prepare, translate_pages
from easyread.weblog import snapshot

TEXT = 'This is an English blog about inference infrastructure and performance. ' * 4
HTML = f'''<!doctype html><html><head><title>A blog</title>
<link rel="stylesheet" href="/style.css"><script>evil()</script></head><body>
<nav>Navigation</nav><article><h1>A blog</h1><p class="body">{TEXT}<strong>Important</strong>
<a href="../reference">link</a></p><img src="/chart.png" alt="chart">
<pre>model.run(x)</pre><math><mi>x</mi></math><svg onload="evil()"><text>vector</text></svg>
<a href="java&#10;script:evil()" onclick="evil()">danger</a><iframe src="evil"></iframe>
<p translate="no">Do not translate</p></article></body></html>'''


class WebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib = Library(Path(self.tmp.name) / 'library')
        self.asset_patch = patch.object(snapshot.Assets, 'get', return_value=None)
        self.asset_patch.start()
        self.addCleanup(self.asset_patch.stop)

    def frozen(self):
        return snapshot.freeze(BeautifulSoup(HTML, 'html.parser'), 'https://example.com/blog/post')

    def imported(self):
        with patch.object(snapshot, 'fetch', return_value=self.frozen()):
            return self.lib.import_reference('https://example.com/blog/post', 'web')[0]

    def test_structure_and_unsafe_content(self):
        html, meta, blocks = self.frozen()
        doc = BeautifulSoup(html, 'html.parser')
        self.assertEqual(meta['source_type'], 'web')
        self.assertTrue(doc.select_one('p.body strong'))
        self.assertEqual(doc.select_one('p.body a')['href'], 'https://example.com/reference')
        self.assertEqual(doc.img['src'], 'https://example.com/chart.png')
        self.assertFalse(doc.select('script, iframe, [onclick], [onload]'))
        self.assertFalse(any(a.get('href', '').startswith('java') for a in doc.find_all('a')))
        runs = ' '.join(r['en'] for b in blocks for r in b.get('web_runs', []))
        for excluded in ('Navigation', 'Do not translate', 'model.run(x)', 'vector'):
            self.assertNotIn(excluded, runs)
        self.assertTrue(any(b['type'] == 'figure' for b in blocks))
        self.assertIn('model.run(x)', html)
        self.assertTrue(doc.find('meta', attrs={'http-equiv': 'Content-Security-Policy'}))

    def test_web_import_deduplicates_and_preserves_notes(self):
        ws = self.imported()
        ws.apply_reader_ops([{'op': 'paper_note', 'body': 'my note'}])
        with patch.object(snapshot, 'fetch') as fetch:
            duplicate, fresh = self.lib.import_reference('https://example.com/blog/post#section', 'web')
        self.assertFalse(fresh)
        fetch.assert_not_called()
        self.assertEqual(duplicate.id, ws.id)
        self.assertEqual(duplicate.load('reader')['paper_note']['body'], 'my note')
        self.assertFalse((ws.root / 'source.pdf').exists())
        prepare(ws)
        with patch('easyread.reader_files.threading.Thread') as thread, \
             patch('easyread.reader_files.pdfwork.refresh_layout') as refresh_layout:
            reader_files.warm(ws.root)
            reader_files.refresh_layout(ws)
        thread.assert_not_called()
        refresh_layout.assert_not_called()
        self.assertEqual(self.lib.summary(ws)['source_type'], 'web')

    def test_auto_fallback_keeps_pdf_path_and_rejects_non_urls(self):
        html_err = sources.HtmlWithoutPdf('no PDF', (HTML.encode('utf-8'), 'text/html', 'https://example.com/blog/post'))
        with patch.object(self.lib, 'fetch', side_effect=html_err), patch.object(snapshot, 'fetch', return_value=self.frozen()) as fetch:
            ws, fresh = self.lib.import_reference('https://example.com/blog/post')
            self.assertTrue(fresh)
            self.assertEqual(ws.load('paper')['meta']['source_type'], 'web')
            self.assertEqual(fetch.call_count, 1)
        with patch.object(self.lib, 'fetch', side_effect=sources.SourceError('no PDF')), patch.object(snapshot, 'fetch') as fetch:
            for ref in ('a paper title', 'https://arxiv.org/abs/1234.56789', 'https://example.com/file.pdf'):
                with self.assertRaises(sources.SourceError):
                    self.lib.import_reference(ref)
            fetch.assert_not_called()
        with patch.object(self.lib, 'fetch', return_value=(b'%PDF test', 'test.pdf', {})), patch.object(self.lib, 'create_from_pdf', return_value=(ws, False)) as create:
            self.lib.import_reference('https://example.com/paper')
            create.assert_called_once()

    def test_mocked_end_to_end_html_and_pdf_url_routing(self):
        article_url = 'https://blog.example.org/posts/kv-cache'
        pdf_url = 'https://papers.example.org/paper.pdf'

        def fake_get(url, *args, **kwargs):
            if url == article_url:
                return HTML.encode('utf-8'), 'text/html; charset=utf-8', article_url
            if url == pdf_url:
                return b'%PDF-1.4\n%fake pdf bytes\n', 'application/pdf', pdf_url
            raise sources.SourceError(f'unexpected {url}')

        with patch.object(sources, '_get', side_effect=fake_get):
            web_ws, web_fresh = self.lib.import_reference(article_url)
            pdf_ws, pdf_fresh = self.lib.import_reference(pdf_url)

        self.assertTrue(web_fresh)
        self.assertTrue(pdf_fresh)
        items = {item['id']: item for item in self.lib.list()}
        self.assertEqual(items[web_ws.id]['source_type'], 'web')
        self.assertEqual(items[web_ws.id]['title_en'], 'A blog')
        self.assertTrue(items[web_ws.id]['thumb'].endswith('/pages/web-cover.webp'))
        self.assertEqual(items[pdf_ws.id]['source_type'], 'pdf')
        self.assertTrue((pdf_ws.root / 'source.pdf').is_file())
        self.assertTrue((web_ws.root / 'source.html').is_file())
        paper = web_ws.load('paper')
        self.assertEqual(paper['meta']['source_type'], 'web')
        self.assertTrue(any(b.get('web_runs') for b in paper['blocks']))

    def test_huggingface_space_share_link_uses_static_iframe(self):
        share_url = 'https://huggingface.co/spaces/demo-org/static_note'
        iframe_url = 'https://demo-org-static-note.static.hf.space/index.html'
        outer = f'<!doctype html><html><head><title>HF Space</title></head><body><iframe src="{iframe_url}"></iframe></body></html>'

        def fake_get(url, *args, **kwargs):
            if url == share_url:
                return outer.encode('utf-8'), 'text/html', share_url
            if url == iframe_url:
                return HTML.encode('utf-8'), 'text/html', iframe_url
            raise sources.SourceError(f'unexpected {url}')

        with patch.object(sources, '_get', side_effect=fake_get):
            html, meta, blocks = snapshot.fetch(share_url)
        self.assertEqual(meta['url'], share_url)
        self.assertEqual(meta['source'], share_url)
        self.assertTrue(any(b.get('web_runs') for b in blocks))
        self.assertIn('Important', html)

    def test_dynamic_shell_renders_before_freezing(self):
        with patch.object(snapshot.sources, '_get', return_value=(b'<html><body><div id="root"></div><script src="app.js"></script></body></html>', 'text/html', 'https://example.com/blog')), patch.object(snapshot, 'render', return_value=HTML) as render:
            html, _, blocks = snapshot.fetch('https://example.com/blog')
        render.assert_called_once()
        self.assertGreater(len(blocks), 2)

    def test_translation_is_atomic_retryable_and_keeps_dom(self):
        ws = self.imported()
        ws.update('paper', lambda p: p.update(glossary=[{'en': 'inference', 'zh': 'suy luận'}]))
        before = (ws.root / 'source.html').read_bytes()
        cfg = {'engine': 'test', 'target': 'vi', 'translation_extra': 'Keep technical acronyms', 'custom_prompt': 'Use concise academic Vietnamese'}
        runs = {r['id']: 'Bản dịch tiếng Việt' for b in ws.load('paper')['blocks'] for r in b.get('web_runs', []) if any(c.isalpha() for c in r['en'])}
        seen_prompts = []

        def fake_run(ecfg, prompt, *args, **kwargs):
            seen_prompts.append(prompt)
            return '{}' if len(seen_prompts) == 1 else json.dumps(runs)

        with patch.object(engines, 'run', side_effect=fake_run) as run, \
             patch('easyread.sentence_repair.settle', side_effect=AssertionError('Boundary repair must not run on web articles')):
            self.assertEqual(translate_pages(ws, cfg, [1], threading.Event(), lambda *a: None), {})
            self.assertEqual(run.call_count, 2)
        self.assertIn('Vietnamese', seen_prompts[0])
        self.assertIn('Keep technical acronyms', seen_prompts[0])
        self.assertIn('Use concise academic Vietnamese', seen_prompts[0])
        self.assertIn('inference -> suy luận', seen_prompts[0])
        paper = ws.load('paper')
        self.assertEqual(paper['meta']['target'], 'vi')
        self.assertEqual(paper['translation']['en_pages'], [])
        self.assertTrue(any(b.get('zh') for b in paper['blocks']))
        self.assertEqual((ws.root / 'source.html').read_bytes(), before)
        with patch.object(engines, 'run', return_value='{}'):
            self.assertIn(1, translate_pages(ws, cfg, [1], threading.Event(), lambda *a: None))
        self.assertEqual(ws.load('paper'), paper)
        cancelled = threading.Event(); cancelled.set()
        with self.assertRaises(engines.Cancelled):
            translate_pages(ws, cfg, [1], cancelled, lambda *a: None)
        with patch.object(engines, 'run') as run:
            translate_pages(ws, cfg, [1], threading.Event(), lambda *a: None, read=True)
        run.assert_not_called()

    def test_offline_export_contains_snapshot(self):
        ws = self.imported()
        exported = build(ws).read_text(encoding='utf-8')
        self.assertIn('web_snapshot', exported)
        self.assertIn('webSnapshot', exported)
        self.assertNotIn('<script src="/web/', exported)
        self.assertNotIn('href="/web/css/', exported)

    def test_server_import_url_reader_state_and_source_html(self):
        article_url = 'https://blog.example.org/posts/notes'
        pdf_link_blog = 'https://blog.example.org/posts/with-slides'
        pdf_url = 'https://papers.example.org/sample.pdf'
        html_with_pdf_link = HTML.replace('</article>', '<a href="/slides.pdf">slides</a></article>')

        def fake_get(url, *args, **kwargs):
            if url == article_url:
                return HTML.encode('utf-8'), 'text/html; charset=utf-8', article_url
            if url == pdf_link_blog:
                return html_with_pdf_link.encode('utf-8'), 'text/html; charset=utf-8', pdf_link_blog
            if url == pdf_url:
                return b'%PDF-1.4\n%fake pdf\n', 'application/pdf', pdf_url
            raise sources.SourceError(f'unexpected {url}')

        queued = []
        fake_jobs = types.SimpleNamespace(
            enqueue=lambda ws, **kw: queued.append((ws.id, kw)),
            small_status=lambda *a: [],
        )
        fake_app = types.SimpleNamespace(
            token='test-token',
            lib=self.lib,
            jobs=fake_jobs,
            location=types.SimpleNamespace(
                status='idle',
                request=lambda *a: contextlib.nullcontext(),
                marker=types.SimpleNamespace(other_device=lambda: False),
            ),
        )

        class TestHandler(server.Handler):
            app = fake_app

            def log_message(self, *args):
                pass

        srv = ThreadingHTTPServer(('127.0.0.1', 0), TestHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f'http://127.0.0.1:{srv.server_port}'

        def post(path, body):
            req = urllib.request.Request(
                base + path,
                json.dumps(body).encode('utf-8'),
                {'Content-Type': 'application/json', 'X-Token': 'test-token'},
            )
            with urllib.request.urlopen(req, timeout=5) as res:
                return json.loads(res.read().decode('utf-8'))

        with patch.object(sources, '_get', side_effect=fake_get), \
             patch('easyread.server.config.load', return_value={'engine': 'none'}):
            web_res = post('/api/import-url', {'ref': article_url, 'kind': 'auto', 'translate': True, 'scope': 'range:1-2'})
            explicit_web = post('/api/import-url', {'ref': pdf_link_blog, 'kind': 'web', 'translate': False})
            pdf_res = post('/api/import-url', {'ref': pdf_url, 'kind': 'auto', 'translate': False})

            with urllib.request.urlopen(base + f'/api/p/{web_res["id"]}/state', timeout=5) as res:
                state = json.loads(res.read().decode('utf-8'))
            with urllib.request.urlopen(base + f'/p/{web_res["id"]}/source.html', timeout=5) as res:
                ctype = res.headers.get('Content-Type')
                snapshot_html = res.read().decode('utf-8')

        self.assertEqual(queued[0][0], web_res['id'])
        self.assertEqual(queued[0][1]['scope'], 'all')
        self.assertEqual(state['paper']['meta']['source_type'], 'web')
        self.assertTrue(any(b.get('web_runs') for b in state['paper']['blocks']))
        self.assertEqual(ctype, 'text/html; charset=utf-8')
        self.assertIn('Content-Security-Policy', snapshot_html)
        self.assertEqual(self.lib.summary(self.lib.ws(explicit_web['id']))['source_type'], 'web')
        self.assertEqual(self.lib.summary(self.lib.ws(pdf_res['id']))['source_type'], 'pdf')

    def test_offline_export_handles_svg_and_long_external_srcs_and_escapes_style_close(self):
        from bs4 import BeautifulSoup
        from easyread import build, sources
        from easyread.weblog import snapshot

        long_svg = 'data:image/svg+xml;base64,' + base64.b64encode(b'<svg>' + b'a' * 300 + b'</svg>').decode()
        long_https = 'https://cdn.example.com/' + ('img/' * 70) + 'hero.png'
        raw_html = (
            f'<html><head><style>body{{color:red}}/*</style><meta http-equiv="refresh" content="0;url=https://evil.test">*/</style></head>'
            f'<body><article><p>{TEXT}</p>'
            f'<img src="{long_svg}" alt="SVG diagram"><img src="{long_https}" alt="External diagram"></article></body></html>'
        ).encode('utf-8')
        soup = BeautifulSoup(raw_html, 'html.parser')
        assets = snapshot.Assets()
        assets.get = lambda _u: None
        html, meta, blocks = snapshot.freeze(soup, 'https://example.com/2026.04010/post', assets=assets)
        self.assertNotIn('</style><meta', html)

        ws, fresh = self.lib.create_from_pdf(b'%PDF-1.4\n%%EOF\n', 'seed.pdf')
        self.assertTrue(fresh)
        # Write a web paper directly containing the non-extracted long data:image/svg+xml and https:// figure srcs
        (ws.root / 'source.html').write_text(html, encoding='utf-8')
        meta['source_type'] = 'web'
        ws.update('paper', lambda p: p.update(meta=meta, blocks=blocks, translation={'done_pages': [1], 'en_pages': [1]}))

        out = build.build(ws, lang='en')
        exported = out.read_text(encoding='utf-8')
        self.assertIn(long_svg, exported)
        self.assertIn(long_https, exported)
        self.assertNotIn('</style><meta', exported)

        # sources.fetch should propagate HtmlWithoutPdf even if URL path contains \d{4}\.\d{4,5}
        def html_only(_url, *_args, **_kwargs):
            return (b'<html><body><p>Plain article</p></body></html>', 'text/html', 'https://example.com/2026.04010/post')

        with patch.object(sources, '_get', side_effect=html_only):
            with self.assertRaises(sources.HtmlWithoutPdf):
                sources.fetch('https://example.com/2026.04010/post', web=True)


if __name__ == '__main__':
    unittest.main()

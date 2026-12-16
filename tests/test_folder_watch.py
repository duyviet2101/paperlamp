import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

from easyread.bulk import folder, folder_files, runner
from easyread.bulk.folder_watch import FolderWatch
from easyread.library import Library
from easyread.server import App, Handler


def _pdf_bytes(text: str) -> bytes:
    body = f"%PDF-1.4\n1 0 obj << /Title ({text}) >> endobj\n%%EOF\n".encode("utf-8")
    return body


class FolderWatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "论文"
        for rel, text in [
            ("a.pdf", "a"),
            ("CV/YOLO/b.pdf", "b"),
            ("CV/c.PDF", "c"),
            ("CV/notes.txt", ""),
            (".hidden/d.pdf", "d"),
            ("NLP/copy-of-a.pdf", "a"),
        ]:
            p = self.src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(_pdf_bytes(text) if rel.lower().endswith(".pdf") else b"x")

    def test_folders_become_categories(self):
        snap = folder.read(str(self.src))
        got = {e.pdf.name: e.cats for e in snap.entries}
        self.assertEqual(
            got,
            {"a.pdf": ["论文"], "b.pdf": ["论文/CV/YOLO"], "c.PDF": ["论文/CV"], "copy-of-a.pdf": ["论文/NLP"]},
        )
        self.assertEqual(snap.collections, ["论文", "论文/CV", "论文/CV/YOLO", "论文/NLP"])

    def test_missing_folder(self):
        with self.assertRaises(ValueError):
            folder.read(str(self.root / "nope"))

    def test_project_scan_distinguishes_pending_error_and_empty(self):
        app = MagicMock()
        app.lib = Library(self.root / "library")
        with patch("easyread.bulk.folder_watch.config.HOME", self.root):
            watch = FolderWatch(app)
        project = self.root / "Attention"
        project.mkdir()
        source = project / "attention.pdf"
        source.write_bytes(b"%PDF unfinished")
        watch.configure_project(str(project), True)
        (key,) = watch._roots()

        def state():
            return watch.projects()[0]["scan"]["state"]

        self.assertEqual(state(), "scanning")
        watch._scan(key)
        self.assertEqual(state(), "scanning")
        watch._scan(key)
        self.assertEqual(state(), "error")
        self.assertIn(source.name, watch.projects()[0]["scan"]["message"])

        data = _pdf_bytes("Attention")
        existing, _ = app.lib.create_from_pdf(data, source.name)
        source.write_bytes(data)
        watch._scan(key)
        self.assertEqual(state(), "scanning")
        watch._scan(key)
        self.assertEqual(state(), "ready")
        self.assertEqual(watch.projects()[0]["papers"], [existing.id])

        source.unlink()
        watch._scan(key)
        self.assertEqual(state(), "ready")
        self.assertEqual(watch.projects()[0]["papers"], [])

    def test_folder_auto_translate_works_without_local_path_and_on_join(self):
        app = MagicMock()
        app.lib = Library(self.root / "lib2")
        with (
            patch("easyread.bulk.folder_watch.config.HOME", self.root),
            patch("easyread.bulk.folder_watch.config.load", return_value={"engine": "codex"}),
        ):
            watch = FolderWatch(app)
            watch.configure_project("", False, auto_translate=True, category="精读")
            self.assertEqual(len(watch.projects()), 1)
            self.assertEqual(watch.projects()[0]["path"], "")
            self.assertTrue(watch.projects()[0]["auto_translate"])
            ws, _ = app.lib.create_from_pdf(_pdf_bytes("hello"), "hello.pdf")
            self.assertTrue(watch.maybe_translate_joined(ws, {"精读"}))
            app.jobs.enqueue.assert_called_once_with(ws, translate_after=True, scope=None)
            watch.configure_project("", False, auto_translate=False, category="精读")
            self.assertEqual(watch.projects(), [])

    def test_translate_existing_queues_files_already_in_folder(self):
        app = MagicMock()
        app.lib = Library(self.root / "lib5")
        folder_dir = self.root / "Pack"
        folder_dir.mkdir()
        for name in ("todo", "finished", "deleted"):
            (folder_dir / f"{name}.pdf").write_bytes(_pdf_bytes(name))
        with (
            patch("easyread.bulk.folder_watch.config.HOME", self.root),
            patch("easyread.bulk.folder_watch.config.load", return_value={"engine": "codex"}),
        ):
            watch = FolderWatch(app)
            watch.configure_project(str(folder_dir), True, auto_translate=True, category="Pack")
            (key,) = watch._roots()
            translated = lambda: [c.args[0].id for c in app.jobs.enqueue.call_args_list if c.kwargs["translate_after"]]
            watch._scan(key)
            watch._scan(key)
            members = dict(watch._roots()[key]["members"])
            self.assertEqual(len(members), 3)
            self.assertEqual(watch.projects()[0]["files"], {pid: name for name, pid in members.items()})
            self.assertEqual(translated(), [])  # Default: only PDFs added later.

            def finish(paper):
                paper.setdefault("meta", {})["pages"] = [{"n": 1}]
                paper["translation"] = {"done_pages": [1]}
                return paper

            app.lib.ws(members["finished.pdf"]).update("paper", finish)
            shutil.rmtree(app.lib.root / members["deleted.pdf"])
            # The switch is already on: the explicit choice must still work.
            watch.configure_project(str(folder_dir), True, auto_translate=True, category="Pack", translate_existing=True)
            watch._scan(key)
            watch._scan(key)
            self.assertEqual(translated(), [members["todo.pdf"]])
            self.assertIsNone(app.lib.ws(members["deleted.pdf"]))

    def test_translate_existing_on_first_link(self):
        app = MagicMock()
        app.lib = Library(self.root / "lib6")
        folder_dir = self.root / "Fresh"
        folder_dir.mkdir()
        (folder_dir / "one.pdf").write_bytes(_pdf_bytes("one"))
        with patch("easyread.bulk.folder_watch.config.HOME", self.root):
            watch = FolderWatch(app)
            watch.configure_project(str(folder_dir), True, auto_translate=True, category="Fresh", translate_existing=True)
            (key,) = watch._roots()
            watch._scan(key)
            watch._scan(key)
            app.jobs.enqueue.assert_called_once()
            self.assertTrue(app.jobs.enqueue.call_args.kwargs["translate_after"])

    def test_linked_folder_syncs_first_level_subfolders_and_cascades_rename(self):
        app = MagicMock()
        app.lib = Library(self.root / "lib3")
        with (
            patch("easyread.bulk.folder_watch.config.HOME", self.root),
            patch("easyread.bulk.folder_watch.config.load", return_value={"engine": "codex"}),
        ):
            watch = FolderWatch(app)
            weekly = self.root / "Weekly"
            (weekly / "2026-10").mkdir(parents=True)
            (weekly / "2026-11" / "extra").mkdir(parents=True)
            (weekly / "2026-12").mkdir(parents=True)
            (weekly / "root.pdf").write_bytes(_pdf_bytes("root"))
            (weekly / "2026-10" / "oct.pdf").write_bytes(_pdf_bytes("oct"))
            (weekly / "2026-11" / "extra" / "nov.pdf").write_bytes(_pdf_bytes("nov"))

            watch.configure_project(str(weekly), True, auto_translate=True, category="Weekly Papers")
            self.assertEqual(
                watch.projects()[0]["subcategories"],
                ["Weekly Papers/2026-10", "Weekly Papers/2026-11", "Weekly Papers/2026-12"],
            )
            self.assertTrue(watch.should_auto_translate(["Weekly Papers/2026-10"]))
            self.assertTrue(watch.should_auto_translate(["Weekly Papers/2026-10/deep"]))

            (key,) = watch._roots()
            watch._scan(key)
            watch._scan(key)
            members = watch._roots()[key]["members"]
            by_id = {ws.id: ws for ws in app.lib.all()}
            by_rel = {rel: by_id[pid].load("item")["tags"] for rel, pid in members.items()}
            self.assertEqual(by_rel["root.pdf"], ["Weekly Papers"])
            self.assertEqual(by_rel["2026-10/oct.pdf"], ["Weekly Papers/2026-10"])
            self.assertEqual(by_rel["2026-11/extra/nov.pdf"], ["Weekly Papers/2026-11"])

            watch.move_categories("Weekly Papers", "Reading List")
            self.assertEqual(watch.projects()[0]["category"], "Reading List")
            self.assertEqual(
                watch.projects()[0]["subcategories"],
                ["Reading List/2026-10", "Reading List/2026-11", "Reading List/2026-12"],
            )

            watch.move_categories("Reading List", None)
            self.assertEqual(watch.projects(), [])

    def test_bulk_watch_configure_and_symlink_rejection(self):
        app = MagicMock()
        app.lib = Library(self.root / "lib4")
        with patch("easyread.bulk.folder_watch.config.HOME", self.root):
            watch = FolderWatch(app)
            watch_dir = (self.root / "Watched").resolve()
            watch_dir.mkdir()
            watch.configure(str(watch_dir), True, link=True, keep_filename=True)
            self.assertEqual(watch.options(str(watch_dir)), {"link": True, "keep_filename": True})
            nested = watch_dir / "nested"
            nested.mkdir()
            with self.assertRaises(ValueError):
                watch.configure(str(nested), True, link=False, keep_filename=False)
            watch.configure(str(watch_dir), False, link=False, keep_filename=False)
            self.assertIsNone(watch.options(str(watch_dir)))

            outside = self.root / "outside.pdf"
            outside.write_bytes(_pdf_bytes("outside"))
            sym = watch_dir / "link.pdf"
            os.symlink(outside, sym)
            _, files = folder_files.walk(watch_dir)
            self.assertEqual(files, {})
            with self.assertRaises(ValueError):
                folder_files.checked_path(watch_dir, sym)

    def test_http_endpoints_and_auto_translate_on_join(self):
        lib_dir = self.root / "http-lib"
        lib_dir.mkdir()
        watch_dir = self.root / "http-watch"
        (watch_dir / "SubA").mkdir(parents=True)
        (watch_dir / "SubA" / "paper.pdf").write_bytes(_pdf_bytes("http-paper"))

        cfg = {"library_dir": str(lib_dir), "engine": "codex", "codex": {"model": ""}}
        with (
            patch("easyread.bulk.folder_watch.config.HOME", self.root),
            patch("easyread.server.config.load", return_value=cfg),
            patch("easyread.bulk.folder_watch.config.load", return_value=cfg),
        ):
            app = App(cfg)
            app.jobs.enqueue = MagicMock()

            class TestHandler(Handler):
                pass

            TestHandler.app = app
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            self.addCleanup(httpd.shutdown)
            self.addCleanup(httpd.server_close)

            def req(method, path, body=None, raw=False):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                headers = {"Host": f"127.0.0.1:{port}"}
                if method == "POST":
                    headers["X-Token"] = app.token
                payload = body
                if body is not None and not raw:
                    payload = json.dumps(body).encode("utf-8")
                    headers["Content-Type"] = "application/json"
                conn.request(method, path, body=payload, headers=headers)
                resp = conn.getresponse()
                data = json.loads(resp.read().decode("utf-8"))
                conn.close()
                return resp.status, data

            code, data = req("GET", "/api/library")
            self.assertEqual(code, 200)
            self.assertEqual(data["projects"], [])

            code, data = req(
                "POST",
                "/api/library/project-folder",
                {"path": str(watch_dir), "enabled": True, "auto_translate": True, "category": "Inbox"},
            )
            self.assertEqual(code, 200)
            self.assertTrue(data["id"])

            code, data = req("GET", "/api/library")
            self.assertEqual(code, 200)
            self.assertEqual(len(data["projects"]), 1)
            self.assertEqual(data["projects"][0]["category"], "Inbox")
            self.assertEqual(data["projects"][0]["subcategories"], ["Inbox/SubA"])

            # Import a PDF with ?category=Inbox&translate=0 -> adds category without forcing translate
            code, imported = req(
                "POST",
                "/api/import?translate=0&category=Inbox&name=manual.pdf",
                _pdf_bytes("manual-paper"),
                raw=True,
            )
            self.assertEqual(code, 200)
            ws = app.lib.ws(imported["id"])
            self.assertIn("Inbox", (ws.load("item") or {}).get("tags", []))

            # Adding an auto-translate category via /api/p/<id>/item triggers enqueue
            ws2, _ = app.lib.create_from_pdf(_pdf_bytes("join-paper"), "join.pdf")
            app.jobs.enqueue.reset_mock()
            # Renaming a category sends auto_translate=False and must NOT enqueue translation
            code, item = req("POST", f"/api/p/{ws2.id}/item", {"tags": ["Inbox"], "auto_translate": False})
            self.assertEqual(code, 200)
            self.assertNotIn("auto_translate", item)
            app.jobs.enqueue.assert_not_called()

            ws3, _ = app.lib.create_from_pdf(_pdf_bytes("join-paper-2"), "join2.pdf")
            code, item = req("POST", f"/api/p/{ws3.id}/item", {"add_category": "Inbox"})
            self.assertEqual(code, 200)
            self.assertIn("Inbox", item["tags"])
            self.assertEqual(app.jobs.enqueue.call_count, 1)
            self.assertEqual(app.jobs.enqueue.call_args.args[0].id, ws3.id)
            self.assertEqual(app.jobs.enqueue.call_args.kwargs, {"translate_after": True, "scope": None})

            # Move category via /api/library/project-category
            code, res = req("POST", "/api/library/project-category", {"source": "Inbox", "target": "Reading"})
            self.assertEqual(code, 200)
            self.assertTrue(res["ok"])
            code, data = req("GET", "/api/library")
            self.assertEqual(data["projects"][0]["category"], "Reading")

            # Bulk watch configure & scan returns watch options
            bulk_dir = self.root / "bulk-watch"
            bulk_dir.mkdir()
            (bulk_dir / "b.pdf").write_bytes(_pdf_bytes("bulk"))
            code, _ = req(
                "POST",
                "/api/migrate/watch",
                {"path": str(bulk_dir), "enabled": True, "link": True, "keep_filename": False},
            )
            self.assertEqual(code, 200)
            code, scan = req("POST", "/api/migrate/scan", {"source": "folder", "path": str(bulk_dir)})
            self.assertEqual(code, 200)
            self.assertEqual(scan["watch"], {"link": True, "keep_filename": False})


if __name__ == "__main__":
    unittest.main()

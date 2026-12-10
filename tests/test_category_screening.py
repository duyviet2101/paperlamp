"""Tests for Batch 7 AI category suggestions, criteria screening, and durable similar-paper filing."""
import contextlib
import json
import tempfile
import threading
import time
import types
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from easyread import category_match, category_suggestions, engines, server, similar_papers, similar_tasks
from easyread.library import Library
from easyread.store import SCHEMA, Workspace, empty_discussion, empty_reader, now_iso, write_json_atomic


def _make_paper(lib: Library, pid: str, title: str, abstract: str, blocks=None, tags=None, ai_indexed=True) -> Workspace:
    ws = Workspace(lib.root / pid)
    ws.root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(ws.paper_path, {
        "schema": SCHEMA,
        "meta": {"title_en": title, "abstract_en": abstract, "page_count": 1, "pages": [{"n": 1}]},
        "blocks": blocks or [{"id": "b1", "type": "para", "page": 1, "en": abstract, "zh": ""}],
        "glossary": [],
        "references": [],
        "translation": {"done_pages": [1], "en_pages": [1]},
    })
    write_json_atomic(ws.reader_path, empty_reader())
    write_json_atomic(ws.discussion_path, empty_discussion())
    write_json_atomic(ws.item_path, {
        "added": now_iso(),
        "tags": list(tags or []),
        "status": "unread",
        "starred": False,
        "ai_indexed": ai_indexed,
    })
    return ws


class CategoryScreeningTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib = Library(Path(self.tmp.name) / "library")
        self.p1 = _make_paper(
            self.lib, "paper1111111", "Agentic Traffic Simulation",
            "We simulate urban traffic agents with large language models on real road networks.",
            blocks=[
                {"id": "b1", "type": "para", "page": 1, "en": "We evaluate our model on WMT14 English-German translation and achieve 28.4 BLEU."},
                {"id": "b2", "type": "references", "page": 2, "en": "References"},
                {"id": "b3", "type": "para", "page": 2, "en": "Prior work also studied WMT14 English-German."},
            ],
            tags=["ABM"],
        )
        self.p2 = _make_paper(
            self.lib, "paper2222222", "Multi-Agent Mobility Planning",
            "Large language model agents coordinate travel demand and route choice in cities.",
        )
        self.p3 = _make_paper(
            self.lib, "paper3333333", "Quantum Compiler Passes",
            "Circuit optimization for superconducting qubits.",
        )
        self.p4 = _make_paper(
            self.lib, "paper4444444", "Private Notes Paper",
            "Excluded from AI index.",
            ai_indexed=False,
        )

    def test_store_patch_item_ai_indexed_and_add_category(self):
        self.p2.patch_item({"ai_indexed": False})
        self.assertFalse(self.p2.load("item")["ai_indexed"])
        with self.assertRaises(ValueError):
            self.p2.patch_item({"ai_indexed": "yes"})
        self.p2.patch_item({"add_category": "Mobility"})
        self.p2.patch_item({"add_category": "Mobility"})
        self.assertEqual(self.p2.load("item")["tags"], ["Mobility"])
        with self.assertRaises(ValueError):
            self.p2.patch_item({"add_category": "Mobility", "tags": []})
        with self.assertRaises(ValueError):
            self.p2.patch_item({"add_category": "   "})

    def test_category_suggestions_suggest_resolve_and_after_translation(self):
        prompts = []

        def fake_run(ecfg, prompt, *args, **kwargs):
            prompts.append(prompt)
            return json.dumps({
                "suggestions": [
                    {"name": "ABM", "reason": "Duplicate of already_filed"},
                    {"name": "Mô phỏng giao thông", "reason": "Liên quan đến tác tử giao thông"},
                    {"name": "LLM Agents", "reason": "Dùng mô hình ngôn ngữ lớn"},
                ]
            }, ensure_ascii=False)

        with patch("easyread.category_suggestions.prefs.load", return_value={"library": {"cats": ["ABM", "LLM Agents"]}, "ui": {"features": {"category_suggestions": True}}}), \
             patch("easyread.category_suggestions.i18n.lang", return_value="vi"), \
             patch("easyread.category_suggestions.chat_models.engine_cfg", return_value=({"engine": "openai", "openai": {}}, {})), \
             patch.object(engines, "run", side_effect=fake_run):
            review = category_suggestions.suggest(self.lib, self.p1)

        self.assertEqual(review["state"], "pending")
        self.assertEqual([o["name"] for o in review["options"]], ["Mô phỏng giao thông", "LLM Agents"])
        self.assertIn("Vietnamese", prompts[0])

        res = category_suggestions.resolve(self.p1, {"id": review["id"], "categories": ["LLM Agents"]})
        self.assertEqual(res["tags"], ["ABM", "LLM Agents"])
        self.assertEqual(self.p1.load("item")["category_review"]["state"], "done")
        with self.assertRaises(ValueError):
            category_suggestions.resolve(self.p1, {"id": review["id"], "categories": ["ABM"]})

        # after_translation respects feature toggle
        with patch("easyread.category_suggestions.prefs.load", return_value={"ui": {"features": {"category_suggestions": False}}}), \
             patch.object(category_suggestions, "suggest") as mock_suggest:
            category_suggestions.after_translation(self.lib, self.p2, {"engine": "openai"}, threading.Event(), [1], {})
            mock_suggest.assert_not_called()

    def test_category_match_verifies_verbatim_quote_and_excludes_references(self):
        self.assertEqual(category_match.analyze(self.p4, {"rule": "Any rule"}), {"status": "excluded"})
        with self.assertRaises(ValueError):
            category_match.analyze(self.p1, {"rule": "   "})

        with patch("easyread.category_match.chat_models.engine_cfg", return_value=({"engine": "openai", "openai": {}}, {})), \
             patch.object(engines, "run", return_value=json.dumps({
                 "match": True,
                 "source": 1,
                 "quote": "achieve 28.4 BLEU.",
             })):
            hit = category_match.analyze(self.p1, {"rule": "Reports WMT14 English-German BLEU"})
        self.assertEqual(hit, {"status": "match", "quote": "achieve 28.4 BLEU.", "anchor": "b1", "page": 1})

        # Fabricated quote must be rejected
        with patch("easyread.category_match.chat_models.engine_cfg", return_value=({"engine": "openai", "openai": {}}, {})), \
             patch.object(engines, "run", return_value=json.dumps({
                 "match": True,
                 "source": 1,
                 "quote": "hallucinated sentence not in paper",
             })):
            with self.assertRaises(ValueError):
                category_match.analyze(self.p1, {"rule": "Reports BLEU"})

        # References section text is excluded from excerpts
        excerpts = category_match._excerpts(self.p1, "WMT14")
        self.assertFalse(any("Prior work also studied" in row["text"] for row in excerpts))

    def test_similar_tasks_end_to_end_and_http_routes(self):
        tasks = similar_tasks.SimilarTasks(self.lib)
        self.addCleanup(tasks.worker.shutdown, wait=True)

        def fake_find(cfg, seed, note, candidates, cancel=None, folders=(), suggest=False):
            matched = [pid for pid in candidates if pid == self.p2.id]
            return matched, ("Giao thông LLM" if suggest else "")

        fake_jobs = types.SimpleNamespace(similar=tasks, small_status=lambda *a: [])
        fake_app = types.SimpleNamespace(
            token="test-token",
            lib=self.lib,
            jobs=fake_jobs,
            location=types.SimpleNamespace(
                status="idle",
                request=lambda *a: contextlib.nullcontext(),
                marker=types.SimpleNamespace(other_device=lambda: False),
            ),
        )

        class TestHandler(server.Handler):
            app = fake_app

            def log_message(self, *args):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_port}"

        def post(path, body):
            req = urllib.request.Request(
                base + path,
                json.dumps(body).encode("utf-8"),
                {"Content-Type": "application/json", "X-Token": "test-token"},
            )
            with urllib.request.urlopen(req, timeout=5) as res:
                return json.loads(res.read().decode("utf-8"))

        with patch("easyread.similar_tasks.chat_models.engine_cfg", return_value=({"engine": "openai", "openai": {}}, {})), \
             patch.object(similar_papers, "find_matches", side_effect=fake_find):
            started = post("/api/library/similar", {"focus": self.p1.id, "note": "traffic agents", "folders": ["ABM"]})
            tid = started["id"]
            for _ in range(50):
                listing = json.loads(urllib.request.urlopen(base + "/api/library/similar", timeout=5).read().decode("utf-8"))["tasks"]
                row = next((t for t in listing if t["id"] == tid), None)
                if row and row["state"] == "ready":
                    break
                time.sleep(0.05)
            self.assertIsNotNone(row)
            self.assertEqual(row["state"], "ready")
            self.assertEqual(row["matches"], [self.p2.id])
            self.assertEqual(row["suggested_folder"], "Giao thông LLM")

            rec = post("/api/library/similar/recommend", {"id": tid, "folders": ["ABM"]})
            self.assertEqual(rec["folder"], "Giao thông LLM")

            filed = post("/api/library/similar/file", {"id": tid, "folder": "Giao thông LLM", "papers": [self.p2.id]})
            self.assertTrue(filed["ok"])
            self.assertIn("Giao thông LLM", self.p1.load("item")["tags"])
            self.assertIn("Giao thông LLM", self.p2.load("item")["tags"])
            self.assertNotIn("Giao thông LLM", self.p3.load("item")["tags"])
            listing_after = json.loads(urllib.request.urlopen(base + "/api/library/similar", timeout=5).read().decode("utf-8"))["tasks"]
            self.assertEqual(listing_after, [])

        # Verify /api/p/<id>/match-category route works over HTTP
        with patch("easyread.category_match.chat_models.engine_cfg", return_value=({"engine": "openai", "openai": {}}, {})), \
             patch.object(engines, "run", return_value=json.dumps({"match": False})):
            mres = post(f"/api/p/{self.p1.id}/match-category", {"rule": "Uses quantum circuits"})
        self.assertEqual(mres, {"status": "no_match"})

        # Verify interrupted running task reloads as retryable error
        broken_id = "interrupted123"
        write_json_atomic(tasks.folder / f"{broken_id}.json", {
            "id": broken_id, "focus": self.p1.id, "state": "running",
            "matches": [], "note": "", "at": now_iso(), "done": 0, "scan": [self.p2.id],
        })
        reloaded = similar_tasks.SimilarTasks(self.lib)
        self.addCleanup(reloaded.worker.shutdown, wait=True)
        self.assertEqual(reloaded.tasks[broken_id]["state"], "error")
        self.assertTrue(reloaded.delete({"id": broken_id})["ok"])
        self.assertNotIn(broken_id, reloaded.tasks)

    def test_cli_translate_invokes_after_translation_hook(self):
        from easyread import cli

        ws, _ = self.lib.create_from_pdf(b"%PDF-1.4\n%%EOF\n", "cli-hook.pdf")
        ws.update("paper", lambda p: p["meta"].update(pages=[{"n": 1}]))
        args = type("Args", (), {"id": ws.id, "pages": None})()
        with (
            patch.object(cli, "find", return_value=ws),
            patch.object(cli, "lib", return_value=self.lib),
            patch.object(cli, "running_server", return_value=None),
            patch("easyread.translate.translate_pages", return_value={}),
            patch("easyread.category_suggestions.after_translation") as hook,
        ):
            cli.cmd_translate(args)
        hook.assert_called_once()
        self.assertIs(hook.call_args.args[1], ws)
        self.assertEqual(hook.call_args.args[4], [1])
        self.assertEqual(hook.call_args.args[5], {})


if __name__ == "__main__":
    unittest.main()

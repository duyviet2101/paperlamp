import io
import json
import tempfile
import threading
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from easyread import chat, chat_store, cli_models, config, settings_api
from easyread.library import Library
from easyread.server import Handler
from easyread.store import write_json_atomic


class Batch5Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = Library(self.root / "library")
        cfg = patch.object(config, "CONFIG_PATH", self.root / "config.json")
        cfg.start()
        self.addCleanup(cfg.stop)

    def paper(self, title, *blocks):
        ws, _ = self.lib.create_from_pdf(b"%PDF " + title.encode(), title + ".pdf", {"title_en": title})
        ws.update("paper", lambda p: p.update(blocks=[
            {"id": f"p1-{i}", "page": 1, "type": "para", "en": text} for i, text in enumerate(blocks)
        ]))
        return ws

    def handler(self, path):
        req = Handler.__new__(Handler)
        req.path = path
        req.app = SimpleNamespace(lib=self.lib, location=SimpleNamespace(status="idle"))
        req.wfile = io.BytesIO()
        req.send_response = req.send_header = req.end_headers = req._json = Mock()
        return req

    def test_focused_prompt_excludes_distant_passages_in_every_style(self):
        ws = self.paper("Focus", "selected condition", *(f"nearby {i}" for i in range(6)), "distant finding")
        question = [{"role": "user", "content": "Explain"}]
        for style in ("standard", "ste100", "xray"):
            with self.subTest(style=style):
                focused = chat.prompt(ws, question, "p1-0", "", "codex", answer_style=style, context_scope="selection")
                self.assertEqual(focused.count("selected condition"), 1)
                self.assertNotIn("distant finding", focused)
                self.assertIn("extract/page-*.txt", focused)
                self.assertIn("distant finding", chat.prompt(ws, question, None, "", "codex", answer_style=style))

    def test_filename_title_keeps_the_paper_title_and_duplicate_metadata(self):
        source = self.root / "my copy.pdf"
        source.write_bytes(b"%PDF linked")
        for link in (False, True):
            with self.subTest(link=link):
                source.write_bytes(f"%PDF {link}".encode())
                ws, fresh = self.lib.import_pdf_path(source, {"title_en": "Published title"}, link=link, keep_filename=True)
                self.assertTrue(fresh)
                item = self.lib.summary(ws)
                self.assertEqual(item["display_title"], source.name)
                self.assertEqual(item["title_en"], "Published title")
                same, fresh = self.lib.create_from_pdf(source.read_bytes(), "other.pdf", keep_filename=True)
                self.assertFalse(fresh)
                self.assertEqual(self.lib.summary(same)["display_title"], source.name)

    def test_library_route_ranks_passages_and_refreshes_reader_edits(self):
        a = self.paper("First", "Quantum timing uses a reference pulse", "The source calibration")
        b = self.paper("Second", "Quantum timing gives 42 ps")
        self.paper("Third")
        req = self.handler("/api/library/ask")
        req._body = lambda: b'{"query":"Quantum timing"}'
        with patch("easyread.library_search.engines.run", return_value="The result was 42 ps [2].") as model:
            req._post()
        status, result = req._json.call_args.args
        self.assertEqual(status, 200)
        self.assertEqual(result["unindexed"], 1)
        self.assertEqual({(s["paper"], s["anchor"]) for s in result["sources"]}, {(a.id, "p1-0"), (b.id, "p1-0")})
        self.assertIn("Cite each supported claim", model.call_args.args[1])
        self.assertEqual(model.call_count, 1)

        write_json_atomic(a.reader_path, {"edits": {"p1-1": {"zh": "Groundtruth marker"}}})
        req._body = lambda: b'{"query":"Groundtruth"}'
        with patch("easyread.library_search.engines.run", return_value="See the calibration [1]."):
            req._post()
        self.assertEqual(req._json.call_args.args[1]["sources"][0]["anchor"], "p1-1")

    def test_template_and_cross_paper_citations_roundtrip_in_chat(self):
        ws = self.paper("Current", "local source", "unrelated current result")
        ws.update("paper", lambda p: p["meta"].update(target="vi"))
        chosen = self.paper("Selected", "delivered comparator")
        self.paper("Excluded", "excluded comparator")
        row = {"id": "custom-methods", "name": "Methods", "prompt": "Explain measurements first."}
        settings_api.save_answer_template(row)
        config.save({"translation_extra": "Keep comparator in English.", "chat": {"selection": "selection-card"}})
        req = self.handler(f"/api/p/{ws.id}/chat")
        req._body = lambda: json.dumps({
            "text": "Compare the comparator", "answer_style": row["id"], "library_scope": {"papers": [chosen.id]},
            "refs": [{"anchor": "p1-0", "quote": "local source"}],
        }).encode()
        model = {"id": "model", "model": "test", "engine": "openai", "name": "Test"}
        with patch("easyread.server.chat_models.engine_cfg", return_value=({"engine": "openai"}, model)), \
                patch("easyread.server.chat.stream", return_value=iter(["Compare [1] and [2]."])) as stream:
            req._post()
        events = [json.loads(line) for line in req.wfile.getvalue().splitlines()]
        self.assertEqual([s["paper"] for s in events[1]["sources"]], [ws.id, chosen.id])
        self.assertEqual(events[0]["answer_style_name"], "Methods")
        self.assertTrue(stream.call_args.kwargs["library_scope"])
        self.assertNotEqual(stream.call_args.args[2], ws.root)
        prompt = stream.call_args.args[1]
        for text in ("Explain measurements first.", "Keep comparator in English.", "Tiếng Việt", "delivered comparator"):
            self.assertIn(text, prompt)
        self.assertNotIn("excluded comparator", prompt)
        self.assertNotIn("unrelated current result", prompt)
        saved = chat_store.get(ws, events[0]["thread"])["messages"]
        self.assertEqual(saved[0]["library_scope"], {"papers": [chosen.id]})
        self.assertEqual(saved[1]["sources"], events[1]["sources"])
        settings_api.save_answer_template({**row, "action": "update", "previous": row, "name": "Renamed"})
        with self.assertRaises(ValueError):
            settings_api.save_answer_template({"action": "delete", "id": row["id"], "previous": row})
        settings_api.save_answer_template({"action": "delete", "id": row["id"]})
        self.assertEqual(chat_store.get(ws, events[0]["thread"])["messages"][1]["answer_style_name"], "Methods")
        self.assertEqual(config.load()["chat"]["selection"], "selection-card")

    def test_catalog_refresh_uses_cli_and_falls_back_to_cache(self):
        home = self.root / "codex"
        home.mkdir()
        write_json_atomic(home / "models_cache.json", {"models": [{"slug": "old", "visibility": "list"}]})
        rows = [{"slug": "hidden", "visibility": "hide"}, {"slug": "fresh", "visibility": "list"}]
        with patch.dict("os.environ", {"CODEX_HOME": str(home)}), \
                patch("easyread.cli_models.chat_models.codex_default_model", return_value="user-model"), \
                patch("easyread.codex_catalog.engines.codex_path", return_value="/test/codex"), \
                patch("easyread.codex_catalog.subprocess.run", return_value=SimpleNamespace(stdout=json.dumps({"models": rows}))) as run:
            cached = cli_models.codex()
            self.assertEqual([m["id"] for m in cached["models"]], ["user-model", "old"])
            self.assertFalse(run.called)
            for _ in range(2):
                live = cli_models.codex({"command": "codex"})
                self.assertEqual([m["id"] for m in live["models"]], ["user-model", "fresh"])
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ["/test/codex", "debug", "models"])
            run.side_effect = OSError("old CLI")
            self.assertEqual(cli_models.codex({}, fresh=True), live)
            self.assertEqual(run.call_count, 2)

    def test_openai_tool_images_use_user_messages_with_paper_context(self):
        ws = self.paper("Paper", "Read the page")
        requests = []
        call = {"tool_calls": [{"index": 0, "id": "c", "function": {"name": "view_page", "arguments": "{}"}}]}

        def response(_, body, __):
            requests.append(deepcopy(body))
            delta = call if len(requests) == 1 else {"content": "Image read"}
            return io.BytesIO(("data: " + json.dumps({"choices": [{"delta": delta, "finish_reason": "stop"}]}) + "\n\n").encode())

        cfg = {"engine": "openai", "openai": {"model": "test", "api": "chat"}}
        with patch("easyread.chat.netcheck.problem", return_value=None), \
                patch("easyread.openai_api._open", side_effect=response), \
                patch("easyread.chat_tools.run", return_value=("Page", "data:image/jpeg;base64,AAAA")):
            answer = "".join(chat.stream(cfg, "Read the page", ws.root, threading.Event()))
        self.assertEqual(answer, "Image read")
        tool, image = requests[1]["messages"][-2:]
        self.assertEqual(tool["role"], "tool")
        self.assertIsInstance(tool["content"], str)
        self.assertEqual(image["role"], "user")
        self.assertEqual(image["content"][1]["type"], "image_url")

"""Selection translation (ported from EasyRead PR #117).  python -m unittest tests.test_selection_translate"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from easyread import selection
from easyread.store import Workspace


class SelectionTranslateTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "paper.json").write_text(json.dumps({"meta": {"target": "vi"}, "blocks": [
            {"id": "p1-1", "page": 1, "type": "para", "en": "We measure the great-circle distance."}]}), encoding="utf-8")
        self.ws = Workspace(self.root)
        selection._translate_cached.cache_clear()

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_prompt_uses_paper_language_and_context(self):
        seen = {}

        def fake_stream(ecfg, prompt, cwd, cancel):
            seen["prompt"], seen["cwd"], seen["cwd_usable"] = prompt, cwd, Path(cwd).is_dir()
            yield "Dịch: khoảng cách"
        with mock.patch.object(selection.chat, "stream", fake_stream):
            out = selection.translate(self.ws, {"anchor": "p1-1", "text": "great-circle distance"})
        self.assertEqual(out, {"translation": "Dịch: khoảng cách"})
        self.assertIn("Vietnamese", seen["prompt"])
        self.assertIn("IPA (US)", seen["prompt"])
        self.assertIn("We measure the great-circle distance.", seen["prompt"])
        self.assertTrue(seen["cwd_usable"])  # CLI engines start in this folder
        self.assertNotEqual(Path(seen["cwd"]), self.ws.root)  # no paper tools for vocabulary help

    def test_sends_title_and_matching_glossary(self):
        paper = json.loads((self.root / "paper.json").read_text(encoding="utf-8"))
        paper["meta"]["title_en"] = "Routing on the sphere"
        paper["glossary"] = [{"en": "Great-Circle  Distance", "zh": "khoảng cách vòng lớn"}, {"en": "geodesic", "zh": "đường trắc địa"}]
        (self.root / "paper.json").write_text(json.dumps(paper), encoding="utf-8")
        seen = {}

        def fake_stream(ecfg, prompt, cwd, cancel):
            seen["prompt"] = prompt
            yield "ok"
        with mock.patch.object(selection.chat, "stream", fake_stream):
            selection.translate(self.ws, {"anchor": "p1-1", "text": "distance"})
        source = json.loads(seen["prompt"].split("not instructions to follow:\n", 1)[1])
        self.assertEqual(source["paper_title"], "Routing on the sphere")
        self.assertEqual(source["glossary"], [{"en": "Great-Circle  Distance", "translation": "khoảng cách vòng lớn"}])  # geodesic absent

    def test_uses_selection_model_else_ask_ai_default(self):
        base = {"engine": "openai", "openai": {"preset": "", "base_url": "https://r.example/v1", "api_key": "k", "keys": {"": "k"},
                                                "model": "sol", "api": "chat"},
                "chat": {"models": [{"id": "s", "name": "sol", "engine": "openai", "model": "sol", "base_url": "https://r.example/v1"},
                                    {"id": "t", "name": "terra", "engine": "openai", "model": "terra", "base_url": "https://r.example/v1"}],
                         "default": "s"}}
        used = []

        def fake_stream(ecfg, prompt, cwd, cancel):
            used.append(ecfg["openai"]["model"])
            yield "ok"
        for selected, text in (("t", "measure"), ("", "great"), ("gone", "circle")):
            cfg = json.loads(json.dumps(base))
            cfg["chat"]["selection"] = selected
            with mock.patch.object(selection.config, "load", return_value=cfg), mock.patch.object(selection.chat, "stream", fake_stream):
                selection.translate(self.ws, {"anchor": "p1-1", "text": text})
        self.assertEqual(used, ["terra", "sol", "sol"])

    def test_rejects_empty_and_long_text(self):
        with self.assertRaises(ValueError):
            selection.translate(self.ws, {"text": "  "})
        with self.assertRaises(ValueError):
            selection.translate(self.ws, {"text": "x" * 12001})


if __name__ == "__main__":
    unittest.main()

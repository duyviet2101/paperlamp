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
            seen["prompt"], seen["cwd"] = prompt, cwd
            yield "Dịch: khoảng cách"
        with mock.patch.object(selection.chat, "stream", fake_stream):
            out = selection.translate(self.ws, {"anchor": "p1-1", "text": "great-circle distance"})
        self.assertEqual(out, {"translation": "Dịch: khoảng cách"})
        self.assertIn("Vietnamese", seen["prompt"])
        self.assertIn("IPA (US)", seen["prompt"])
        self.assertIn("We measure the great-circle distance.", seen["prompt"])
        self.assertIsNone(seen["cwd"])  # no paper tools for vocabulary help

    def test_rejects_empty_and_long_text(self):
        with self.assertRaises(ValueError):
            selection.translate(self.ws, {"text": "  "})
        with self.assertRaises(ValueError):
            selection.translate(self.ws, {"text": "x" * 12001})


if __name__ == "__main__":
    unittest.main()

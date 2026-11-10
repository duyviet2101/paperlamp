"""User translation preferences (ported from EasyRead #89).  python -m unittest tests.test_translation_extra"""
import unittest

from easyread import instructions, settings_api


class TranslationExtraTest(unittest.TestCase):
    def test_apply_prepends_preferences(self):
        out = instructions.apply("PROMPT", {"translation_extra": "  Keep KV cache in English  "})
        self.assertTrue(out.endswith("PROMPT"))
        self.assertIn("Keep KV cache in English", out)
        self.assertEqual(instructions.apply("PROMPT", {"translation_extra": ""}), "PROMPT")
        self.assertEqual(instructions.apply("PROMPT", {}), "PROMPT")
        self.assertEqual(instructions.apply("PROMPT", {"translation_extra": "x" * 5000}), "PROMPT")

    def test_settings_validate(self):
        with self.assertRaises(ValueError):
            settings_api.save_config({"translation_extra": "x" * 4001})
        with self.assertRaises(ValueError):
            settings_api.save_config({"translation_extra": 5})


if __name__ == "__main__":
    unittest.main()

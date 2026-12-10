import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from easyread import config


class TranslationTargetDefaultTest(unittest.TestCase):
    def test_environment_fills_only_missing_target(self):
        cases = (
            (None, {}, "vi"),  # PaperLamp: new installs translate to Vietnamese
            ("", {}, "vi"),
            ("invalid", {}, "vi"),
            ("zh-TW", {}, "zh-TW"),
            ("vi", {}, "vi"),
            ("zh", {}, "zh"),
            ("vi", {"target": "ja"}, "ja"),
            ("vi", {"target": "zh", "target_locale_v": 1}, "zh"),
            ("vi", {"target": "zh"}, "zh-TW"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            with mock.patch.object(config, "CONFIG_PATH", path), mock.patch.object(config, "_SOURCE_MODE", True):
                for env, saved, expected in cases:
                    with self.subTest(env=env, saved=saved), mock.patch.dict(os.environ, clear=True):
                        if env is not None:
                            os.environ["EASYREAD_TARGET"] = env
                        path.write_text(json.dumps(saved), encoding="utf-8")
                        self.assertEqual(config.load()["target"], expected)

    def test_saving_other_settings_uses_environment_default(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(config, "CONFIG_PATH", Path(tmp) / "config.json"), \
                mock.patch.object(config, "_SOURCE_MODE", True), \
                mock.patch.dict(os.environ, {"EASYREAD_TARGET": "vi"}):
            self.assertEqual(config.save({"engine": "none"})["target"], "vi")
            with mock.patch.dict(os.environ, {"EASYREAD_TARGET": "ja"}):
                self.assertEqual(config.load()["target"], "vi")
                self.assertEqual(config.save({"target": "fr"})["target"], "fr")


class LegacyHomeMigrationTest(unittest.TestCase):
    def run_migration(self, root: Path) -> tuple[Path, Path]:
        legacy = root / "EasyRead"
        current = root / "PaperRead"
        with mock.patch.object(config, "_SOURCE_MODE", False), \
                mock.patch.object(config, "HOME", current), \
                mock.patch.object(config, "LEGACY_HOME", legacy), \
                mock.patch.dict(os.environ, {"EASYREAD_HOME": ""}, clear=False):
            config._migrate_legacy_home()
        return legacy, current

    def test_merges_when_desktop_created_new_home_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "EasyRead"
            current = root / "PaperRead"
            (legacy / "library" / "paper-old").mkdir(parents=True)
            (legacy / "library" / "paper-old" / "item.json").write_text("old", encoding="utf-8")
            (legacy / "config.json").write_text(json.dumps({"engine": "codex"}), encoding="utf-8")
            (current / "library" / "paper-new").mkdir(parents=True)
            (current / "library" / "paper-new" / "item.json").write_text("new", encoding="utf-8")

            self.run_migration(root)

            self.assertEqual((current / "library" / "paper-old" / "item.json").read_text(encoding="utf-8"), "old")
            self.assertEqual((current / "library" / "paper-new" / "item.json").read_text(encoding="utf-8"), "new")
            self.assertTrue((current / "config.json").exists())
            self.assertTrue(legacy.exists())

    def test_renames_when_new_home_does_not_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "EasyRead"
            (legacy / "library").mkdir(parents=True)
            (legacy / "library" / "paper-old").mkdir()

            self.run_migration(root)

            self.assertFalse(legacy.exists())
            self.assertTrue((root / "PaperRead" / "library" / "paper-old").exists())


if __name__ == "__main__":
    unittest.main()

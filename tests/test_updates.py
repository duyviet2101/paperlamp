"""检查新版本：版本号比较、一天只问一次、没网不报错、关掉后不联网。  python -m unittest tests.test_updates"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from easyread import config, updates


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(config, "HOME", self.home), mock.patch.object(config, "CONFIG_PATH", self.home / "config.json")]
        self.patches.append(mock.patch.object(updates, "REPO", "example/research-os"))
        for p in self.patches:
            p.start()
        config.save({"check_updates": True})
        self.calls = 0

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def fake(self, tag="v9.0.0", fail=False):
        def fetch():
            self.calls += 1
            if fail:
                raise OSError("没网")
            return {"latest": tag.lstrip("v"), "url": "https://example/r", "notes": "- 新功能", "published": "2026-10-02T00:00:00Z"}
        return mock.patch.object(updates, "_fetch", fetch)

    def test_compare(self):
        self.assertTrue(updates.newer("1.2.10", "1.2.9"))
        self.assertTrue(updates.newer("v1.3.0", "1.2.5"))
        self.assertFalse(updates.newer("1.2.5", "1.2.5"))
        self.assertFalse(updates.newer("1.2.4", "1.2.5"))
        self.assertFalse(updates.newer("", "1.2.5"))

    def test_asks_once_a_day(self):
        with self.fake():
            u = updates.check()
            updates.check()
        self.assertTrue(u["newer"])
        self.assertEqual(u["latest"], "9.0.0")
        self.assertEqual(self.calls, 1)
        with self.fake():
            updates.check(force=True)
        self.assertEqual(self.calls, 2)

    def test_offline_is_quiet(self):
        with self.fake(fail=True):
            u = updates.check()
        self.assertFalse(u["newer"])
        self.assertEqual(self.calls, 1)

    def test_api_unreachable_uses_official_release_redirect(self):
        releases = f"https://github.com/{updates.REPO}/releases"
        page = mock.MagicMock()
        url = f"{releases}/tag/v9.0.1"
        page.__enter__.return_value.geturl.return_value = url
        with mock.patch.object(updates.http, "urlopen", side_effect=[TimeoutError(), page]) as fetch:
            u = updates.check(force=True)
        self.assertEqual(fetch.call_args.args[0].full_url, f"{releases}/latest")
        self.assertEqual((u["latest"], u["url"], u["newer"]), ("9.0.1", url, True))

    def test_untrusted_or_missing_release_redirect_reports_no_version(self):
        releases = f"https://github.com/{updates.REPO}/releases"
        for url in ["https://example.org/releases/tag/v9.0.1", f"{releases}/latest", f"{releases}/tag/v9.0.1-rc1"]:
            page = mock.MagicMock()
            page.__enter__.return_value.geturl.return_value = url
            with self.subTest(url=url), mock.patch.object(updates.http, "urlopen", side_effect=[OSError(), page]):
                u = updates.check(force=True)
                self.assertEqual((u["latest"], u["newer"]), ("", False))

    def test_disabled_does_not_ask(self):
        config.save({"check_updates": False})
        with self.fake():
            u = updates.check()
            self.assertEqual(self.calls, 0)
            self.assertFalse(u["enabled"])
            updates.check(force=True)  # 手动检查照样问
        self.assertEqual(self.calls, 1)

    def test_unconfigured_fork_never_checks_upstream_even_when_forced(self):
        with mock.patch.object(updates, "REPO", ""), self.fake():
            u = updates.check(force=True)
        self.assertFalse(u["enabled"])
        self.assertFalse(u["newer"])
        self.assertEqual(self.calls, 0)


if __name__ == "__main__":
    unittest.main()


class PaperLampRepoTest(UpdatesTest):
    """PaperLamp rename: a cached answer from another repository (PaperRead) is not reused."""

    def test_cache_from_another_repository_is_ignored(self):
        import json, time
        (self.home / "update.json").write_text(json.dumps({"latest": "9.9.9", "checked": time.time()}))  # no repo: PaperRead era
        with self.fake(fail=True):
            u = updates.check()
        self.assertFalse(u["newer"])
        self.assertEqual(self.calls, 1)  # asked again instead of trusting the old cache
        self.assertEqual(json.loads((self.home / "update.json").read_text())["repo"], "example/research-os")

    def test_default_repository_is_paperlamp(self):
        import importlib, os
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EASYREAD_UPDATE_REPOSITORY", None)
            fresh = importlib.reload(updates)
            self.assertEqual(fresh.REPO, "duyviet2101/paperlamp")

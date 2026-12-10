"""界面语言：系统语言判断、tr 填占位符、页面注入词典，以及所有界面文字都有英文。  python -m unittest tests.test_i18n"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from easyread import i18n, langs

ROOT = Path(__file__).resolve().parents[1]


class I18nTest(unittest.TestCase):
    def setUp(self):
        i18n.system_lang.cache_clear()

    def tearDown(self):
        i18n.system_lang.cache_clear()

    def test_system_lang_from_electron(self):
        for tag, want in (("vi-VN", "vi"), ("zh-CN", "en"), ("zh-TW", "en"), ("en-US", "en"), ("de", "en"), ("ja", "en")):
            i18n.system_lang.cache_clear()
            with mock.patch.dict(os.environ, {"EASYREAD_SYSTEM_LANG": tag}):
                self.assertEqual(i18n.system_lang(), want, tag)

    def test_system_lang_from_env(self):
        env = {k: v for k, v in os.environ.items() if k not in ("EASYREAD_SYSTEM_LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE")}
        env["LANG"] = "de_DE.UTF-8"
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(i18n.system_lang(), "en")

    def test_system_lang_detects_vietnamese(self):
        import ctypes

        self.assertEqual(i18n._locale("vi-VN"), "vi")
        with mock.patch.dict(os.environ, {"LANG": "vi_VN.UTF-8"}, clear=True):
            self.assertEqual(i18n.system_lang(), "vi")
        i18n.system_lang.cache_clear()
        with (mock.patch.dict(os.environ, {}, clear=True),
              mock.patch.object(sys, "platform", "darwin"),
              mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout='(\n    "vi-VN",\n    "en-US"\n)'))):
            self.assertEqual(i18n.system_lang(), "vi")
        i18n.system_lang.cache_clear()
        windll = mock.Mock()
        windll.kernel32.GetUserDefaultUILanguage.return_value = 0x042A
        with (mock.patch.dict(os.environ, {}, clear=True),
              mock.patch.object(sys, "platform", "win32"),
              mock.patch.object(ctypes, "windll", windll, create=True)):
            self.assertEqual(i18n.system_lang(), "vi")

    def test_choice_overrides_system(self):
        with mock.patch.object(i18n, "system_lang", lambda: "zh"), mock.patch.object(i18n, "choice", lambda: "en"):
            self.assertEqual(i18n.lang(), "en")
        with mock.patch.object(i18n, "system_lang", lambda: "en"), mock.patch.object(i18n, "choice", lambda: "auto"):
            self.assertEqual(i18n.lang(), "en")

    def test_tr(self):
        fake = {"已导入 {n} 篇": "Imported {n} papers"}
        with mock.patch.object(i18n, "en_dict", lambda: fake):
            with mock.patch.object(i18n, "lang", lambda: "en"):
                self.assertEqual(i18n.tr("已导入 {n} 篇", n=3), "Imported 3 papers")
                self.assertEqual(i18n.tr("词典里没有"), "词典里没有")
            with mock.patch.object(i18n, "lang", lambda: "zh"):
                self.assertEqual(i18n.tr("已导入 {n} 篇", n=3), "已导入 3 篇")

    def test_vietnamese_tr_and_fallback(self):
        with mock.patch.dict(os.environ, {"EASYREAD_LANG": "vi"}):
            self.assertTrue(i18n.latin())
            self.assertEqual(i18n.tr("设置"), "Cài đặt")
            with mock.patch.object(i18n, "vi_dict", return_value={}):
                self.assertEqual(i18n.tr("设置"), "Settings")
                self.assertEqual(i18n.tr("词典里没有"), "词典里没有")

    def test_vietnamese_ai_output_language(self):
        from easyread.research import deep_analysis

        with mock.patch.dict(os.environ, {"EASYREAD_LANG": "vi"}):
            self.assertEqual(langs.output_lang({}), "vi")
            self.assertEqual(langs.reply_lang({}), langs.prompt_name("vi"))
            self.assertIn("Vietnamese", langs.output_name("vi"))
            footer = langs.language_footer({})
            self.assertIn("Vietnamese", footer)
            self.assertIn("Do not output Chinese", footer)
            self.assertIn("Tiếng Việt", deep_analysis.build_audit_prompt({}))
            self.assertEqual(langs.output_lang({"target": "ja"}), "ja")

    def test_parse_json_reports_model_output_without_json(self):
        from easyread.engines import EngineError, parse_json

        with mock.patch.object(i18n, "lang", lambda: "en"), mock.patch.object(
            i18n, "en_dict", lambda: {"模型输出里没有 JSON：{text}": "No JSON in model output: {text}"}
        ):
            with self.assertRaisesRegex(EngineError, "No JSON in model output: plain text"):
                parse_json("plain text")

        self.assertEqual(parse_json('{"translated": "ok"}'), {"translated": "ok"})

    def test_traditional_conversion_uses_taiwan_terms(self):
        with mock.patch.object(i18n, "lang", lambda: "zh-TW"):
            self.assertEqual(i18n.tr("设置、软件和文件夹"), "設定、軟體和資料夾")

    def test_first_run_choice_defaults_to_vietnamese(self):
        from easyread import prefs
        env = {k: v for k, v in os.environ.items() if k != "EASYREAD_LANG"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(prefs, "load", lambda: {}):
            self.assertEqual(i18n.choice(), "vi")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(prefs, "load", lambda: {"ui": {"lang": "zh-TW"}}):
            self.assertEqual(i18n.choice(), "vi")

    def test_inject(self):
        page = '<html lang="zh-CN">\n<head><title>EasyRead</title></head>'
        self.assertNotIn("pr-i18n", i18n.inject(page, "zh"))
        with mock.patch.object(i18n, "en_dict", lambda: {"设置": "Settings</script>"}):
            out = i18n.inject(page, "en")
        self.assertIn('<html lang="en"', out)
        self.assertIn('id="pr-i18n"', out)
        self.assertNotIn("Settings</script>", out)  # 词典里的 < 要转义，不能提前结束 script

    def test_inject_vietnamese_and_english_fallback(self):
        page = '<html lang="zh-CN"><head><title>EasyRead</title></head>'
        with mock.patch.object(i18n, "vi_dict", return_value={"设置": "Cài đặt"}):
            out = i18n.inject(page, "vi")
        self.assertIn('<html lang="vi"', out)
        payload = json.loads(out.split('<script id="pr-i18n" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(payload["设置"], "Cài đặt")
        self.assertEqual(payload["文献库"], "Library")

        with mock.patch.dict(os.environ, {"EASYREAD_SYSTEM_LANG": "vi-VN"}):
            self.assertIn('<html lang="vi" data-lang-choice="auto"', i18n.inject(page, "auto"))

    def test_vietnamese_export_uses_requested_locale(self):
        from easyread.build import _prerender_paper

        with mock.patch.dict(os.environ, {"EASYREAD_LANG": "en"}):
            self.assertIn('class="title-text">Bài báo</span>', _prerender_paper({}, {}, {}, lang="vi"))

    def test_traditional_html_conversion_skips_scripts_and_converts_labels(self):
        page = ('<html lang="zh-CN"><head><title>设置</title></head><body>'
                '<button title="打开设置">设置</button><input placeholder="搜索文件夹">'
                '<script>const label = "设置";</script></body></html>')
        out = i18n.inject(page, "zh-TW")
        self.assertIn('<html lang="zh-TW"', out)
        self.assertIn("<title>設定</title>", out)
        self.assertIn('title="開啟設定"', out)
        self.assertIn("<button title=\"開啟設定\">設定</button>", out)
        self.assertIn('placeholder="搜尋資料夾"', out)
        self.assertIn('const label = "设置";', out)

    def test_every_ui_string_has_english(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "i18n_check.py")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout[-3000:])


class I18nSettingsTest(unittest.TestCase):
    def test_zh_tw_includes_all_tw_overrides_in_script_tag(self):
        html = '<html lang="zh-CN"><head><title>PaperRead</title></head><body></body></html>'
        injected = i18n.inject(html, language="zh-TW")
        self.assertIn('id="pr-zh-tw"', injected)
        start = injected.find('<script id="pr-zh-tw" type="application/json">') + len('<script id="pr-zh-tw" type="application/json">')
        end = injected.find('</script>', start)
        payload = json.loads(injected[start:end])
        self.assertIn("自动隐藏多标签页", payload)
        self.assertEqual(payload["自动隐藏多标签页"], "自動隱藏多標籤頁")
        self.assertIn("移出标签列时自动收合，鼠标移至顶部边缘时滑出，提供更开阔的阅读视野", payload)
        self.assertEqual(payload["移出标签列时自动收合，鼠标移至顶部边缘时滑出，提供更开阔的阅读视野"], "移出標籤列時自動收合，滑鼠移至頂部邊緣時滑出，提供更開闊的閱讀視野")

    def test_en_includes_tab_autohide_translations(self):
        html = '<html lang="zh-CN"><head><title>PaperRead</title></head><body></body></html>'
        injected = i18n.inject(html, language="en")
        self.assertIn('id="pr-i18n"', injected)
        start = injected.find('<script id="pr-i18n" type="application/json">') + len('<script id="pr-i18n" type="application/json">')
        end = injected.find('</script>', start)
        payload = json.loads(injected[start:end])
        self.assertIn("自动隐藏多标签页", payload)
        self.assertEqual(payload["自动隐藏多标签页"], "Auto-hide tabs")
        self.assertIn("移出标签列时自动收合，鼠标移至顶部边缘时滑出，提供更开阔的阅读视野", payload)

    def test_brand_mark_has_explicit_dimensions(self):
        lib_html = Path("easyread/web/library.html").read_text(encoding="utf-8")
        self.assertIn('class="mark" src="/web/paperread-mark.png" width="26" height="26"', lib_html)


class ReleaseI18nTest(unittest.TestCase):
    def test_english_dictionary_has_no_duplicate_keys(self):
        pairs = json.loads((ROOT / "easyread/web/i18n/en.json").read_text(encoding="utf-8"), object_pairs_hook=list)
        keys = [key for key, _ in pairs]
        self.assertEqual(len(keys), len(set(keys)))

    def test_vietnamese_dictionary_matches_english(self):
        from collections import Counter

        en = json.loads(i18n.EN_PATH.read_text(encoding="utf-8"))
        vi = json.loads(i18n.VI_PATH.read_text(encoding="utf-8"), object_pairs_hook=list)
        keys = [key for key, _ in vi]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(keys, list(en))
        placeholders = re.compile(r"\{\w+\}")
        for key, value in vi:
            with self.subTest(key=key):
                self.assertTrue(value.strip())
                self.assertEqual(Counter(placeholders.findall(value)), Counter(placeholders.findall(en[key])))

    def test_new_feature_translations_preserve_named_parameters(self):
        en = json.loads((ROOT / "easyread/web/i18n/en.json").read_text(encoding="utf-8"))
        sources = ["common/page-cap.js", "library/cite-export.js", "common/cite.js",
                   "common/library-nav.js", "library/import.js", "library/detail.js"]
        for source in sources:
            code = (ROOT / "easyread/web/js" / source).read_text(encoding="utf-8")
            for key in re.findall(r'PR\.t\("([^"\n]+)"', code):
                with self.subTest(source=source, key=key):
                    self.assertTrue(en.get(key))
                    self.assertEqual(set(re.findall(r"\{\w+\}", key)), set(re.findall(r"\{\w+\}", en[key])))
                    self.assertIsNone(re.search("[一-鿿]", en[key]))


if __name__ == "__main__":
    unittest.main()

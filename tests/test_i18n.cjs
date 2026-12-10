const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const web = join(__dirname, "../easyread/web");
const en = require("../easyread/web/i18n/en.json");
const vi = require("../easyread/web/i18n/vi.json");

test("Vietnamese localizes the title and new DOM text, and the language button shows the current language", async () => {
  for (const [lang, label, title] of [
    ["zh-TW", "繁中", "界面语言: 繁體中文"],
    ["zh-CN", "简中", "界面语言: 简体中文"],
    ["en", "EN", "Language: English"],
    ["vi", "VI", "Ngôn ngữ giao diện: Tiếng Việt"],
  ]) {
    const btn = {};
    const requests = [];
    const location = { protocol: "http:", href: "http://localhost/#test", replace() {} };
    const node = { nodeType: 3, nodeValue: " 设置 " };
    const messages = lang === "vi" ? { ...en, ...vi, "文獻庫 | PaperRead": "Thư viện | PaperRead" } : en;
    const document = {
      title: "文獻庫 | PaperRead",
      documentElement: { lang, dataset: {} },
      body: { nodeType: 1, querySelectorAll: () => [], getAttribute: () => null },
      createTreeWalker: () => ({ nextNode: () => null }),
      getElementById: id => id === "pr-i18n" ? { textContent: JSON.stringify(messages) } : null,
      addEventListener() {},
    };
    let observe;
    class MutationObserver {
      constructor(callback) { observe = callback; }
      observe() {}
    }
    let menuItems;
    const PR = { $: () => btn, api: async (url, options) => requests.push([url, options.body.ui.lang]), menu: (anchor, items) => { menuItems = items; } };
    const context = { window: { PR, location, MutationObserver, addEventListener() {} }, document, location, MutationObserver,
      Node: { TEXT_NODE: 3, ELEMENT_NODE: 1 }, NodeFilter: { SHOW_TEXT: 4 } };
    for (const file of ["i18n.js", "lang-toggle.js"]) {
      runInNewContext(readFileSync(join(web, "js/common", file), "utf8"), context);
    }
    assert.equal(btn.textContent, label);
    assert.equal(btn.title, title);
    btn.onclick();
    assert.deepEqual(Array.from(menuItems, i => i.label), ["繁體中文", "简体中文", "English", "Tiếng Việt"]);
    assert.equal(menuItems.filter(i => i.icon === "check").length, 1);
    const current = menuItems.find(i => i.icon === "check");
    await current.fn();
    assert.deepEqual(requests, []);
    const other = lang === "vi" ? menuItems[2] : menuItems[3];
    await other.fn();
    assert.deepEqual(requests, [["/api/prefs", lang === "vi" ? "en" : "vi"]]);
    if (lang === "vi") {
      assert.equal(PR.lang, "vi");
      assert.equal(PR.latin, true);
      assert.equal(document.title, "Thư viện | PaperLamp");
      observe([{ type: "childList", addedNodes: [node] }]);
      assert.equal(node.nodeValue, " Cài đặt ");
      runInNewContext(readFileSync(join(web, "js/common/util.js"), "utf8"), context);
      assert.equal(PR.formatJobMessage("Translating pages 1–2, 4"), "Đang dịch trang 1–2, 4");
      assert.equal(PR.formatJobMessage("Đang xử lý bản gốc Trang 3"), "Đang xử lý bản gốc trang 3");
    } else if (lang === "zh-CN") {
      assert.equal(PR.t("EasyRead 风格"), "PaperLamp 风格");
    }
  }
});

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const source = file => fs.readFileSync(path.join(__dirname, "../easyread/web/js/", file), "utf8");

function makeEnv(apiHandler) {
  const nodes = new Map();
  const bodyChildren = [];
  const makeNode = (tag = "div", attrs = {}) => {
    const classes = new Set((attrs.class || "").split(/\s+/).filter(Boolean));
    const listeners = {};
    const children = [];
    const el = {
      tag,
      id: attrs.id || "",
      innerHTML: "",
      textContent: "",
      value: "",
      hidden: false,
      title: "",
      dataset: {},
      style: { setProperty() {}, getPropertyValue() { return "248px"; } },
      classList: {
        add: (...cs) => cs.forEach(c => classes.add(c)),
        remove: (...cs) => cs.forEach(c => classes.delete(c)),
        toggle: (c, force) => (force === undefined ? (classes.has(c) ? classes.delete(c) : classes.add(c)) : (force ? classes.add(c) : classes.delete(c))),
        contains: c => classes.has(c),
      },
      addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
      dispatch(ev, e) { (listeners[ev] || []).forEach(fn => fn(e)); },
      appendChild(child) { children.push(child); return child; },
      querySelector() { return null; },
      querySelectorAll() { return []; },
      contains() { return false; },
      matches() { return false; },
      focus() {},
      select() {},
      children,
    };
    return el;
  };
  const node = sel => {
    if (!nodes.has(sel)) nodes.set(sel, makeNode());
    return nodes.get(sel);
  };
  const apiCalls = [];
  const toasts = [];
  const PR = {
    t: (s, vars = {}) => s.replace(/\{(\w+)\}/g, (m, k) => vars[k] ?? m),
    $: node,
    $$: () => [],
    el: (tag, attrs) => makeNode(tag, attrs),
    icon: name => `<svg data-icon="${name}"></svg>`,
    esc: s => String(s ?? ""),
    titles: i => ({ main: i.title_zh || i.title_en || "", short: i.title_zh || i.title_en || "" }),
    relTime: () => "刚刚",
    debounce: fn => fn,
    ls: { get: (k, d) => d, set() {} },
    savePrefs() {},
    applyTheme() {},
    closeMenu() {},
    menu() {},
    confirm: async () => true,
    toast: msg => toasts.push(msg),
    pickFolder: async () => "/tmp/chosen-folder",
    api: async (url, opts) => {
      apiCalls.push({ url, opts });
      return apiHandler ? apiHandler(url, opts) : { ok: true };
    },
    lib: {
      items: [],
      view: "all",
      tag: null,
      q: "",
      VIEWS: [["all", "全部", "book", () => true], ["archived", "已封存", "archive", i => Boolean(i.archived)]],
      byId(id) { return this.items.find(i => i.id === id); },
      render() {},
      load: async () => {},
      select() {},
    },
  };
  const context = {
    window: { PR, addEventListener() {} },
    matchMedia: () => ({ addEventListener() {} }),
    document: {
      body: {
        appendChild(child) { bodyChildren.push(child); return child; },
        classList: { add() {}, remove() {} },
      },
      addEventListener() {},
      querySelector: () => null,
      activeElement: { matches: () => false },
    },
    location: { href: "", search: "" },
    setTimeout: fn => fn(),
    clearTimeout() {},
  };
  vm.runInNewContext(source("library/cat-tree.js"), context);
  vm.runInNewContext(source("library/categories.js"), context);
  vm.runInNewContext(source("library/project-folders.js"), context);
  return { PR, L: PR.lib, node, apiCalls, toasts, bodyChildren };
}

test("catTree.make builds nested paths and sanitizes slashes", () => {
  const { PR } = makeEnv();
  assert.equal(PR.catTree.make("ML", "Transformers"), "ML/Transformers");
  assert.equal(PR.catTree.make("ML/LLM", "A/B"), "ML/LLM/A／B");
  assert.equal(PR.catTree.make("", "Solo"), "Solo");
  assert.equal(PR.catTree.make("ML", "   "), "");
});

test("categories integrate linked projects, icons, auto-translate inheritance, and rename/delete cascades", async () => {
  const { L, apiCalls } = makeEnv();
  L.items = [{ id: "p1", tags: ["Weekly/2026-10", "Notes"] }];
  L.useProjects([
    {
      id: "proj1",
      path: "/Users/test/Weekly",
      name: "Weekly",
      category: "Weekly",
      subcategories: ["Weekly/2026-10", "Weekly/2026-11"],
      auto_translate: true,
      papers: ["p1"],
      scan: { state: "ready" },
    },
    {
      id: "proj2",
      path: "/Users/test/Standalone",
      name: "Standalone",
      category: null,
      subcategories: [],
      auto_translate: false,
      papers: ["p1"],
      scan: { state: "ready" },
    },
  ]);

  assert.deepEqual(Array.from(L.cats()), ["Weekly", "Weekly/2026-10", "Weekly/2026-11", "Notes"]);
  assert.equal(L.catHasFolder("Weekly"), true);
  assert.equal(L.catHasFolder("Weekly/2026-10"), true);
  assert.equal(L.catHasFolder("Notes"), false);
  assert.equal(L.catIcon("Weekly"), "folder");
  assert.equal(L.catIcon("Weekly/2026-10"), "folder");
  assert.equal(L.catIcon("Notes"), "tag");
  assert.equal(L.folderAutoTranslate("Weekly/2026-10"), true);
  assert.equal(L.folderAutoTranslate("Notes"), false);
  assert.ok(L.VIEWS.some(v => v[0] === "project-proj2"));

  // Rename category cascades to /api/library/project-category
  await L.renameCat("Weekly", "Reading");
  const moveCall = apiCalls.find(c => c.url === "/api/library/project-category");
  assert.deepEqual({ ...moveCall.opts.body }, { source: "Weekly", target: "Reading" });

  // Delete category cascades unlink with target: null
  L.projects[0].category = "Reading";
  apiCalls.length = 0;
  await L.deleteCat("Reading");
  const delCall = apiCalls.find(c => c.url === "/api/library/project-category");
  assert.deepEqual({ ...delCall.opts.body }, { source: "Reading", target: null });
});

test("renderProjectOptions shows status pill only for linked or auto-translate categories", () => {
  const { L, node } = makeEnv();
  const pill = node("#folderStatusBtn");
  L.useProjects([
    {
      id: "p1",
      path: "/Users/test/Papers/Weekly",
      category: "Weekly",
      auto_translate: true,
      papers: [],
      scan: { state: "ready" },
    },
  ]);

  L.tag = null;
  L.renderProjectOptions(null);
  assert.equal(pill.hidden, true);

  L.tag = "Weekly";
  L.renderProjectOptions(L.folderInfo("Weekly"));
  assert.equal(pill.hidden, false);
  assert.match(pill.innerHTML, /Papers\/Weekly/);
  assert.match(pill.innerHTML, /自动翻译/);
});

test("bulk-import folder watch toggle posts to /api/migrate/watch", async () => {
  const handlers = {};
  const box = { innerHTML: "", querySelectorAll: () => [] };
  let open = false;
  const dlg = {
    classList: { add() { open = true; }, remove() { open = false; }, contains() { return open; } },
    querySelector: () => box,
    addEventListener(name, fn) { handlers[name] = fn; },
  };
  const calls = [];
  const PR = {
    $: () => dlg,
    esc: s => String(s),
    t: s => s,
    toast() {},
    pickFolder: async () => "/tmp/watched-pdfs",
    lib: { useServerSide() {}, load() {} },
    loadPrefs: async () => ({}),
    api: async (url, opts) => {
      calls.push({ url, opts });
      if (url === "/api/migrate/status") return { state: "idle" };
      if (url === "/api/migrate/scan") return { path: "/tmp/watched-pdfs", with_pdf: 0, collections: 1, watch: null };
      if (url === "/api/migrate/watch") return { ok: true };
      return {};
    },
  };
  vm.runInNewContext(source("library/bulk-import.js"), { window: { PR }, setTimeout() {}, clearTimeout() {} });

  await PR.openFolderImport(false);
  await new Promise(resolve => setImmediate(resolve));
  assert.match(box.innerHTML, /data-zo="watch"/);

  // Toggle watch on and click start
  handlers.change({ target: { dataset: { zo: "watch" }, checked: true } });
  assert.match(box.innerHTML, /启用自动导入/);
  await handlers.click({ target: { closest: () => ({ disabled: false, dataset: { z: "start" } }) } });

  const watchCall = calls.find(c => c.url === "/api/migrate/watch");
  assert.ok(watchCall);
  assert.deepEqual({ ...watchCall.opts.body }, {
    path: "/tmp/watched-pdfs",
    enabled: true,
    link: false,
    keep_filename: false,
  });
});

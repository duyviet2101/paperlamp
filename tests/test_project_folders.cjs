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

test("renameCat passes auto_translate=false for papers and reloads empty linked folder", async () => {
  const calls = [];
  let loads = 0;
  const { L } = makeEnv((url, opts) => {
    calls.push({ url, body: opts?.body });
    return { ok: true };
  });
  L.load = async () => { loads++; };
  L.useProjects([
    { id: "p1", path: "/tmp/a", name: "A", category: "Alpha", auto_translate: true, papers: [] },
    { id: "p2", path: "/tmp/b", name: "B", category: "Beta", auto_translate: true, papers: ["id1"] },
  ]);
  L.items = [{ id: "id1", tags: ["Beta"] }];

  // Empty linked category must still trigger L.load() so stale L.projects refreshes
  await L.renameCat("Alpha", "AlphaRenamed");
  assert.equal(loads, 1);

  // Linked category with papers must pass auto_translate: false on tag rewrite
  calls.length = 0;
  await L.renameCat("Beta", "BetaRenamed");
  const itemPatch = calls.find(c => c.url === "/api/p/id1/item");
  assert.deepEqual({ tags: Array.from(itemPatch.body.tags), auto_translate: itemPatch.body.auto_translate }, { tags: ["BetaRenamed"], auto_translate: false });
});

test("confirm popover attaches to open modal dialog rather than document.body", async () => {
  const bodyChildren = [], modalChildren = [];
  const modalDlg = { appendChild(el) { modalChildren.push(el); } };
  const PR = {
    t: s => s,
    esc: s => String(s),
    ls: { get: (_k, d) => d, set() {} },
    el: (_tag, _attrs, html) => ({
      classList: { add() {}, remove() {} },
      addEventListener() {},
      querySelector: () => ({ focus() {}, select() {} }),
      contains: () => false,
      remove() {},
      style: {},
      offsetWidth: 200,
      offsetHeight: 100,
      html,
    }),
  };
  const context = {
    window: { PR },
    PR,
    document: {
      body: { appendChild(el) { bodyChildren.push(el); } },
      querySelector: sel => (sel === "dialog:modal" ? modalDlg : null),
      addEventListener() {},
      removeEventListener() {},
    },
    innerWidth: 1200,
    innerHeight: 800,
    requestAnimationFrame: fn => fn(),
    setTimeout,
  };
  vm.runInNewContext(source("common/confirm.js"), context);
  PR.confirm({ title: "Delete?" });
  assert.equal(modalChildren.length, 1);
  assert.equal(bodyChildren.length, 0);
});

test("importFiles reads open dialog none choice before closing dialog inside auto-translate category", async () => {
  const apiUrls = [];
  let dlgOpen = false;
  const afterNoneBtn = { dataset: { after: "none" }, classList: { toggle() {} }, disabled: false };
  const makeStub = () => ({
    value: "",
    hidden: false,
    disabled: false,
    innerHTML: "",
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    addEventListener() {},
    querySelector: () => ({ innerHTML: "" }),
  });
  const nodes = {
    "#importDlg": {
      classList: {
        add() { dlgOpen = true; },
        remove() { dlgOpen = false; },
        contains: c => c === "open" && dlgOpen,
      },
      querySelector: () => ({ innerHTML: "" }),
      addEventListener() {},
    },
    "#afterSeg .on": afterNoneBtn,
    "#impModel": { value: "", insertAdjacentHTML() {} },
    "#impTarget": { value: "vi" },
    "#arxivRef": { value: "", focus() {} },
    "#fileInput": { value: "", addEventListener() {} },
    "#importBtn": makeStub(),
    "#dropOverlay": makeStub(),
  };
  const listeners = {};
  const PR = {
    t: s => s,
    esc: s => String(s),
    icon: () => "",
    target: "vi",
    targetName: () => "Vietnamese",
    opt: () => "",
    $: (sel) => (sel === "#afterSeg .on" ? (dlgOpen ? afterNoneBtn : null) : nodes[sel] || makeStub()),
    $$: () => [],
    ls: { get: (_k, d) => d ?? { after: "none", scope: "all" }, set() {} },
    toast() {},
    confirmMineruCloudUpload: async () => true,
    api: async (url) => {
      apiUrls.push(url);
      if (url === "/api/chat/models") return { models: [], translate: "" };
      return { id: "p1", new: true };
    },
    lib: {
      engine: "codex",
      engineLabel: "Codex",
      tag: "Weekly",
      folderAutoTranslate: () => true,
      load: async () => {},
      select() {},
    },
  };
  const context = {
    window: { PR, addEventListener() {} },
    document: { addEventListener() {} },
    setTimeout: () => 0,
  };
  vm.runInNewContext(source("library/import.js"), context);

  // Drop/import while dialog is open with "none" selected must send translate=0
  const dropListeners = {};
  context.window.addEventListener = (name, fn) => { dropListeners[name] = fn; };
  vm.runInNewContext(source("library/import.js"), context);
  PR.openImport();
  assert.equal(dlgOpen, true);
  await dropListeners.drop({
    preventDefault() {},
    dataTransfer: { types: ["Files"], files: [{ name: "test.pdf", type: "application/pdf" }] },
  });
  const impUrl = apiUrls.find(u => u.startsWith("/api/import?"));
  assert.match(impUrl, /translate=0/);
});

test("folder dialog offers translating existing PDFs and sends the choice", async () => {
  const { L, PR, apiCalls } = makeEnv();
  const made = [];
  const el = PR.el;
  PR.el = (...args) => { const n = el(...args); made.push(n); return n; };
  L.load = async () => {};
  L.useProjects([{ id: "p1", path: "/tmp/pack", category: "Pack", auto_translate: true, papers: [] }]);
  L.openFolderDialog({ mode: "edit", category: "Pack" });
  const [dlg, box] = made;
  const change = (attr, checked) => dlg.dispatch("change", { target: { checked, matches: s => s === `[${attr}]` } });
  assert.match(box.innerHTML, /data-fp-existing/);
  change("data-fp-auto", false);
  assert.doesNotMatch(box.innerHTML, /data-fp-existing/);
  change("data-fp-auto", true);
  change("data-fp-existing", true);
  const btn = { disabled: false, dataset: { fp: "submit" } };
  dlg.dispatch("click", { target: { closest: () => btn } });
  await new Promise(resolve => setImmediate(resolve));
  const call = apiCalls.find(c => c.url === "/api/library/project-folder");
  assert.equal(call.opts.body.translate_existing, true);
  assert.equal(call.opts.body.auto_translate, true);
});

test("linked folder papers sort by file name and show the file number only there", () => {
  const { PR, L } = makeEnv();
  L.useProjects([{ id: "p1", path: "/tmp/pack", category: "Pack", papers: ["a", "b", "c"],
    files: { a: "1 - X/10 Grimm 2005.pdf", b: "1 - X/02 Maki 2024.pdf", c: "1 - X/2026 report.pdf" } }]);
  const items = ["z", "c", "a", "b"].map(id => ({ id, title_en: id }));
  assert.deepEqual(items.slice().sort(L.byFile("Pack/1 - X")).map(i => i.id), ["b", "a", "c", "z"]);
  assert.equal(L.fileNo(L.folderFile("b", "Pack/1 - X")), "02");
  assert.equal(L.fileNo(L.folderFile("c", "Pack")), "");
  assert.equal(L.folderFile("b", "Other"), "");
  assert.equal(L.folderFile("b", null), "1 - X/02 Maki 2024.pdf");
  const rows = PR.catTree.rows(["Pack"], items.map(i => ({ ...i, tags: ["Pack"] })), { open: () => true, sort: (c, p) => p.slice().sort(L.byFile(c)) });
  assert.deepEqual(Array.from(rows, r => r.item?.id).filter(Boolean), ["b", "a", "c", "z"]);
});

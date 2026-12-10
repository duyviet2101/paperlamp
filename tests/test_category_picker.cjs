const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function loadScript(rel, sandbox) {
  const file = path.join(__dirname, "..", "easyread", "web", "js", rel);
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
}

function makeEl(tag) {
  const attrs = {};
  const classes = new Set();
  const children = [];
  const listeners = {};
  const el = {
    tagName: tag.toUpperCase(),
    id: "",
    value: "",
    placeholder: "",
    hidden: false,
    innerHTML: "",
    style: {},
    children,
    parentElement: null,
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
    },
    set className(v) { classes.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => classes.add(c)); },
    get className() { return [...classes].join(" "); },
    setAttribute: (k, v) => { attrs[k] = String(v); },
    getAttribute: (k) => attrs[k] ?? null,
    removeAttribute: (k) => { delete attrs[k]; },
    append: (...nodes) => { nodes.forEach((n) => { n.parentElement = el; children.push(n); }); },
    querySelector: (sel) => sel === "button" ? children.find((c) => c.tagName === "BUTTON") : null,
    closest: (sel) => sel === "dialog" ? { addEventListener: () => {} } : null,
    getClientRects: () => [{ left: 10, top: 10, width: 200, height: 32 }],
    getBoundingClientRect: () => ({ left: 10, top: 10, right: 210, bottom: 42, width: 200, height: 32 }),
    focus: () => {},
    select: () => {},
    addEventListener: (ev, fn) => { listeners[ev] = fn; },
  };
  return el;
}

test("categoryPicker uses a language-neutral plus sign for creating a category and filters options", () => {
  const wrap = makeEl("div");
  const input = makeEl("input");
  input.id = "folderField";
  const toggle = makeEl("button");
  toggle.setAttribute("aria-label", "Choose category");
  wrap.append(input, toggle);

  const PR = {
    lib: {},
    t: (s) => s,
    esc: (s) => String(s || ""),
    icon: (name) => `<svg data-icon="${name}"></svg>`,
  };
  const document = {
    createElement: (tag) => makeEl(tag),
    addEventListener: () => {},
  };
  const windowObj = { PR, addEventListener: () => {} };
  loadScript("library/category-picker.js", {
    window: windowObj,
    document,
    PR,
    innerHeight: 800,
    AbortController,
  });

  const changes = [];
  const options = () => [
    { key: "ABM", label: "ABM" },
    { key: "NLP", label: "NLP" },
  ];
  const picker = PR.lib.categoryPicker(input, options, (v) => changes.push(v), true);
  input.onclick();
  const menu = wrap.children[2];
  assert.equal(menu.hidden, false);
  assert.ok(menu.innerHTML.includes("+ 新建分类…"));
  assert.ok(!menu.innerHTML.includes("＋"));

  input.value = "nl";
  input.oninput();
  assert.ok(menu.innerHTML.includes("NLP"));
  assert.ok(!menu.innerHTML.includes("ABM"));
  assert.equal(changes.at(-1), "nl");

  picker.set("ABM", "ABM");
  assert.equal(input.value, "ABM");
  assert.equal(menu.hidden, true);
});

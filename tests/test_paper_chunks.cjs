const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

function reader({ progress = { block: "p45", off: 0.5 }, hash = "", search = "" } = {}) {
  const blocks = Array.from({ length: 96 }, (_, i) => ({ id: "p" + i, type: "para", page: 1, zh: "译文 " + i, en: "Original " + i }));
  blocks[75] = { id: "fig", type: "figure", num: "4", page: 1, caption_en: "Placeholder" };
  blocks[94] = { id: "refs", type: "references", page: 1, en: "References" };
  const mounts = [], frames = [], scrolled = [], events = [];
  const paper = {
    innerHTML: "",
    getBoundingClientRect: () => ({ left: 0, width: 100 }),
    querySelectorAll() {
      return [...this.innerHTML.matchAll(/<div aria-hidden="true" data-paper-chunk="(\d+)"[^>]*><\/div>/g)]
        .map(([marker, id]) => ({
          dataset: { paperChunk: id },
          replaceWith: content => { assert.ok(content.prepared); this.innerHTML = this.innerHTML.replace(marker, () => content.html); },
        }));
    },
  };
  const PR = {
    state: { paper: { blocks, meta: { pages: [{ n: 1, img: "page.webp" }] }, translation: { done_pages: [1] },
      references: [{ id: "Smith-2025", text: "*Journal* https://example.com/_paper_/" }] },
    reader: { progress }, discussion: { entries: [] } },
    store: { mode: "server" }, t: s => s, esc: s => String(s ?? ""), icon: () => "", imageUrl: s => s,
    $: s => s === "#paper" ? paper : null, emit: (event, node) => events.push([event, node?.prepared]), on() {},
    pageCapHtml: () => "", layoutMargin() {}, throttle: fn => fn,
    readingLine: () => 240, myNotes: () => [{ anchor: "p25" }], noteBlocks: note => [note.anchor],
    prepareReadingBlocks(content) { content.prepared = true; mounts.push(content.html); },
  };
  const document = {
    documentElement: { dataset: {} }, body: { classList: { toggle() {} } },
    addEventListener() {}, elementFromPoint: () => null,
    getElementById: id => id === "paper" ? paper : paper.innerHTML.includes('id="' + id + '"')
      ? { id, closest: () => null, getBoundingClientRect: () => ({ top: 650, height: 50 }) } : null,
    createElement: () => ({ content: {}, set innerHTML(html) { this.content.html = html; } }),
  };
  const history = { state: null, replaceState(_, __, hash) { history.hash = hash; } };
  const sandbox = vm.createContext({ window: { PR, addEventListener() {}, scrollTo: pos => scrolled.push(pos) }, document,
    URL, URLSearchParams, innerHeight: 800, scrollY: 0, history, location: { hash, search },
    IntersectionObserver: class { observe() {} unobserve() {} disconnect() {} },
    requestAnimationFrame: fn => frames.push(fn), setTimeout() {}, clearTimeout() {} });
  for (const file of ["vendor/markdown-it.js", "js/common/markup.js", "js/reader/paper-chunks.js", "js/reader/render.js", "js/reader/actions.js"]) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, "../easyread/web", file), "utf8"), sandbox, { filename: file });
  }
  PR.renderPaper(true);
  return { PR, paper, mounts, events, history, scrolled };
}

test("chunked reader mounts resume and note anchors first, then prepares deferred blocks before navigation", () => {
  const { PR, paper, mounts, events, history, scrolled } = reader();
  for (const id of ["p0", "p45", "p25"]) assert.match(paper.innerHTML, new RegExp('id="b-' + id + '"'));
  assert.match(paper.innerHTML, /data-paper-chunk/);
  assert.doesNotMatch(paper.innerHTML, /id="b-fig"|id="ref-Smith-2025"/);
  PR.jumpTo("ref-Smith-2025", { noFlash: true, instant: true });
  assert.equal(history.hash, "#ref-Smith-2025");
  assert.ok(scrolled.length);
  assert.doesNotMatch(paper.innerHTML, /data-paper-chunk/);
  assert.match(paper.innerHTML, /class="fig-missing"/);
  assert.match(paper.innerHTML, /id="ref-Smith-2025" class="plain"/);
  assert.match(paper.innerHTML, /<em>Journal<\/em> <a href="https:\/\/example.com\/_paper_\//);
  assert.ok(mounts.some(html => html.includes("译文 70") && html.includes("Original 70")));
  assert.ok(events.some(([event, prepared]) => event === "paper-chunk" && prepared));
});

test("initial deep links mount their block and citation returns or ratio-only progress render fully", () => {
  const linked = reader({ hash: "#b-fig" });
  assert.match(linked.paper.innerHTML, /id="b-fig"/);
  assert.match(linked.paper.innerHTML, /data-paper-chunk/);
  for (const options of [{ search: "?cite_return=visit" }, { progress: { ratio: 0.6 } }]) {
    assert.doesNotMatch(reader(options).paper.innerHTML, /data-paper-chunk/);
  }
});

test("fragments use the live bilingual order and single-language preference", () => {
  const PR = {
    state: {}, prefs: { mode: "bi", biOrder: "original", lead: "translation" },
    el: () => ({ addEventListener() {} }), on() {},
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../easyread/web/js/reader/reading-language.js"), "utf8"), {
    window: { PR }, document: { body: { append() {} }, addEventListener() {} },
  });
  const order = [];
  const translation = { classList: { contains: name => name === "zh", add: name => assert.equal(name, "paired-translation") },
    before: () => order.push("original first"), after: () => order.push("translation first") };
  const original = { parentElement: { children: [translation] } };
  const fragment = { querySelectorAll: selector => selector === ".en" ? [original] : [] };
  PR.prepareReadingBlocks(fragment);
  PR.prefs.mode = "zh";
  PR.prepareReadingBlocks(fragment);
  PR.prefs.lead = "original";
  PR.prepareReadingBlocks(fragment);
  assert.deepEqual(order, ["original first", "translation first", "original first"]);
});

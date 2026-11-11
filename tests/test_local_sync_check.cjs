const { test } = require("node:test");
const assert = require("node:assert/strict");
const sync = require("../electron/local-sync-check.cjs");

const commit = (sha, date, message, parents = 1) => ({
  sha, parents: Array(parents).fill({}), commit: { message, author: { date } },
});

function fakeFetch(table) {
  const urls = [];
  const impl = async url => {
    urls.push(url);
    const repo = Object.keys(table).find(r => url.includes(`/repos/${r}/`));
    const body = table[repo];
    if (body === undefined) throw new Error("offline");
    if (typeof body === "number") return { ok: false, status: body, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => body };
  };
  return { impl, urls };
}

const marks = {
  paperread: { repo: "YuriyLin/PaperRead", base: "aaaaaaaaaaaa" },
  easyread: { repo: "Edwardxlai/easyread", base: "bbbbbbbbbbbb" },
};

test("compares each repo from its build mark to main and skips merges", async () => {
  const f = fakeFetch({
    "YuriyLin/PaperRead": { total_commits: 3, commits: [
      commit("1111111aaa", "2026-11-01T00:00:00Z", "feat: one\n\nbody"),
      commit("2222222aaa", "2026-11-02T00:00:00Z", "Merge pull request #9", 2),
      commit("3333333aaa", "2026-11-03T00:00:00Z", "fix: three"),
    ] },
    "Edwardxlai/easyread": { total_commits: 0, commits: [] },
  });
  const found = await sync.check(marks, f.impl);
  assert.deepEqual(f.urls, [
    "https://api.github.com/repos/YuriyLin/PaperRead/compare/aaaaaaaaaaaa...main",
    "https://api.github.com/repos/Edwardxlai/easyread/compare/bbbbbbbbbbbb...main",
  ]);
  assert.equal(found.length, 1);
  assert.equal(found[0].count, 2);
  assert.deepEqual(found[0].items.map(i => i.title), ["fix: three", "feat: one"]);  // newest first
  assert.equal(found[0].items[0].date, "2026-11-03");
});

test("offline, rate limit or missing marks show nothing", async () => {
  assert.deepEqual(await sync.check(marks, fakeFetch({ "YuriyLin/PaperRead": 403 }).impl), []);
  assert.deepEqual(await sync.check({ paperread: { repo: "x/y", base: "" } }, fakeFetch({}).impl), []);
  let shown = 0;
  const dialog = { showMessageBox: async () => { shown++; } };
  await sync.run({ dialog, getWindow: () => null, marks: null });
  await sync.run({ dialog, getWindow: () => null, marks, fetchImpl: fakeFetch({}).impl });
  assert.equal(shown, 0);
});

test("dialog lists both repos, caps the titles, and only has an OK button", async () => {
  const many = Array.from({ length: 11 }, (_, i) => commit(`${i}`.padStart(7, "0"), `2026-10-${String(i + 10)}T00:00:00Z`, `change ${i}`));
  const f = fakeFetch({
    "YuriyLin/PaperRead": { total_commits: 11, commits: many },
    "Edwardxlai/easyread": { total_commits: 1, commits: [commit("ccccccc", "2026-11-05T00:00:00Z", "fix: footnotes")] },
  });
  const boxes = [];
  const win = { isDestroyed: () => false };
  await sync.run({ dialog: { showMessageBox: async (w, box) => boxes.push([w, box]) }, getWindow: () => win, marks, fetchImpl: f.impl });
  assert.equal(boxes.length, 1);
  const [w, box] = boxes[0];
  assert.equal(w, win);
  assert.deepEqual(box.buttons, ["OK"]);
  assert.match(box.detail, /PaperRead \(YuriyLin\/PaperRead\): 11 new commits since aaaaaaa/);
  assert.match(box.detail, /EasyRead \(Edwardxlai\/easyread\): 1 new commit since bbbbbbb/);
  assert.match(box.detail, /change 10/);
  assert.doesNotMatch(box.detail, /change 2\b/);
  assert.match(box.detail, /… and 3 more/);
  assert.match(box.detail, /fix: footnotes/);
});

test("more than 250 commits is shown as a lower bound", () => {
  const box = sync.format([{ label: "PaperRead", repo: "a/b", base: "abcdef123", count: 250, more: true, items: [] }]);
  assert.match(box.detail, /250\+ new commits/);
});

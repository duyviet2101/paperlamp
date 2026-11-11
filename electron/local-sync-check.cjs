// Local build only: on launch, tell the user when the two source repositories have commits this build lacks.
// scripts/local-update.sh writes electron/local-sync.json with the commits the build is based on:
//   PaperRead = merge-base of the local branch and origin/main, EasyRead = the synced-through marker.
// The check asks GitHub's compare API (no token) and only informs; updating stays a manual step.
// No marks file (dev run), no network, rate limit or an API error: nothing is shown.
const fs = require("fs");
const path = require("path");

const MARKS = path.join(__dirname, "local-sync.json");
const SOURCES = [["paperread", "PaperRead"], ["easyread", "EasyRead"]];
const SHOWN = 8;

function readMarks(file = MARKS) {
  try { return JSON.parse(fs.readFileSync(file, "utf8")); } catch (_) { return null; }
}

async function compare(repo, base, fetchImpl = fetch) {
  const res = await fetchImpl(`https://api.github.com/repos/${repo}/compare/${base}...main`, {
    headers: { Accept: "application/vnd.github+json", "User-Agent": "PaperRead-local-build" },
    signal: AbortSignal.timeout(10000),
  });
  if (!res.ok) throw new Error(`GitHub ${res.status} for ${repo}`);
  const data = await res.json();
  const commits = (data.commits || []).filter(c => (c.parents || []).length < 2);
  return {
    count: commits.length,
    more: (data.total_commits || 0) > (data.commits || []).length,  // compare lists at most 250 commits
    // newest first
    items: commits.reverse().map(c => ({
      sha: String(c.sha || "").slice(0, 7),
      date: String((c.commit && c.commit.author && c.commit.author.date) || "").slice(0, 10),
      title: String((c.commit && c.commit.message) || "").split("\n")[0],
    })),
  };
}

async function check(marks, fetchImpl = fetch) {
  const found = [];
  for (const [key, label] of SOURCES) {
    const mark = marks && marks[key];
    if (!mark || !mark.repo || !mark.base) continue;
    try {
      const result = await compare(mark.repo, mark.base, fetchImpl);
      if (result.count) found.push({ label, repo: mark.repo, base: mark.base, ...result });
    } catch (_) { /* offline or API trouble: say nothing about this source */ }
  }
  return found;
}

function format(found) {
  const detail = found.map(f => {
    const head = `${f.label} (${f.repo}): ${f.count}${f.more ? "+" : ""} new commit${f.count === 1 ? "" : "s"} since ${f.base.slice(0, 7)}`;
    const lines = f.items.slice(0, SHOWN).map(i => `  • ${i.date} ${i.title}`);
    if (f.items.length > SHOWN) lines.push(`  … and ${f.items.length - SHOWN} more`);
    return [head, ...lines].join("\n");
  }).join("\n\n");
  return {
    type: "info",
    message: "The source repositories have new commits",
    detail: `${detail}\n\nThis build does not include them yet. Ask for an update when you want them.`,
    buttons: ["OK"],
  };
}

async function run({ dialog, getWindow, marks = readMarks(), fetchImpl = fetch }) {
  if (!marks) return;
  const found = await check(marks, fetchImpl);
  if (!found.length) return;
  const win = getWindow();
  const box = format(found);
  await (win && !win.isDestroyed() ? dialog.showMessageBox(win, box) : dialog.showMessageBox(box));
}

module.exports = { readMarks, compare, check, format, run };

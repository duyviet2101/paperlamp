"""Apply an EasyRead (Edwardxlai/easyread) commit to this PaperRead checkout.

EasyRead moved its modules into sub-packages (easyread/translate/x.py, easyread/pdf/x.py, …) after
PaperRead forked; PaperRead keeps them flat (easyread/x.py). This script rewrites the paths in the
commit's diff and applies it with a three-way merge, so unchanged context merges automatically and
real differences show up as normal conflict markers.

    .venv/bin/python scripts/local_port_easyread.py <commit> [--tests] [--check]

    --tests   also port tests (paths and easyread.<pkg>.x imports are rewritten)
    --check   only report whether it would apply
    --exclude=a,b  skip these EasyRead paths (substring match), e.g. files PaperRead does not have

Afterwards: resolve conflicts (git status), run the tests, port English strings with
scripts/local_port_strings.py, commit, and record the commit in docs/easyread-sync.md.
Run `git fetch easyread` first (the remote is added by scripts/local-update.sh).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLAT = ("app", "chat", "engines", "export", "library", "pdf", "server", "translate")
SKIP = re.compile(r"^(CHANGELOG\.md|README.*|docs/|installer/|package(-lock)?\.json|pyproject\.toml|easyread/__init__\.py|"
                  r"easyread/web/i18n/|\.github/)")
TEST_IMPORT = re.compile(r"\beasyread\.(?:%s)\.(\w+)" % "|".join(FLAT))


def git(*args, check=True, **kw) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check, **kw).stdout


def map_path(path: str, tests: bool) -> str | None:
    if SKIP.match(path):
        return None
    m = re.match(r"easyread/(%s)/(.+)$" % "|".join(FLAT), path)
    if m:
        name = m.group(2)
        if m.group(1) == "server" and name == "server.py":
            return "easyread/server.py"
        return "easyread/" + name
    if path.startswith("tests/"):
        if not tests:
            return None
        parts = path.split("/")
        if parts[1] in ("web", "desktop"):
            return None  # node tests use EasyRead's harness
        return "tests/" + parts[-1]
    return path


EXCLUDE: list[str] = []


def rewrite(diff: str, tests: bool) -> tuple[str, list[str]]:
    out, skipped, keep = [], [], True
    for chunk in re.split(r"(?m)^(?=diff --git )", diff):
        if not chunk.startswith("diff --git "):
            continue
        m = re.match(r"diff --git a/(\S+) b/(\S+)", chunk)
        a, b = m.group(1), m.group(2)
        na, nb = map_path(a, tests), map_path(b, tests)
        if any(x and x in b for x in EXCLUDE):
            na = None
        if na is None or nb is None:
            skipped.append(b)
            continue
        chunk = chunk.replace(f"diff --git a/{a} b/{b}", f"diff --git a/{na} b/{nb}", 1)
        chunk = re.sub(rf"(?m)^--- a/{re.escape(a)}$", f"--- a/{na}", chunk)
        chunk = re.sub(rf"(?m)^\+\+\+ b/{re.escape(b)}$", f"+++ b/{nb}", chunk)
        chunk = re.sub(rf"(?m)^(rename|copy) from {re.escape(a)}$", rf"\1 from {na}", chunk)
        chunk = re.sub(rf"(?m)^(rename|copy) to {re.escape(b)}$", rf"\1 to {nb}", chunk)
        if nb.startswith("tests/"):
            chunk = TEST_IMPORT.sub(r"easyread.\1", chunk)
        out.append(chunk)
    return "".join(out), skipped


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    commit, tests, check = args[0], "--tests" in sys.argv, "--check" in sys.argv
    for a in sys.argv[1:]:
        if a.startswith("--exclude="):
            EXCLUDE.extend(a.split("=", 1)[1].split(","))
    parents = git("rev-list", "--parents", "-n", "1", commit).split()
    diff = git("diff", "--binary", "--full-index", f"{parents[1]}", commit)
    patch, skipped = rewrite(diff, tests)
    if skipped:
        print("skipped:", ", ".join(skipped))
    if not patch.strip():
        print("nothing to apply")
        return 0
    cmd = ["apply", "--3way", "--whitespace=nowarn"] + (["--check"] if check else [])
    res = subprocess.run(["git", *cmd], cwd=ROOT, input=patch, capture_output=True, text=True)
    print(res.stdout + res.stderr)
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())

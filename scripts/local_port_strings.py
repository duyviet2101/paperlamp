"""Copy English strings for ported EasyRead code into PaperRead's en.json.

    .venv/bin/python scripts/local_port_strings.py [git-ref]   # default ref: easyread/main

Every PR.t("…") / tr("…") key used in PaperRead that has no English yet is looked up in EasyRead's
en.json (both projects key the catalogue by the Chinese source text). Prints keys still missing.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EN = ROOT / "easyread/web/i18n/en.json"
REF = sys.argv[1] if len(sys.argv) > 1 else "easyread/main"
KEY = re.compile(r"""\b(?:PR\.t|tr)\(\s*("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')""")


def unquote(lit: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), lit[1:-1])


def main() -> int:
    ours = json.loads(EN.read_text(encoding="utf-8"))
    theirs = json.loads(subprocess.run(["git", "show", f"{REF}:easyread/web/i18n/en.json"], cwd=ROOT,
                                       capture_output=True, text=True, check=True).stdout)
    used = set()
    for path in list((ROOT / "easyread").rglob("*.py")) + list((ROOT / "easyread/web/js").rglob("*.js")):
        for m in KEY.finditer(path.read_text(encoding="utf-8", errors="ignore")):
            used.add(unquote(m[1]))
    added, missing = 0, []
    for key in sorted(used):
        if not re.search("[一-鿿]", key) or key in ours:
            continue
        if key in theirs:
            ours[key] = theirs[key]
            added += 1
        else:
            missing.append(key)
    EN.write_text(json.dumps(ours, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"added {added} strings from {REF}")
    for key in missing:
        print("missing:", key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

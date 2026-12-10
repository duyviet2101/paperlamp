"""Local patch helper: list missing English and Vietnamese interface translations.

The upstream checker (scripts/i18n_check.py) skips easyread/research/, web/src/, and lines marked
i18n-ok / i18n-dom, so new upstream features can leak Chinese into the English UI. Run this after
pulling upstream; add any real UI strings it prints to easyread/web/i18n/en.json and
add translations for new English keys to vi.json.

    .venv/bin/python scripts/local_i18n_scan.py          # exit 1 when something is missing
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import i18n_check as ic  # noqa: E402

EN = json.loads((ROOT / "easyread/web/i18n/en.json").read_text(encoding="utf-8"))
HAN = re.compile("[一-鿿]")
# Intentional Chinese: language names in the language picker, Chinese-only date format, citation style, console logs.
IGNORE = {"繁中", "简中", "繁體中文", "简体中文", "月", "日 周", "日一二三四五六", "重置", ", 等"}
IGNORE_PREFIX = ("[Export]", "[MindElixir]")


def _segments(lit: str):
    if "<" in lit or ">" in lit:
        yield from re.findall(r'(?:placeholder|title|aria-label|alt)="([^"]*)"', lit)
        for seg in re.split(r"<[^>]*>|<[^>]*$|^[^<]*>", lit):
            yield from re.split(r"\$\{[^}]*\}", seg)
    else:
        yield lit


def main() -> int:
    missing: dict[str, str] = {}

    def add(seg: str, where: str):
        if "\n" in seg and re.search(r"\b(const|function|return|let)\b", seg):
            return  # a regex literal confused the string scanner (markup.js)
        seg = seg.strip()
        if seg and HAN.search(seg) and seg not in EN and seg not in IGNORE and not seg.startswith(IGNORE_PREFIX):
            missing.setdefault(seg, where)

    web = ROOT / "easyread/web"
    files = sorted((web / "js").rglob("*.js")) + sorted(p for p in (web / "src").rglob("*") if p.suffix in (".js", ".ts", ".tsx"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        code = ic._strip_js_comments(text)
        for m in re.finditer(ic._JS_STR, code, re.S):
            lit = m[0]
            if not HAN.search(lit):
                continue
            where = f"{path.relative_to(ROOT)}:{code.count(chr(10), 0, m.start()) + 1}"
            if re.search(r"\.includes\(\s*$", code[max(0, m.start() - 12):m.start()]):
                continue  # keyword matching against backend messages, not shown text
            wrapped = bool(re.search(r"\bt\(\s*$", code[max(0, m.start() - 6):m.start()])) and not lit.startswith("`")
            body = ic._unquote(lit)
            if wrapped:
                if body not in EN:
                    add(body, where)
            else:
                for seg in _segments(body):
                    add(seg, where)
    for path in sorted((ROOT / "easyread/research").rglob("*.py")):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for m in re.finditer(r'\btr\(\s*("(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\')', line):
                add(ic._unquote(m[1]), f"{path.relative_to(ROOT)}:{no}")
    for seg, where in missing.items():
        print(f"{where}: {seg[:120]}")
    vi_path = ic.EN.with_name("vi.json")
    vi = json.loads(vi_path.read_text(encoding="utf-8")) if vi_path.exists() else {}
    missing_vi = [key for key in EN if not vi.get(key)]
    for key in missing_vi:
        print(f"Missing Vietnamese: {key}")
    print(f"{len(missing)} Chinese interface strings without English", file=sys.stderr)
    print(f"{len(missing_vi)} English entries without Vietnamese", file=sys.stderr)
    return 1 if missing or missing_vi else 0


if __name__ == "__main__":
    raise SystemExit(main())

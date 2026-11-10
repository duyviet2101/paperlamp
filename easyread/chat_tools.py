"""Tools for API chat models: read the paper and look at the original PDF pages.

Claude Code gets the Read tool and opens paper.json / page images by itself. API models
(OpenAI-compatible /chat/completions) have no file access, so we expose the same
abilities as function tools. Everything is read-only and confined to one paper folder.
"""
from __future__ import annotations

import base64
import io
import json
import re
from contextlib import closing
from pathlib import Path

from . import pdfwork
from .prompts import _block_text

MAX_ROUNDS = 8          # tool rounds per answer
TEXT_BUDGET = 24000     # characters returned by one text tool call
IMAGE_WIDTH = 1600      # pixels across the rendered region

SPECS = [
    {"type": "function", "function": {
        "name": "read_paper",
        "description": "Read the paper's full text (original English and translation, if any) for a page range. "
                       "Use it when the question needs parts of the paper that are not in the context.",
        "parameters": {"type": "object", "properties": {
            "first_page": {"type": "integer", "description": "First page, 1-based"},
            "last_page": {"type": "integer", "description": "Last page, inclusive (defaults to first_page)"}},
            "required": ["first_page"]}}},
    {"type": "function", "function": {
        "name": "search_paper",
        "description": "Find paragraphs of the paper that contain a word or phrase (case-insensitive). Returns block id, page and text.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "view_page",
        "description": "Look at the ORIGINAL PDF page as an image: figures, tables, equations, layout, or symbols the text may have lost. "
                       "Optionally zoom into a region given as fractions of the page [x0, y0, x1, y1] (0 = left/top, 1 = right/bottom), "
                       "e.g. [0, 0, 1, 0.33] for the top third. Zoom in when small symbols are unclear.",
        "parameters": {"type": "object", "properties": {
            "page": {"type": "integer", "description": "Page number, 1-based"},
            "region": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}},
            "required": ["page"]}}},
    {"type": "function", "function": {
        "name": "read_notes",
        "description": "Read the reader's own highlights and notes on this paper.",
        "parameters": {"type": "object", "properties": {}}}},
]

PROMPT_HINT = ("You can call tools: read_paper / search_paper for the full text, view_page to see the original PDF page "
               "(zoom with region for small symbols, figures, tables and equations), read_notes for the reader's marks. "
               "Use them whenever the context above is not enough; do not guess what a page shows.\n")


def _pages(root: Path) -> int:
    try:
        with pdfwork.open_pdf(root / "source.pdf") as doc:
            return len(doc)
    except Exception:  # noqa: BLE001
        return 0


def _block_line(b: dict) -> str:
    text = b.get("en") or b.get("caption_en") or _block_text(b)
    if b.get("type") == "list":
        text = "\n".join("- " + (it.get("en") or it.get("zh", "")) for it in b.get("items", []))
    elif b.get("type") == "table":
        rows = b.get("head", []) + b.get("rows", [])
        text = (text or "") + "\n" + "\n".join(" | ".join(str(c) for c in row) for row in rows)
    tr_text = b.get("zh") or b.get("caption_zh") or ""
    out = f"[{b.get('id', '')}] page {b.get('page', '?')}\n{text}"
    if tr_text and tr_text != text:
        out += f"\n(translation) {tr_text}"
    return out


def _clip(parts: list[str]) -> str:
    out, used = [], 0
    for p in parts:
        if used + len(p) > TEXT_BUDGET:
            out.append(f"... truncated; ask for fewer pages ({len(parts) - len(out)} more blocks)")
            break
        out.append(p)
        used += len(p) + 2
    return "\n\n".join(out)


def _blocks(root: Path) -> list[dict]:
    try:
        return json.loads((root / "paper.json").read_text(encoding="utf-8")).get("blocks", [])
    except (OSError, ValueError):
        return []


def read_paper(root: Path, first_page: int, last_page: int | None = None) -> str:
    a = int(first_page)
    b = int(last_page or a)
    if b < a:
        a, b = b, a
    parts = [_block_line(x) for x in _blocks(root) if isinstance(x.get("page"), int) and a <= x["page"] <= b]
    return _clip(parts) if parts else f"No text blocks on pages {a}-{b} (the paper has {_pages(root)} pages)."


def search_paper(root: Path, query: str) -> str:
    q = (query or "").strip().lower()
    if not q:
        return "Empty query."
    hits = [_block_line(x) for x in _blocks(root) if q in json.dumps(x, ensure_ascii=False).lower()]
    return _clip(hits[:20]) if hits else f"No paragraph contains {query!r}."


def read_notes(root: Path) -> str:
    from . import chat  # same formatting the Claude path sees; imported late (chat imports this module)
    from .store import Workspace
    text = chat._marks(Workspace(root))
    return _clip([text]) if text else "The reader has no highlights or notes on this paper."


def view_page(root: Path, page: int, region=None) -> tuple[str, str | None]:
    total = _pages(root)
    page = int(page)
    if not 1 <= page <= max(total, 1):
        return f"Page {page} does not exist (the paper has {total} pages).", None
    box = [0.0, 0.0, 1.0, 1.0]
    if isinstance(region, (list, tuple)) and len(region) == 4:
        try:
            x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in region)
            if x1 - x0 > 0.02 and y1 - y0 > 0.01:
                box = [x0, y0, x1, y1]
        except (TypeError, ValueError):
            pass
    with pdfwork.open_pdf(root / "source.pdf") as doc:
        with closing(doc[page - 1]) as p:
            width_pt = p.get_width()
            scale = max(1.0, min(8.0, IMAGE_WIDTH / (width_pt * (box[2] - box[0]))))
            with closing(p.render(scale=scale)) as bitmap, bitmap.to_pil() as raw, raw.convert("RGB") as img:
                W, H = img.size
                part = img.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)))
                buf = io.BytesIO()
                part.save(buf, "JPEG", quality=85)
    label = f"Original PDF page {page}" + ("" if box == [0.0, 0.0, 1.0, 1.0] else f", region {[round(v, 3) for v in box]}")
    return label, "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def run(root: Path, name: str, raw_args: str) -> tuple[str, str | None]:
    """Execute one tool call → (text, optional image data URL). Errors come back as text for the model."""
    try:
        args = json.loads(raw_args or "{}")
        if not isinstance(args, dict):
            args = {}
    except ValueError:
        return "Arguments were not valid JSON.", None
    try:
        if name == "read_paper":
            return read_paper(root, args.get("first_page", 1), args.get("last_page")), None
        if name == "search_paper":
            return search_paper(root, str(args.get("query", ""))), None
        if name == "view_page":
            return view_page(root, args.get("page", 1), args.get("region"))
        if name == "read_notes":
            return read_notes(root), None
        return f"Unknown tool {name!r}.", None
    except Exception as e:  # noqa: BLE001  the model should see the failure, not the reader
        return f"Tool failed: {re.sub(r'/[^ ]+/', '', str(e))[:300]}", None

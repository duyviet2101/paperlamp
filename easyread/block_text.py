"""Read source markup from paper blocks without changing their stored content."""
from __future__ import annotations

import re
import unicodedata


MARKDOWN_LINK = re.compile(r"\[((?:\\.|[^\]\\\n])*)\]\([^)\s]*\)")


def source_texts(block: dict) -> list[str]:
    """Independent source-markup fragments; table cell translations are excluded."""
    if block.get("type") == "list":
        return [item.get("en", "") if isinstance(item, dict) else str(item) for item in block.get("items", [])]
    field = "caption_en" if block.get("type") in ("table", "figure") else "en"
    return [block.get(field) or ""]


def table_text(block: dict) -> str:
    lines = []
    for key in ("head", "rows"):
        rows = block.get(key)
        if not isinstance(rows, list) or not rows:
            continue
        if all(not isinstance(row, list) for row in rows):
            rows = [rows]
        lines.extend(" | ".join(map(str, row)) if isinstance(row, list) else str(row) for row in rows)
    return "\n".join(lines)


def compact_text(text: str) -> str:
    """Fold typography, case and spacing for source-to-glyph/text matching."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())

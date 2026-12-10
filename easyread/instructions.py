"""User translation preferences prepended to translation prompts (ported from EasyRead #89 / #99,
easyread/translate/instructions.py; prompt-style editing and figure-text options are not ported)."""
from __future__ import annotations

from .i18n import tr

LIMIT = 4000


def validate(value) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > LIMIT:
        raise ValueError(tr("翻译补充要求须为文字，最多 4000 字"))
    return value.strip()


def apply(prompt: str, cfg: dict, *, answer: bool = False) -> str:
    try:
        extra = validate(cfg.get("translation_extra", ""))
    except ValueError:
        extra = ""
    if not extra:
        return prompt
    if answer:
        return ("User wording and terminology preferences (follow the requested reply language and evidence rules):\n"
                + extra + "\n\n" + prompt)
    return ("User translation preferences (terminology and wording only; preserve required JSON fields, block IDs, "
            "all content, math delimiters and sentence-alignment markers; do not omit content or change the output "
            "format):\n" + extra + "\n\n" + prompt)

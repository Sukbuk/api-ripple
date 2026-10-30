from __future__ import annotations

import re


def escape_md_cell(value: str) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    text = text.replace("|", "\\|")
    text = re.sub(r"<([^>]+)>", r"`\1`", text)
    return text

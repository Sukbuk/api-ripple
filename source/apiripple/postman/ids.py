"""The "b." prefix on ACC and BIM 360 account, hub and project IDs.

The Data Management API wants the ID with a ``b.`` prefix (``b.c8b0c73d``); the ACC admin, issues
and BIM 360 APIs want it without. A user has one ID, so the collection keeps one variable for it
and a script derives ``<name>_with_b`` and ``<name>_without_b``. Each request uses the form its
own page asks for, read from the parameter's description. A page that accepts either, or does not
mention the prefix, uses the variable as the user entered it.
"""

from __future__ import annotations

import re
from collections.abc import Callable

# Parameter names that are the same ID in different APIs: projectId, project_id, hub_id, ...
FAMILY = frozenset({"projectid", "accountid", "hubid"})

WITH, WITHOUT, EITHER = "with", "without", "either"

# "b." as a word, or glued to the word before it ("prefix them withb.").
_B = r"(?:\bb\.|(?<=with)b\.)"
_EITHER = re.compile(
    rf"either\W+(?:\w+\W+){{0,4}}?{_B}|{_B}[^.]{{0,40}}\bor\s+(?:a\s+)?(?:\w+\W+){{0,3}}?without|"
    rf"\bUUID\b[^.]{{0,40}}\bor\b[^.]{{0,60}}{_B}",
    re.IGNORECASE,
)
_WITHOUT = re.compile(
    rf"(?:remov\w*|without|omit\w*|strip\w*|drop\w*)\W+(?:\w+\W+){{0,6}}?{_B}|"
    rf"{_B}\W+(?:\w+\W+){{0,4}}?(?:removed|omitted|dropped|stripped)",
    re.IGNORECASE,
)


def concept(name: str) -> str:
    """``projectId`` and ``project_id`` are the same concept."""
    return re.sub(r"[^a-z]", "", name.lower())


def id_form(description: str) -> str:
    """Which form a page asks for: ``with``, ``without``, ``either`` or ``""`` (not mentioned)."""
    text = re.sub(r"[“”\"'`]", " ", description or "")
    if not re.search(_B, text, re.IGNORECASE):
        return ""
    if _EITHER.search(text):
        return EITHER
    if _WITHOUT.search(text):
        return WITHOUT
    return WITH


def derived_name(canonical: str, form: str) -> str:
    return f"{canonical}_{'with_b' if form == WITH else 'without_b'}"


def id_script(canonicals: dict[str, set[str]], n: Callable[[str], str]) -> list[str]:
    """Pre-request lines that set the derived variables from the ID the user entered."""
    lines = [
        '// Derive the forms of the account, hub and project IDs with and without the "b." prefix.'
    ]
    for canonical in sorted(canonicals):
        forms = canonicals[canonical]
        name = n(canonical)
        lines.append(f'{{ const raw = pm.environment.get("{name}");')
        lines.append("  if (raw) {")
        if WITH in forms:
            lines.append(
                f'    pm.environment.set("{derived_name(name, WITH)}", '
                '/^b\\./.test(raw) ? raw : "b." + raw);'
            )
        if WITHOUT in forms:
            bare = derived_name(name, WITHOUT)
            lines.append(f'    pm.environment.set("{bare}", raw.replace(/^b\\./, ""));')
        lines.append("  } }")
    return lines

"""Pass IDs between requests: a test script on a list or create request sets the variable that a
later request puts in its path.

Everything is read from the data, never guessed from a name alone: the resource comes from the
last literal segment of the path (``.../items`` gives ``itemId``), the variable has to be used by
another request in the collection, and the place of the ID in the response comes from a saved JSON
example. A request with no example is left alone. A script never overwrites a value the user
already entered, so a typed project ID is not replaced by the first project in a list.
"""

from __future__ import annotations

import json
import re
from typing import Any

from apiripple.postman.ids import FAMILY, concept
from apiripple.postman.variables import Context

_LIST_KEYS = ("data", "results", "items", "value")


def response_id_expression(data: Any) -> str | None:
    """JavaScript for the first ``id`` in a response shaped like ``data``, or None."""
    if isinstance(data, dict):
        for key in _LIST_KEYS:
            found = data.get(key)
            if (
                isinstance(found, list)
                and found
                and isinstance(found[0], dict)
                and "id" in found[0]
            ):
                return f"json.{key}[0].id"
            if isinstance(found, dict) and "id" in found:
                return f"json.{key}.id"
        if "id" in data:
            return "json.id"
    if isinstance(data, list) and data and isinstance(data[0], dict) and "id" in data[0]:
        return "json[0].id"
    return None


def singular(word: str) -> str:
    word = re.sub(r"[^a-z]", "", word.lower())
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 2:
        return word[:-1]
    return word


def _literal(segment: str) -> bool:
    return not segment.startswith(":") and "{{" not in segment


def _sets(variable: str, expression: str) -> list[str]:
    return [
        "if (pm.response.code >= 200 && pm.response.code < 300) {",
        "  try {",
        "    const json = pm.response.json();",
        f"    const id = {expression};",
        f'    if (id && !pm.environment.get("{variable}")) {{',
        f'      pm.environment.set("{variable}", String(id));',
        "    }",
        "  } catch (e) {",
        '    console.warn("Could not read an ID from the response", e.message);',
        "  }",
        "}",
    ]


def apply(items: list[dict[str, Any]], ctx: Context) -> list[dict[str, str]]:
    """Add the test scripts; return ``[{request, variable}]`` for the review step.

    ``items`` are the request items in collection order.
    """
    # Concept of a path parameter -> (variable that holds it, the requests that use it).
    targets: dict[str, tuple[str, set[int]]] = {}
    for item in items:
        for v in item["request"]["url"].get("variable", []):
            key = concept(v["key"])
            name = v["value"].strip("{}")
            if key in FAMILY and key in ctx.families:
                name = ctx.n(ctx.families[key])  # the ID as the user enters it, not a derived form
            targets.setdefault(key, (name, set()))[1].add(id(item))

    chained: list[dict[str, str]] = []
    for item in items:
        request = item["request"]
        path = request["url"]["path"]
        if request["method"] not in ("GET", "POST") or not path or not _literal(path[-1]):
            continue
        target = targets.get(singular(path[-1]) + "id")
        if target is None or target[1] <= {id(item)}:  # no other request uses it
            continue
        expression = None
        for example in item.get("response", []):
            try:
                expression = response_id_expression(json.loads(example["body"]))
            except (ValueError, KeyError, TypeError):
                expression = None
            if expression:
                break
        if expression is None:
            continue
        item["event"] = [
            {
                "listen": "test",
                "script": {"type": "text/javascript", "exec": _sets(target[0], expression)},
            }
        ]
        chained.append({"request": item["name"], "variable": target[0]})
    return chained

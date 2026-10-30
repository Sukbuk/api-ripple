"""Text comparison for documents that carry no contract (url_list, feed).

CI-INV-1 (doc 33): a change to ordinary page text can never be labelled ``breaking``. This
wrapper runs the generic comparison and then caps every severity at ``docs``, so it holds by
construction and not by the wording of a rule.
"""

from __future__ import annotations

from typing import Any

from apiripple.diff.engine import PageChangeSet, diff_documents
from apiripple.parse.models import PageDocument

DETECTOR = "text@1"


def diff_text(key: str, previous: dict[str, Any] | None, current: PageDocument) -> PageChangeSet:
    change_set = diff_documents(page_key=key, previous=previous, current=current)
    for item in change_set.items:
        item.severity = "docs"
        item.detector = DETECTOR
        item.rule = item.rule or f"text:{item.category}"
    return change_set

"""Map a detector's output to a ``technical_risk`` the detector actually proved.

The rule (CI-INV-1): ``breaking`` needs a structured contract rule, either oasdiff or a native
OpenAPI rule with an id. The APS documentation parser reads prose and tables, so its strongest
claim is ``potential_breaking``. Text and feed detectors can never exceed ``docs_only``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

RISKS = ("breaking", "potential_breaking", "non_breaking", "docs_only", "unknown")
OPERATIONS = ("added", "modified", "removed", "info")
REVIEW_STATUSES = ("new", "saved", "reviewed", "dismissed")
DISMISS_REASONS = ("boilerplate", "irrelevant", "duplicate", "needs_evidence")

# Labels the UI shows; always text, never colour alone (CI-INV-2).
RISK_LABELS = {
    "breaking": "Breaking",
    "potential_breaking": "May break",
    "non_breaking": "Compatible",
    "docs_only": "Docs",
    "unknown": "Unclassified",
}

_CONTRACT_SEVERITIES = {"breaking", "potential_breaking", "non_breaking"}
_APS_SEVERITY_RISK = {
    "breaking": "potential_breaking",
    "potential_breaking": "potential_breaking",
    "additive": "non_breaking",
    "non_breaking": "non_breaking",
    "docs": "docs_only",
}
# Prose-like categories never carry a contract claim, whatever severity a parser guessed.
_PROSE_CATEGORIES = ("prose", "description", "content", "sample", "text")
_EVENT_OPERATION = {
    "added": "added",
    "removed": "removed",
    "info": "info",
    "modified": "modified",
    "renamed": "modified",
    "moved": "modified",
}


@dataclass(frozen=True)
class Classification:
    operation: str
    technical_risk: str
    risk_basis: str | None
    detector: str
    entity_ref: str
    field_path: str


def _operation(detail: dict[str, Any]) -> str:
    return _EVENT_OPERATION.get(str(detail.get("event") or "modified"), "modified")


def classify(change_type: str, detail: dict[str, Any]) -> Classification:
    """Classify one change row. Never claims more than the recorded rule supports."""
    severity = str(detail.get("severity") or "")
    rule = str(detail.get("rule") or "")
    detector = str(detail.get("detector") or "")
    path = str(detail.get("path") or "")
    risk = "unknown"
    basis: str | None = None

    if rule.startswith(("oasdiff:", "openapi:")):
        if severity in _CONTRACT_SEVERITIES:
            risk, basis = severity, rule
        elif severity == "docs":
            risk, basis = "docs_only", rule
        detector = detector or ("oasdiff@1" if rule.startswith("oasdiff:") else "openapi@1")
    elif detector.startswith(("text", "feed")) or change_type in ("feed", "text"):
        risk = "docs_only" if severity in ("docs", "") else "unknown"
        basis = f"{detector or 'text@1'}:{change_type}" if risk == "docs_only" else None
        detector = detector or "text@1"
    else:
        detector = detector or "aps@3"
        risk = _APS_SEVERITY_RISK.get(severity, "unknown")
        if change_type in _PROSE_CATEGORIES and risk != "unknown":
            risk = "docs_only"
        if risk != "unknown":
            basis = f"aps:{change_type}.{detail.get('event') or 'modified'}"

    if risk == "breaking" and not basis:
        risk = "unknown"  # an unsupported label is never stored
    return Classification(_operation(detail), risk, basis, detector, path, path)


def fingerprint(page_key: str, change_type: str, detail: dict[str, Any], seq: int = 0) -> str:
    """Detector-independent id for one change on one page, stable across rescans."""
    raw = "\x1f".join(
        (
            page_key,
            change_type,
            str(detail.get("path") or ""),
            str(detail.get("event") or "modified"),
            str(detail.get("message") or "")[:200],
            str(seq),
        )
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

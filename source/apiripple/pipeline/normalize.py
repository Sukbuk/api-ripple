from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from apiripple.parse.models import PageDocument, strip_enrichment

# CDN HTML paths embed a build slug that changes between deploys.
_CDN_BUILD_SLUG = re.compile(r"[a-z0-9-]+-api-documentation-main-\d+", re.I)


def _scrub_strings(value: Any) -> Any:
    if isinstance(value, str):
        return _CDN_BUILD_SLUG.sub("<build>", value)
    if isinstance(value, list):
        return [_scrub_strings(v) for v in value]
    if isinstance(value, dict):
        return {k: _scrub_strings(v) for k, v in value.items()}
    return value


def normalized_document_payload(doc: PageDocument) -> dict[str, Any]:
    """Document model for identity: excludes volatile CDN path and raw bytes hash."""
    data = doc.model_dump(mode="json", exclude={"prose_html", "cdn_source", "content_hash"})
    return _scrub_strings(strip_enrichment(data))


def normalized_document_hash(doc: PageDocument) -> str:
    payload = normalized_document_payload(doc)
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()

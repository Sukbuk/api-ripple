"""Serialising and packaging: stable bytes, so two exports of the same selection are identical."""

from __future__ import annotations

import io
import json
import re
import zipfile
from typing import Any

# A fixed timestamp keeps the zip itself byte-identical between exports.
_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80] or "collection"


def serialize(document: dict[str, Any]) -> bytes:
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def file_names(name: str) -> tuple[str, str, str]:
    """(collection file, environment file, zip) for a collection name."""
    slug = slugify(name)
    return (
        f"{slug}.postman_collection.json",
        f"{slug}.postman_environment.json",
        f"{slug}.postman.zip",
    )


def package_zip(name: str, collection: dict[str, Any], environment: dict[str, Any]) -> bytes:
    collection_file, environment_file, _ = file_names(name)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for filename, document in ((collection_file, collection), (environment_file, environment)):
            info = zipfile.ZipInfo(filename, date_time=_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, serialize(document))
    return buffer.getvalue()

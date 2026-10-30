from __future__ import annotations


def build_portal_url(
    portal_base: str,
    url_path_chain: list[str | None],
    doc_version: str,
) -> str:
    """Build aps.autodesk.com URL from TOC breadcrumb chain."""
    segments: list[str] = []
    for part in url_path_chain:
        if part is None or part == "":
            continue
        segments.append(part)

    if not segments:
        return portal_base.rstrip("/")

    if doc_version and doc_version not in segments:
        insert_at = 1 if len(segments) > 1 else len(segments)
        if len(segments) == 1:
            insert_at = 1
        segments.insert(insert_at, doc_version)

    path = "/".join(segments)
    return f"{portal_base.rstrip('/')}/{path}/"

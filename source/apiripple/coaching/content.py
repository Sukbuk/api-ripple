"""Deterministic coaching outline from stored documentation (C3)."""

from __future__ import annotations

from apiripple.coaching.models import Citation, CoachingBrief, SlideContent, SlideRole
from apiripple.coaching.redact import redact_deck_text
from apiripple.parse.models import HttpEndpoint, PageDocument


def _cite(doc: PageDocument) -> Citation:
    return Citation(
        page_id=doc.page_id,
        portal_url=doc.portal_url,
        content_hash=doc.content_hash,
        source_id=doc.source_id,
        doc_version=doc.doc_version,
    )


def _endpoint_summary(ep: HttpEndpoint) -> list[str]:
    lines: list[str] = []
    if ep.method and ep.resource_url:
        lines.append(f"{ep.method} {ep.resource_url}")
    if ep.auth_context:
        lines.append(f"Authentication: {ep.auth_context}")
    if ep.scopes:
        lines.append("Scopes: " + ", ".join(ep.scopes))
    if ep.description:
        lines.append(ep.description[:400])
    return lines


def _param_lines(ep: HttpEndpoint) -> list[str]:
    lines: list[str] = []
    for group, params in (
        ("URI parameters", ep.uri_parameters),
        ("Headers", ep.headers),
        ("Body parameters", ep.body_parameters),
    ):
        if not params:
            continue
        names = ", ".join(p.name for p in params[:12])
        lines.append(f"{group}: {names}")
    return lines


def _example_block(doc: PageDocument, ep: HttpEndpoint) -> str:
    if ep.request_example:
        return redact_deck_text(ep.request_example.strip()[:2000])
    for sample in ep.code_samples:
        if sample.content.strip():
            return redact_deck_text(sample.content.strip()[:2000])
    if ep.response_bodies:
        body = ep.response_bodies[0]
        if body.description:
            return redact_deck_text(body.description.strip()[:1200])
    return ""


def build_outline(
    brief: CoachingBrief,
    documents: dict[str, PageDocument],
    *,
    ordered_page_ids: list[str],
) -> list[SlideContent]:
    slides: list[SlideContent] = []
    api_titles = sorted({d.api_title or d.api_name for d in documents.values() if d.api_title})
    title_api = api_titles[0] if len(api_titles) == 1 else "Selected APIs"
    slides.append(
        SlideContent(
            role=SlideRole.COVER,
            title=f"Coaching: {title_api}",
            bullets=[
                f"Audience: {brief.audience}",
                f"Level: {brief.learner_level.value}",
                f"Goal: {brief.goal}",
                f"Session length: {brief.session_minutes} minutes",
            ],
        )
    )

    auth_contexts = sorted(
        {
            d.endpoint.auth_context.strip()
            for d in documents.values()
            if d.endpoint and d.endpoint.auth_context.strip()
        }
    )
    if auth_contexts:
        slides.append(
            SlideContent(
                role=SlideRole.CONCEPT,
                title="Authentication and prerequisites",
                bullets=auth_contexts[:8],
            )
        )
    else:
        slides.append(
            SlideContent(
                role=SlideRole.CONCEPT,
                title="Authentication and prerequisites",
                gap=True,
                gap_reason="No authentication context found in selected endpoint pages.",
                bullets=["Review official authentication docs before practice."],
            )
        )

    for page_id in ordered_page_ids:
        doc = documents.get(page_id)
        if doc is None:
            slides.append(
                SlideContent(
                    role=SlideRole.SECTION,
                    title=f"Missing: {page_id}",
                    gap=True,
                    gap_reason="Page is not in the registry or was removed.",
                    bullets=[],
                )
            )
            continue
        ep = doc.endpoint
        if ep is None:
            slides.append(
                SlideContent(
                    role=SlideRole.CONCEPT,
                    title=doc.display_name,
                    gap=True,
                    gap_reason="Selected page is not an HTTP reference.",
                    citations=[_cite(doc)],
                    bullets=[doc.portal_url] if doc.portal_url else [],
                )
            )
            continue

        slides.append(
            SlideContent(
                role=SlideRole.SECTION,
                title=doc.display_name,
                bullets=_endpoint_summary(ep),
                citations=[_cite(doc)],
            )
        )
        slides.append(
            SlideContent(
                role=SlideRole.REQUEST,
                title="Request anatomy",
                bullets=_param_lines(ep),
                citations=[_cite(doc)],
                gap=not _param_lines(ep) and not ep.method,
                gap_reason=(
                    "No parameters documented for this operation." if not _param_lines(ep) else ""
                ),
            )
        )
        example = _example_block(doc, ep)
        slides.append(
            SlideContent(
                role=SlideRole.REQUEST,
                title="Documented example",
                bullets=[] if example else ["No request or response example in synced docs."],
                code_block=example,
                citations=[_cite(doc)],
                gap=not example,
                gap_reason="No examples in source." if not example else "",
            )
        )

    if len(ordered_page_ids) > 1:
        workflow_lines = []
        for page_id in ordered_page_ids:
            doc = documents.get(page_id)
            if not doc or not doc.endpoint:
                continue
            ep = doc.endpoint
            workflow_lines.append(f"{ep.method} {ep.resource_url} — {doc.display_name}")
        slides.append(
            SlideContent(
                role=SlideRole.WORKFLOW,
                title="Practice sequence",
                bullets=workflow_lines,
            )
        )

    slides.append(
        SlideContent(
            role=SlideRole.EXERCISE,
            title="Practice exercise",
            bullets=[
                "Run each operation in order using your chosen client.",
                "Compare responses with the documented status codes and bodies.",
                "Note any gaps flagged on earlier slides and verify in the live portal.",
            ],
        )
    )
    slides.append(
        SlideContent(
            role=SlideRole.SUMMARY,
            title="Summary and next steps",
            bullets=[
                brief.goal,
                "Revisit flagged gaps in the official documentation.",
                "Export a Postman collection for hands-on practice when available.",
            ],
        )
    )
    return slides
"""PPTX deck renderer (C1 / C4): python-pptx-backed export interface."""

from __future__ import annotations

import io
from collections.abc import Iterable

from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.util import Emu

from apiripple.coaching.models import (
    ExportResult,
    ExportWarning,
    LayoutInventory,
    RoleMapping,
    SlideContent,
    SlideRole,
)


class DeckRenderError(ValueError):
    pass


def _drop_slides(prs: Presentation, keep_indices: set[int] | None = None) -> int:
    """Remove example slides; optionally keep explicit slide indices (0-based)."""
    keep = keep_indices or set()
    removed = 0
    sld_id_lst = prs.slides._sldIdLst  # noqa: SLF001 — documented python-pptx pattern
    entries = list(sld_id_lst)
    for idx in range(len(entries) - 1, -1, -1):
        if idx in keep:
            continue
        entry = entries[idx]
        r_id = entry.rId
        prs.part.drop_rel(r_id)
        sld_id_lst.remove(entry)
        removed += 1
    return removed


def _find_placeholder(slide, kinds: tuple[str, ...]):
    for shape in slide.placeholders:
        ph = shape.placeholder_format
        label = ""
        if ph.type == PP_PLACEHOLDER.TITLE:
            label = "title"
        elif ph.type == PP_PLACEHOLDER.CENTER_TITLE:
            label = "center_title"
        elif ph.type == PP_PLACEHOLDER.SUBTITLE:
            label = "subtitle"
        elif ph.type == PP_PLACEHOLDER.BODY:
            label = "body"
        elif ph.type == PP_PLACEHOLDER.OBJECT:
            label = "object"
        if label in kinds:
            return shape
    if slide.shapes.title and "title" in kinds:
        return slide.shapes.title
    return None


def _set_text(shape, text: str, *, max_len: int = 8000) -> list[ExportWarning]:
    warnings: list[ExportWarning] = []
    if not shape or not text:
        return warnings
    payload = text[:max_len]
    if len(text) > max_len:
        warnings.append(
            ExportWarning(
                code="text_truncated",
                message="Some slide text was truncated to fit PowerPoint limits.",
            )
        )
    tf = shape.text_frame
    tf.clear()
    tf.text = payload
    return warnings


def _set_bullets(shape, bullets: Iterable[str]) -> list[ExportWarning]:
    if not shape:
        return [
            ExportWarning(
                code="missing_body_placeholder",
                message="A slide layout has no body placeholder; bullets were skipped.",
            )
        ]
    warnings: list[ExportWarning] = []
    lines = [b.strip() for b in bullets if b.strip()]
    tf = shape.text_frame
    tf.clear()
    if not lines:
        return warnings
    tf.text = lines[0]
    for line in lines[1:]:
        p = tf.add_paragraph()
        p.text = line
        p.level = 0
    if len(lines) > 12:
        warnings.append(
            ExportWarning(
                code="bullet_overflow",
                message="A slide has many bullets; verify layout in PowerPoint.",
            )
        )
    return warnings


def _notes(slide, text: str) -> None:
    if not text.strip():
        return
    notes = slide.notes_slide.notes_text_frame
    notes.text = text.strip()


def render_deck_bytes(
    template_bytes: bytes,
    *,
    slides: list[SlideContent],
    role_mapping: RoleMapping,
    inventory: LayoutInventory,
    keep_example_slide_indices: set[int] | None = None,
) -> tuple[bytes, ExportResult]:
    prs = Presentation(io.BytesIO(template_bytes))
    _drop_slides(prs, keep_example_slide_indices)
    warnings: list[ExportWarning] = []
    for content in slides:
        layout_index = role_mapping.roles.get(content.role)
        if layout_index is None:
            layout_index = role_mapping.roles.get(SlideRole.CONCEPT)
        if layout_index is None and inventory.layouts:
            layout_index = inventory.layouts[0].index
        if layout_index is None or layout_index >= len(prs.slide_layouts):
            raise DeckRenderError(f"No layout mapped for slide role {content.role!s}")
        layout = prs.slide_layouts[layout_index]
        slide = prs.slides.add_slide(layout)
        title_shape = _find_placeholder(slide, ("title", "center_title"))
        body_shape = _find_placeholder(slide, ("body", "object", "subtitle"))
        warnings.extend(_set_text(title_shape, content.title))
        body_parts: list[str] = []
        if content.gap and content.gap_reason:
            body_parts.append(f"[Gap — verify in documentation] {content.gap_reason}")
        elif content.gap:
            body_parts.append("[Gap — insufficient source material]")
        body_parts.extend(content.bullets)
        if content.code_block.strip():
            body_parts.append(content.code_block.strip())
        warnings.extend(_set_bullets(body_shape, body_parts))
        notes_text = content.speaker_notes
        if content.citations:
            cites = "\n".join(
                f"Source: {c.portal_url or c.page_id} (hash {c.content_hash[:16]}…)"
                for c in content.citations
                if c.portal_url or c.page_id
            )
            notes_text = f"{notes_text}\n\n{cites}".strip()
        _notes(slide, notes_text)
    out = io.BytesIO()
    prs.save(out)
    result = ExportResult(
        file_name="coaching-deck.pptx",
        warnings=warnings,
        slide_count=len(slides),
    )
    return out.getvalue(), result


def round_trip_inventory(template_bytes: bytes) -> LayoutInventory:
    """C1 spike helper: load template and read layouts without editing."""
    prs = Presentation(io.BytesIO(template_bytes))
    from apiripple.coaching.template_io import inventory_from_presentation

    inv, _ = inventory_from_presentation(prs)
    return inv


def is_widescreen(inventory: LayoutInventory) -> bool:
    ratio = inventory.slide_width_emu / max(inventory.slide_height_emu, 1)
    return abs(ratio - (16 / 9)) < 0.05


# Re-export for tests documenting EMU sizes
SLIDE_16_9 = (Emu(12192000), Emu(6858000))
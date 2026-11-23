"""Content and profile models for coaching decks (independent of PPTX engine details)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class SlideRole(StrEnum):
    COVER = "cover"
    SECTION = "section"
    CONCEPT = "concept"
    REQUEST = "request"
    WORKFLOW = "workflow"
    EXERCISE = "exercise"
    SUMMARY = "summary"
    DISCLAIMER = "disclaimer"


DEFAULT_ROLE_LAYOUT_HINTS: dict[SlideRole, tuple[str, ...]] = {
    SlideRole.COVER: ("title slide", "cover"),
    SlideRole.SECTION: ("section", "divider", "break"),
    SlideRole.CONCEPT: ("title and content", "title only", "two content"),
    SlideRole.REQUEST: ("title and content", "two content", "content"),
    SlideRole.WORKFLOW: ("title and content", "two content"),
    SlideRole.EXERCISE: ("title and content", "blank"),
    SlideRole.SUMMARY: ("title and content", "summary"),
    SlideRole.DISCLAIMER: ("disclaimer", "legal"),
}

ALL_ROLES = tuple(SlideRole)


class Citation(BaseModel):
    page_id: str = ""
    portal_url: str = ""
    content_hash: str = ""
    source_id: str = ""
    doc_version: str = ""


class SlideContent(BaseModel):
    role: SlideRole
    title: str
    bullets: list[str] = Field(default_factory=list)
    code_block: str = ""
    speaker_notes: str = ""
    citations: list[Citation] = Field(default_factory=list)
    gap: bool = False
    gap_reason: str = ""


class LearnerLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class CoachingBrief(BaseModel):
    audience: str = "API developers"
    learner_level: LearnerLevel = LearnerLevel.INTERMEDIATE
    goal: str = "Learn selected API operations from synced documentation"
    session_minutes: int = Field(default=60, ge=15, le=240)
    language: str = "en"
    detail: str = "standard"
    page_ids: list[str] = Field(default_factory=list)
    postman_collection_id: int | None = None
    source_id: str = ""


class LayoutPlaceholder(BaseModel):
    idx: int
    type: str
    name: str = ""


class LayoutDescriptor(BaseModel):
    index: int
    name: str
    placeholders: list[LayoutPlaceholder] = Field(default_factory=list)


class LayoutInventory(BaseModel):
    slide_width_emu: int
    slide_height_emu: int
    layouts: list[LayoutDescriptor] = Field(default_factory=list)


class RoleMapping(BaseModel):
    """Maps semantic slide roles to slide layout indices in the template."""

    roles: dict[SlideRole, int] = Field(default_factory=dict)


class TemplateProfileSummary(BaseModel):
    id: int
    name: str
    description: str
    original_name: str
    format: str
    layout_count: int
    role_mapping: RoleMapping
    warnings: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class CoachingDeckProject(BaseModel):
    id: int | None = None
    name: str
    brief: CoachingBrief
    outline: list[SlideContent] = Field(default_factory=list)
    template_profile_id: int | None = None
    warnings: list[str] = Field(default_factory=list)


class ExportWarning(BaseModel):
    code: str
    message: str
    detail: str = ""


class ExportResult(BaseModel):
    file_name: str
    warnings: list[ExportWarning] = Field(default_factory=list)
    slide_count: int = 0


def default_role_mapping(inventory: LayoutInventory) -> RoleMapping:
    """Pick layout indices by matching layout names (case-insensitive)."""
    by_lower = {lay.name.lower(): lay.index for lay in inventory.layouts}
    picked: dict[SlideRole, int] = {}
    for role, hints in DEFAULT_ROLE_LAYOUT_HINTS.items():
        for hint in hints:
            for name, idx in by_lower.items():
                if hint in name:
                    picked[role] = idx
                    break
            if role in picked:
                break
    if inventory.layouts and SlideRole.CONCEPT not in picked:
        picked[SlideRole.CONCEPT] = inventory.layouts[0].index
    return RoleMapping(roles=picked)


def layout_inventory_from_dict(raw: dict[str, Any]) -> LayoutInventory:
    return LayoutInventory.model_validate(raw)
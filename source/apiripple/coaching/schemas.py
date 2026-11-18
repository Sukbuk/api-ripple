"""API response shapes for coaching routes."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from apiripple.coaching.models import (
    CoachingBrief,
    CoachingDeckProject,
    RoleMapping,
    SlideContent,
    TemplateProfileSummary,
)


class TemplateListResponse(BaseModel):
    items: list[TemplateProfileSummary]


class TemplateUploadResponse(BaseModel):
    profile: TemplateProfileSummary


class RoleMappingUpdate(BaseModel):
    role_mapping: RoleMapping


class OutlineRequest(BaseModel):
    brief: CoachingBrief


class OutlineResponse(BaseModel):
    outline: list[SlideContent]
    missing_page_ids: list[str] = Field(default_factory=list)


class DeckListResponse(BaseModel):
    items: list[dict[str, Any]]


class DeckSaveRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brief: CoachingBrief
    outline: list[SlideContent] = Field(default_factory=list)
    template_profile_id: int | None = None
    deck_id: int | None = None


class DeckDetailResponse(BaseModel):
    deck: CoachingDeckProject


class ExportPreviewResponse(BaseModel):
    slide_count: int
    warnings: list[dict[str, Any]] = Field(default_factory=list)
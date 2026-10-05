from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PageKind(str, Enum):
    HTTP_REFERENCE = "http_reference"
    CHANGELOG = "changelog"
    PROSE = "prose"


class Parameter(BaseModel):
    name: str
    param_type: str = ""
    required: bool = False
    description: str = ""
    level: int = 1
    parent_path: str = ""

    @property
    def path(self) -> str:
        if self.parent_path:
            return f"{self.parent_path}.{self.name}"
        return self.name


class StatusCode(BaseModel):
    code: str
    description: str = ""


class CodeSample(BaseModel):
    language: str = ""
    content: str = ""


class HttpEndpoint(BaseModel):
    method: str = ""
    title: str = ""
    resource_url: str = ""
    scopes: list[str] = Field(default_factory=list)
    headers: list[Parameter] = Field(default_factory=list)
    uri_parameters: list[Parameter] = Field(default_factory=list)
    body_parameters: list[Parameter] = Field(default_factory=list)
    status_codes: list[StatusCode] = Field(default_factory=list)
    code_samples: list[CodeSample] = Field(default_factory=list)


class PageDocument(BaseModel):
    source_id: str
    api_name: str = ""
    api_title: str = ""
    doc_version: str = ""
    display_name: str
    url_path: str
    cdn_source: str
    portal_url: str
    breadcrumb: list[str] = Field(default_factory=list)
    kind: PageKind = PageKind.PROSE
    endpoint: HttpEndpoint | None = None
    prose_html: str = ""
    prose_markdown: str = ""
    content_hash: str = ""

    def model_snapshot(self) -> dict[str, Any]:
        data = self.model_dump(mode="json", exclude={"prose_html", "prose_markdown"})
        return data

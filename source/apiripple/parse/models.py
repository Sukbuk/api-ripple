from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class PageKind(str, Enum):
    HTTP_REFERENCE = "http_reference"
    SDK_CLASS = "sdk_class"
    SDK_ENUM = "sdk_enum"
    SDK_NAMESPACE = "sdk_namespace"
    GRAPHQL_TYPE = "graphql_type"
    CHANGELOG = "changelog"
    GUIDE = "guide"


class Parameter(BaseModel):
    name: str
    param_type: str = ""
    required: bool = False
    description: str = ""
    level: int = 1
    parent_path: str = ""
    # Where the parameter goes ("path", "query", "header", "cookie"); empty when the page does
    # not say. Enrichment for exports: never part of a content hash (see ENRICHMENT_KEYS).
    location: str = ""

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


class ResponseBody(BaseModel):
    status_code: str = ""
    parameters: list[Parameter] = Field(default_factory=list)


class CrossRef(BaseModel):
    href: str
    text: str = ""
    context: str = "body"


class SdkMember(BaseModel):
    name: str
    member_type: str = ""
    signature: str = ""
    description: str = ""


class HttpEndpoint(BaseModel):
    method: str = ""
    title: str = ""
    description: str = ""
    resource_url: str = ""
    auth_context: str = ""
    data_format: str = ""
    scopes: list[str] = Field(default_factory=list)
    headers: list[Parameter] = Field(default_factory=list)
    uri_parameters: list[Parameter] = Field(default_factory=list)
    body_parameters: list[Parameter] = Field(default_factory=list)
    response_bodies: list[ResponseBody] = Field(default_factory=list)
    status_codes: list[StatusCode] = Field(default_factory=list)
    code_samples: list[CodeSample] = Field(default_factory=list)
    # Enrichment for exports (A9): never part of a content hash (see ENRICHMENT_KEYS).
    server_urls: list[str] = Field(default_factory=list)
    request_example: str = ""


# Fields added for Postman export. They are left out of every hash so that adding them does not
# make each stored page look changed; they only appear on a page that changes for another reason.
ENRICHMENT_KEYS = frozenset({"location", "server_urls", "request_example"})


def strip_enrichment(value: Any) -> Any:
    """``value`` without the enrichment keys, recursively, for hashing."""
    if isinstance(value, dict):
        return {k: strip_enrichment(v) for k, v in value.items() if k not in ENRICHMENT_KEYS}
    if isinstance(value, list):
        return [strip_enrichment(v) for v in value]
    return value


class PageDocument(BaseModel):
    page_id: str = ""
    source_id: str
    api_name: str = ""
    api_title: str = ""
    doc_version: str = ""
    display_name: str
    url_path: str
    cdn_source: str
    portal_url: str
    breadcrumb: list[str] = Field(default_factory=list)
    kind: PageKind = PageKind.GUIDE
    endpoint: HttpEndpoint | None = None
    sdk_members: list[SdkMember] = Field(default_factory=list)
    sdk_namespace: str = ""
    cross_refs: list[CrossRef] = Field(default_factory=list)
    prose_html: str = ""
    prose_markdown: str = ""
    content_hash: str = ""

    @field_validator("kind", mode="before")
    @classmethod
    def _legacy_kind(cls, value: object) -> object:
        if value == "prose":
            return PageKind.GUIDE
        return value

    def model_snapshot(self) -> dict[str, Any]:
        # prose_markdown must be stored so 304 / fetch-failure paths can re-render notes.
        data = self.model_dump(mode="json", exclude={"prose_html"})
        return data

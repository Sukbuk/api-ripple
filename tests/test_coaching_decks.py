"""Coaching slide decks C1–C5 (ROADMAP §9)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.util import Emu

from apiripple.coaching.content import build_outline
from apiripple.coaching.models import CoachingBrief, SlideRole
from apiripple.coaching.redact import redact_deck_text
from apiripple.coaching.renderer import is_widescreen, render_deck_bytes, round_trip_inventory
from apiripple.coaching.template_io import TemplateImportError, inspect_template_bytes, normalize_upload
from apiripple.coaching.models import default_role_mapping
from apiripple.store.db import Store
from tests.test_a9_postman import doc
from tests.test_a9_postman_api import World, seeded, spec
from tests.test_openapi_v1 import _client


def minimal_template_bytes() -> bytes:
    prs = Presentation()
    prs.slide_width = Emu(12192000)
    prs.slide_height = Emu(6858000)
    title_layout = prs.slide_layouts[0]
    prs.slides.add_slide(title_layout)
    # Touch a layout so slide size is written into the package.
    body_layout = prs.slide_layouts[1] if len(prs.slide_layouts) > 1 else title_layout
    prs.slides.add_slide(body_layout)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APIRIPPLE_FEATURE_COACHING_DECKS", "1")
    with _client(tmp_path, monkeypatch) as c:
        from apiripple.config import clear_settings_cache, get_settings

        cfg = tmp_path / "config" / "settings.yaml"
        cfg.write_text(
            cfg.read_text(encoding="utf-8") + "feature_coaching_decks: true\n",
            encoding="utf-8",
        )
        clear_settings_cache()
        assert get_settings().feature_coaching_decks
        yield c


def test_c1_template_round_trip_and_widescreen() -> None:
    data = minimal_template_bytes()
    inv, warnings, digest = inspect_template_bytes(data)
    assert digest
    assert len(inv.layouts) >= 1
    assert is_widescreen(inv) or inv.slide_width_emu >= 12_000_000
    replay = round_trip_inventory(data)
    assert replay.slide_width_emu == inv.slide_width_emu
    mapping = default_role_mapping(inv)
    assert SlideRole.CONCEPT in mapping.roles or mapping.roles


def test_c1_render_speaker_notes_and_slides() -> None:
    data = minimal_template_bytes()
    inv, _, _ = inspect_template_bytes(data)
    mapping = default_role_mapping(inv)
    from apiripple.coaching.models import SlideContent

    slides = [
        SlideContent(
            role=SlideRole.COVER,
            title="Cover",
            bullets=["Audience: devs"],
            speaker_notes="Introduce the API",
        ),
        SlideContent(
            role=SlideRole.SUMMARY,
            title="Done",
            bullets=["Next steps"],
            speaker_notes="Source: https://example.test/doc",
        ),
    ]
    out, result = render_deck_bytes(
        data, slides=slides, role_mapping=mapping, inventory=inv, keep_example_slide_indices=set()
    )
    assert result.slide_count == 2
    prs = Presentation(io.BytesIO(out))
    assert len(prs.slides) == 2
    notes = prs.slides[0].notes_slide.notes_text_frame.text
    assert "Introduce" in notes


def test_redact_strips_bearer_tokens() -> None:
    raw = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    assert "***" in redact_deck_text(raw)


def test_c3_outline_from_docs(client: TestClient) -> None:
    seeded()
    page_ids = ["list-items", "create-item"]
    from apiripple.parse.models import PageDocument
    from apiripple.postman.repo import PostmanRepo
    from apiripple.config import get_settings

    repo = PostmanRepo(Store(get_settings().db_path()))
    raw = repo.documents(page_ids)
    docs = {k: PageDocument.model_validate(v) for k, v in raw.items()}
    brief = CoachingBrief(page_ids=page_ids, goal="Practice items API")
    outline = build_outline(brief, docs, ordered_page_ids=page_ids)
    assert outline[0].role == SlideRole.COVER
    assert any(s.role == SlideRole.REQUEST for s in outline)
    assert any(s.citations for s in outline if s.role == SlideRole.SECTION)


def test_c2_c5_api_upload_outline_export(client: TestClient) -> None:
    seeded()
    denied = client.get("/api/coaching/templates")
    # FEATURE_COACHING_DECKS=1 in fixture — should not 403
    assert denied.status_code == 200

    data = minimal_template_bytes()
    r = client.post(
        "/api/coaching/templates",
        data={"name": "Lab", "description": "test"},
        files={"file": ("lab.pptx", data, "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )
    assert r.status_code == 201, r.text
    profile_id = r.json()["profile"]["id"]

    pages = ["list-items", "create-item"]
    brief: dict[str, Any] = {"page_ids": pages, "goal": "Items walkthrough", "session_minutes": 45}
    outline = client.post("/api/coaching/outline", json={"brief": brief})
    assert outline.status_code == 200
    assert len(outline.json()["outline"]) > 3

    deck = client.post(
        "/api/coaching/decks",
        json={
            "name": "Items deck",
            "brief": brief,
            "outline": outline.json()["outline"],
            "template_profile_id": profile_id,
        },
    )
    assert deck.status_code == 200
    deck_id = deck.json()["deck"]["id"]

    export = client.get(f"/api/coaching/decks/{deck_id}/export?part=pptx")
    assert export.status_code == 200
    assert export.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    prs = Presentation(io.BytesIO(export.content))
    assert len(prs.slides) >= 3


def test_template_rejects_legacy_ppt_and_macros() -> None:
    with pytest.raises(TemplateImportError, match="Legacy"):
        normalize_upload("slides.ppt", b"fake")
    macro_zip = io.BytesIO()
    with zipfile.ZipFile(macro_zip, "w") as zf:
        zf.writestr("ppt/vbaProject.bin", b"x")
        zf.writestr("ppt/presentation.xml", b"<p/>")
    with pytest.raises(TemplateImportError):
        normalize_upload("macro.pptx", macro_zip.getvalue())


def test_coaching_disabled_returns_403(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APIRIPPLE_FEATURE_COACHING_DECKS", raising=False)
    with _client(tmp_path, monkeypatch) as client:
        assert client.get("/api/coaching/templates").status_code == 403
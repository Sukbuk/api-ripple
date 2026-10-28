"""A1 brand and compatibility shims (plan v4 BR-4, BR-5, BR-7, BR-8, BR-11)."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from apiripple import envvars
from apiripple.brand import LEGACY_REGION_MARKER, REGION_MARKER, user_agent
from apiripple.config import Settings, clear_settings_cache
from apiripple.path_safety import ensure_path_owned
from apiripple.vault.regions import merge_with_existing, parse_note, wrap_generated

FM = {"page_id": "aps:x", "source_id": "aps"}


def test_new_env_wins_over_legacy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAS_API_TOKEN", "old")
    monkeypatch.setenv("APIRIPPLE_API_TOKEN", "new")
    assert envvars.get("API_TOKEN") == "new"


def test_legacy_env_still_read_and_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APIRIPPLE_FEATURE_GRAPH", raising=False)
    monkeypatch.setenv("TAS_FEATURE_GRAPH", "0")
    monkeypatch.setattr(envvars, "_warned", set())
    with pytest.warns(DeprecationWarning, match="APIRIPPLE_FEATURE_GRAPH"):
        assert envvars.get("FEATURE_GRAPH") == "0"


def test_settings_read_both_prefixes(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_settings_cache()
    monkeypatch.delenv("APIRIPPLE_MAX_CONCURRENCY", raising=False)
    monkeypatch.setenv("TAS_MAX_CONCURRENCY", "3")
    assert Settings().max_concurrency == 3
    monkeypatch.setenv("APIRIPPLE_MAX_CONCURRENCY", "5")
    assert Settings().max_concurrency == 5


def test_user_agent_is_branded() -> None:
    assert user_agent().startswith("APIRipple/")


def test_region_markers_dual_read_and_write_new() -> None:
    legacy, _ = wrap_generated("body", LEGACY_REGION_MARKER)
    assert parse_note(f"---\na: 1\n---\n\n{legacy}\n\nmine\n").user_region == "mine"
    new, _ = wrap_generated("body")
    assert f"<!-- {REGION_MARKER}:begin" in new


def test_unchanged_legacy_note_is_byte_identical() -> None:
    first, _, _ = merge_with_existing(None, FM, "generated body")
    legacy = first.replace(f"{REGION_MARKER}:", f"{LEGACY_REGION_MARKER}:")
    # The legacy sha does not depend on the marker name, so this is a real old note.
    merged, _, conflict = merge_with_existing(legacy, FM, "generated body")
    assert merged == legacy and not conflict


def test_changed_legacy_note_is_rewritten_with_new_marker_keeping_user_text() -> None:
    first, _, _ = merge_with_existing(None, FM, "v1")
    legacy = first.replace(f"{REGION_MARKER}:", f"{LEGACY_REGION_MARKER}:") + "\nmy notes\n"
    merged, _, _ = merge_with_existing(legacy, FM, "v2")
    assert f"<!-- {REGION_MARKER}:begin" in merged and LEGACY_REGION_MARKER not in merged
    assert "my notes" in merged and "v2" in merged


def test_legacy_owned_marker_is_accepted_and_kept(tmp_path: Path) -> None:
    d = tmp_path / "vault"
    d.mkdir()
    (d / ".tas-sync-owned").write_text("tas-sync\n")
    ensure_path_owned(d)
    assert not (d / ".apiripple-owned").exists()
    assert (d / ".tas-sync-owned").is_file()


def test_shim_alias_is_same_module() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        import tas_sync.config as old
    import apiripple.config as new

    assert old is new


def test_feature_flag_honours_new_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    from apiripple.features import graph_enabled

    monkeypatch.delenv("TAS_FEATURE_GRAPH", raising=False)
    monkeypatch.setenv("APIRIPPLE_FEATURE_GRAPH", "0")
    assert graph_enabled() is False

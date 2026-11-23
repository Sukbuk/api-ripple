from __future__ import annotations

from unittest.mock import MagicMock

from apiripple.web.sync_progress import MultiSourceSyncProgress, parse_source_page_message


def test_parse_source_page_message() -> None:
    assert parse_source_page_message("acc_v1: 3/10") == ("acc_v1", 3, 10)


def test_overall_pct_weights_sources_equally() -> None:
    progress = MultiSourceSyncProgress(MagicMock(), 1, None)
    progress.begin(["a", "b"])
    progress.on_source_pages("a: 5/10", 5, 10)
    assert progress._overall_pct() == 25.0
    progress.on_source_finished("a")
    progress.on_source_pages("b: 10/10", 10, 10)
    assert progress._overall_pct() == 100.0

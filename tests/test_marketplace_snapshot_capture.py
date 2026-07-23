"""Tests for the network-isolated marketplace snapshot normalizer."""

from __future__ import annotations

import json

import pytest

from scripts import capture_marketplace_snapshot as capture
from scripts.capture_marketplace_snapshot import (
    DEFAULT_URL,
    SnapshotCaptureError,
    build_snapshot,
    canonical_sha256,
    fetch_document,
    parse_entries,
    validate_source_url,
    write_snapshot,
)


def _card(module: str, title: str, publisher: str, total: int, monthly: int) -> str:
    return f"""
    <div class="loempia_app_entry loempia_app_card">
      <a href="/apps/modules/19.0/{module}">
        <div><h5><b>{title}</b></h5></div>
        <div class="loempia_panel_author"><b>{publisher}</b></div>
        <span title="Total Downloads: {total}, Last month: {monthly}"></span>
      </a>
    </div>
    """


def _document() -> bytes:
    return (
        "<html><body>"
        + _card("web_responsive", "Web Responsive", "OCA", 100, 20)
        + _card("report_xlsx", "Base report xlsx", "OCA", 90, 10)
        + "</body></html>"
    ).encode()


def test_build_snapshot_is_ranked_and_hash_bound():
    snapshot = build_snapshot(
        _document(),
        source_url=DEFAULT_URL,
        captured_at="2026-07-23T00:00:00Z",
        expected_count=2,
    )

    assert [entry["rank"] for entry in snapshot["entries"]] == [1, 2]
    assert snapshot["entries"][0]["module"] == "web_responsive"
    assert snapshot["canonical_entries_sha256"] == canonical_sha256(snapshot["entries"])


def test_capture_rejects_missing_cards_and_duplicates():
    with pytest.raises(SnapshotCaptureError, match="expected 2"):
        parse_entries(_card("web_responsive", "Web", "OCA", 1, 1).encode(), expected_count=2)

    duplicate = (_card("same", "One", "OCA", 2, 2) + _card("same", "Two", "OCA", 1, 1)).encode()
    with pytest.raises(SnapshotCaptureError, match="duplicate modules"):
        parse_entries(duplicate, expected_count=2)


def test_capture_rejects_non_official_urls():
    for value in (
        "http://apps.odoo.com/apps/modules/browse?order=Downloads&price=Free&series=19.0",
        "https://example.com/apps/modules/browse?order=Downloads&price=Free&series=19.0",
        "https://apps.odoo.com/apps/modules/browse?order=Newest&price=Free&series=19.0",
    ):
        with pytest.raises(SnapshotCaptureError, match="exact official"):
            validate_source_url(value)


def test_capture_rejects_redirect_away_from_official_origin(monkeypatch):
    class Headers:
        @staticmethod
        def get_content_type():
            return "text/html"

    class Response:
        headers = Headers()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        @staticmethod
        def geturl():
            return "https://example.com/apps/modules/browse?order=Downloads&price=Free&series=19.0"

        @staticmethod
        def read(_size):
            return _document()

    monkeypatch.setattr(capture, "urlopen", lambda *_args, **_kwargs: Response())

    with pytest.raises(SnapshotCaptureError, match="exact official"):
        fetch_document(DEFAULT_URL)


def test_snapshot_write_is_atomic_and_parseable(tmp_path):
    output = tmp_path / "snapshot.json"
    payload = build_snapshot(
        _document(),
        source_url=DEFAULT_URL,
        captured_at="2026-07-23T00:00:00Z",
        expected_count=2,
    )

    write_snapshot(output, payload)

    assert json.loads(output.read_text(encoding="utf-8")) == payload
    assert output.stat().st_mode & 0o777 == 0o644

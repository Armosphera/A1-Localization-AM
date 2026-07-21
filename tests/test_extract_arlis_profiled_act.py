"""Fail-closed tests for exact profiled ARLIS extraction."""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from pathlib import Path

import pytest

from scripts import acquire_legal_source as acquisition
from scripts import extract_arlis_profiled_act as extractor

SOURCE_URL = "https://www.arlis.am/hy/acts/219122"
TITLE = "ՀՀ ՀԱՐԿԱՅԻՆ ՕՐԵՆՍԳԻՐՔ"
ACT_NUMBER = "ՀՕ-165-Ն"


class FakeTransport:
    def __init__(self, body: bytes):
        self.body = body

    def fetch(self, url, *, validate_url):
        validate_url(url)
        return acquisition.FetchResult(
            status_code=200,
            final_url=url,
            redirects=(),
            headers=(("Content-Type", "text/html; charset=UTF-8"),),
            body=self.body,
            peer_certificate_sha256="b" * 64,
        )


def request() -> dict:
    return {
        "schema_version": 1,
        "source_id": "arlis_am",
        "content_class": "official_legal_act_text",
        "source_url": SOURCE_URL,
        "acquisition_mode": "single_document_https",
        "intended_uses": [
            "chunking",
            "citation_bound_generation_context",
            "embedding",
            "evaluation",
            "local_immutable_storage",
            "retrieval",
        ],
        "bulk_crawl": False,
        "model_training": False,
        "redistribution": False,
        "contains_verbatim_source_text": True,
        "contains_personal_data": False,
        "content_scope_review_passed": False,
        "privacy_review_passed": False,
        "precedential_status_review_passed": False,
    }


def html_body(*, article_ids: tuple[str, ...] | None = None, boundary: str = "normal") -> bytes:
    article_ids = article_ids or tuple(str(value) for value in range(1, 41))
    articles = "".join(
        f"<table><tr><td><p><strong>Հոդված {article_id}.</strong></p></td></tr></table>"
        f"<p>{article_id}. " + ("Հարկային օրենսգրքի փորձնական բովանդակություն։ " * 20) + "</p>"
        for article_id in article_ids
    )
    target = (
        '<div id="act_body"><div class="act-block_main">'
        f"<p>{TITLE}</p><p>{ACT_NUMBER}</p>{articles}"
        "<script>INSIDE_SCRIPT_MUST_NOT_APPEAR</script><span>unclosed"
        "</div></div>"
    )
    sidebar = '<div id="act_sidebar"><p>OUTSIDE_SIDEBAR</p></div>'
    if boundary == "missing":
        sidebar = ""
    elif boundary == "before":
        target, sidebar = sidebar, target
    elif boundary == "duplicate-target":
        target += '<div id="act_body">duplicate</div>'
    elif boundary == "duplicate-stop":
        sidebar += '<div id="act_sidebar">duplicate</div>'
    return (
        "<!doctype html><html><body><nav>OUTSIDE_NAVIGATION</nav>"
        f"{target}{sidebar}<footer>OUTSIDE_FOOTER</footer></body></html>"
    ).encode()


def acquire(root: Path, body: bytes) -> acquisition.AcquisitionResult:
    root.mkdir(parents=True, exist_ok=True)
    request_path = root / "request.json"
    request_path.write_text(json.dumps(request(), ensure_ascii=True), encoding="utf-8")
    return acquisition.acquire(
        request_path,
        root / "acquisitions",
        transport=FakeTransport(body),
        clock=lambda: dt.datetime(2026, 7, 20, 6, 0, tzinfo=dt.timezone.utc),
    )


def profile(root: Path, acquired: acquisition.AcquisitionResult) -> Path:
    path = root / "profile.json"
    extractor.create_profile(
        acquired.path,
        path,
        profile_id="arlis-tax-code-ho-165-n-20260720",
        title=TITLE,
        act_number=ACT_NUMBER,
        required_markers=["Հոդված 1.", "Հոդված 40."],
        required_article_ids=["1", "40"],
    )
    return path


def test_profiled_extraction_accepts_exact_sidebar_bounded_malformed_html_idempotently():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        acquired = acquire(root, html_body())
        profile_path = profile(root, acquired)
        first = extractor.extract(
            acquired.path,
            profile_path,
            root / "extractions",
            clock=lambda: dt.datetime(2026, 7, 20, 6, 5, tzinfo=dt.timezone.utc),
        )
        repeated = extractor.extract(
            acquired.path,
            profile_path,
            root / "extractions",
            clock=lambda: dt.datetime(2026, 7, 20, 7, 5, tzinfo=dt.timezone.utc),
        )

        assert first == repeated
        assert first.article_count == 40
        assert extractor.verify_extraction(first.path) == first
        text = (first.path / "extracted.txt").read_text(encoding="utf-8")
        assert TITLE in text
        assert "Հոդված 40." in text
        assert "OUTSIDE_" not in text
        assert "INSIDE_SCRIPT" not in text
        receipt = json.loads((first.path / "receipt.json").read_text(encoding="utf-8"))
        assert receipt["performed_at"] == "2026-07-20T06:05:00Z"
        assert receipt["target_depth_at_stop"] > 0
        assert receipt["article_ids"] == [str(value) for value in range(1, 41)]
        assert receipt["production_release_enabled"] is False
        for path in [first.path, *first.path.rglob("*")]:
            assert path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("boundary", ["missing", "before", "duplicate-target", "duplicate-stop"])
def test_boundary_ambiguity_is_rejected(boundary: str):
    with pytest.raises(extractor.ProfiledArlisExtractionError):
        extractor.parse_html(html_body(boundary=boundary))


def test_article_order_duplicates_markers_and_source_profile_drift_are_rejected():
    with pytest.raises(extractor.ProfiledArlisExtractionError):
        extractor.parse_html(html_body(article_ids=("1", "2", "2", "3")))
    with pytest.raises(extractor.ProfiledArlisExtractionError):
        extractor.parse_html(html_body(article_ids=("1", "3", "2", "4")))

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        acquired = acquire(root, html_body())
        with pytest.raises(extractor.ProfiledArlisExtractionError):
            extractor.create_profile(
                acquired.path,
                root / "missing-marker.json",
                profile_id="arlis-tax-code-ho-165-n-20260720",
                title=TITLE,
                act_number=ACT_NUMBER,
                required_markers=["ABSENT_MARKER"],
                required_article_ids=["1", "40"],
            )

        profile_path = profile(root, acquired)
        changed = acquire(root / "changed", html_body().replace("Հոդված 40.".encode(), "Հոդված 40. Փոփոխված".encode()))
        with pytest.raises(extractor.ProfiledArlisExtractionError):
            extractor.extract(changed.path, profile_path, root / "extractions")


def test_profile_text_receipt_and_mode_tampering_are_rejected():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        acquired = acquire(root, html_body())
        profile_path = profile(root, acquired)
        result = extractor.extract(acquired.path, profile_path, root / "extractions")
        text = result.path / "extracted.txt"
        text.write_bytes(text.read_bytes() + b"tamper")
        os.chmod(text, 0o600)
        with pytest.raises(extractor.ProfiledArlisExtractionError):
            extractor.verify_extraction(result.path)

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        acquired = acquire(root, html_body())
        profile_path = profile(root, acquired)
        result = extractor.extract(acquired.path, profile_path, root / "extractions")
        receipt = result.path / "receipt.json"
        receipt.write_text(receipt.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        os.chmod(receipt, 0o600)
        with pytest.raises(extractor.ProfiledArlisExtractionError):
            extractor.verify_extraction(result.path)

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        acquired = acquire(root, html_body())
        profile_path = profile(root, acquired)
        result = extractor.extract(acquired.path, profile_path, root / "extractions")
        os.chmod(result.path / "profile.json", 0o640)
        with pytest.raises(extractor.ProfiledArlisExtractionError):
            extractor.verify_extraction(result.path)

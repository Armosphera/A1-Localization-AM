"""Deterministic tests for extracting a verified ARLIS act body."""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts import acquire_legal_source as acquisition
from scripts import extract_arlis_act as extractor

SOURCE_URL = "https://www.arlis.am/hy/acts/208618"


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


def request():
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


def html_body(*, target_id="act_body", article_numbers=None):
    article_numbers = range(1, 31) if article_numbers is None else article_numbers
    articles = "".join(
        f"<table><tr><td><p><strong>Հոդված {number}.</strong></p></td></tr></table>"
        f"<p>{number}. " + ("Սույն հոդվածի փորձնական բովանդակություն։ " * 18) + "</p>"
        for number in article_numbers
    )
    return (
        "<!doctype html><html><body>"
        "<nav>OUTSIDE_NAVIGATION_MUST_NOT_APPEAR</nav>"
        f'<div id="{target_id}"><div class="act-block_main">'
        "<p>ՀԱՅԱՍՏԱՆԻ ՀԱՆՐԱՊԵՏՈՒԹՅԱՆ</p><br>"
        "<p>ՀԱՇՎԱՊԱՀԱԿԱՆ ՀԱՇՎԱՌՄԱՆ ՄԱՍԻՆ</p>"
        f"{articles}"
        "<p>(3-րդ հոդվածը լրաց. 29.05.25 ՀՕ-186-Ն)</p>"
        "<script>INSIDE_SCRIPT_MUST_NOT_APPEAR</script>"
        "<p>ՀՕ-282-Ն</p>"
        "</div></div><footer>OUTSIDE_FOOTER_MUST_NOT_APPEAR</footer>"
        "</body></html>"
    ).encode()


class TestExtractArlisAct(unittest.TestCase):
    def acquisition(self, root: Path, body: bytes):
        request_path = root / "request.json"
        request_path.write_text(json.dumps(request(), ensure_ascii=True), encoding="utf-8")
        return acquisition.acquire(
            request_path,
            root / "acquisitions",
            transport=FakeTransport(body),
            clock=lambda: dt.datetime(2026, 7, 14, 10, 0, tzinfo=dt.timezone.utc),
        )

    def test_extracts_only_one_complete_act_body_idempotently(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            acquired = self.acquisition(root, html_body())
            first = extractor.extract(
                acquired.path,
                root / "extractions",
                clock=lambda: dt.datetime(2026, 7, 14, 10, 5, tzinfo=dt.timezone.utc),
            )
            repeated = extractor.extract(
                acquired.path,
                root / "extractions",
                clock=lambda: dt.datetime(2026, 7, 14, 11, 5, tzinfo=dt.timezone.utc),
            )

            self.assertEqual(first, repeated)
            self.assertEqual(first.article_count, 30)
            self.assertGreater(first.text_bytes, extractor.MIN_TEXT_BYTES)
            self.assertEqual(extractor.verify_extraction(first.path), first)
            text = (first.path / "extracted.txt").read_text(encoding="utf-8")
            self.assertIn("Հոդված 1.", text)
            self.assertIn("Հոդված 30.", text)
            self.assertNotIn("OUTSIDE_NAVIGATION", text)
            self.assertNotIn("OUTSIDE_FOOTER", text)
            self.assertNotIn("INSIDE_SCRIPT", text)
            receipt = json.loads((first.path / "receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["performed_at"], "2026-07-14T10:05:00Z")
            self.assertEqual(receipt["article_numbers"], list(range(1, 31)))
            self.assertFalse(receipt["runtime_integration_enabled"])
            self.assertFalse(receipt["production_release_enabled"])
            for path in [first.path, *first.path.rglob("*")]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_missing_duplicate_or_incomplete_target_is_denied(self):
        cases = (
            html_body(target_id="other"),
            html_body() + html_body(),
            html_body().replace(
                b'<div class="act-block_main">',
                b'<div class="act-block_main"><span id="act_body">nested</span>',
            ),
            html_body(article_numbers=range(1, 30)),
        )
        for body in cases:
            with self.subTest(size=len(body)), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                acquired = self.acquisition(root, body)
                with self.assertRaises(extractor.ArlisExtractionError):
                    extractor.extract(acquired.path, root / "extractions")

    def test_text_and_permission_tampering_are_detected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = extractor.extract(
                self.acquisition(root, html_body()).path,
                root / "extractions",
            )
            text = result.path / "extracted.txt"
            text.write_bytes(text.read_bytes() + b"tamper")
            os.chmod(text, 0o600)
            with self.assertRaises(extractor.ArlisExtractionError):
                extractor.verify_extraction(result.path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = extractor.extract(
                self.acquisition(root, html_body()).path,
                root / "extractions",
            )
            text = result.path / "extracted.txt"
            text.write_bytes(b"\xff" * extractor.MIN_TEXT_BYTES)
            os.chmod(text, 0o600)
            with self.assertRaises(extractor.ArlisExtractionError):
                extractor.verify_extraction(result.path)

    def test_duplicate_receipt_key_and_checksum_path_are_denied(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = extractor.extract(
                self.acquisition(root, html_body()).path,
                root / "extractions",
            )
            receipt = result.path / "receipt.json"
            value = receipt.read_text(encoding="utf-8")
            receipt.write_text(
                value.replace('"schema_version": 1,', '"schema_version": 1,\n  "schema_version": 1,'),
                encoding="utf-8",
            )
            os.chmod(receipt, 0o600)
            with self.assertRaises(extractor.ArlisExtractionError):
                extractor.verify_extraction(result.path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = extractor.extract(
                self.acquisition(root, html_body()).path,
                root / "extractions",
            )
            checksums = result.path / "checksums.sha256"
            checksums.write_text(
                f'{"0" * 64}  ../outside\n',
                encoding="ascii",
            )
            os.chmod(checksums, 0o600)
            with self.assertRaises(extractor.ArlisExtractionError):
                extractor.verify_extraction(result.path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = extractor.extract(
                self.acquisition(root, html_body()).path,
                root / "extractions",
            )
            os.chmod(result.path / "receipt.json", 0o640)
            with self.assertRaises(extractor.ArlisExtractionError):
                extractor.verify_extraction(result.path)


if __name__ == "__main__":
    unittest.main()

"""Fail-closed tests for metadata-only public-source acquisition."""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts import acquire_legal_source as raw_acquisition
from scripts import acquire_legal_source_metadata as metadata_acquisition

SOURCE_URL = "https://www.accountant.am/example/"


def request(**overrides):
    value = {
        "schema_version": 1,
        "source_id": "accountant_am",
        "content_class": "source_metadata",
        "source_url": SOURCE_URL,
        "acquisition_mode": "single_document_metadata_https",
        "intended_uses": ["citation_metadata", "topic_discovery"],
        "bulk_crawl": False,
        "model_training": False,
        "redistribution": False,
        "contains_verbatim_source_text": False,
        "contains_personal_data": False,
        "content_scope_review_passed": False,
        "privacy_review_passed": False,
        "precedential_status_review_passed": False,
    }
    value.update(overrides)
    return value


def html(**overrides):
    values = {
        "title": "A1 accounting article index",
        "description": "Metadata-only fixture",
        "canonical": SOURCE_URL,
        "body": "BODY_MUST_NOT_BE_PERSISTED",
    }
    values.update(overrides)
    return (
        '<!doctype html><html lang="hy"><head>'
        f'<title>{values["title"]}</title>'
        f'<meta name="description" content="{values["description"]}">'
        f'<link rel="canonical" href="{values["canonical"]}">'
        f'</head><body>{values["body"]}</body></html>'
    ).encode()


class FakeTransport:
    def __init__(self, body=None, **overrides):
        values = {
            "status_code": 200,
            "final_url": SOURCE_URL,
            "redirects": (),
            "headers": (("Content-Type", "text/html; charset=UTF-8"), ("ETag", '"fixture"')),
            "body": body or html(),
            "peer_certificate_sha256": "c" * 64,
        }
        values.update(overrides)
        self.result = raw_acquisition.FetchResult(**values)
        self.calls = 0

    def fetch(self, url, *, validate_url):
        self.calls += 1
        validate_url(url)
        return self.result


class TestAcquireLegalSourceMetadata(unittest.TestCase):
    def write_request(self, root: Path, value=None) -> Path:
        path = root / "request.json"
        path.write_text(json.dumps(value or request(), ensure_ascii=True, sort_keys=True), encoding="utf-8")
        return path

    def test_persists_only_minimized_metadata_and_immutable_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = metadata_acquisition.acquire_metadata(
                self.write_request(root),
                root / "metadata",
                transport=FakeTransport(),
                clock=lambda: dt.datetime(2026, 7, 19, 10, 0, tzinfo=dt.timezone.utc),
            )
            repeated = metadata_acquisition.acquire_metadata(
                self.write_request(root),
                root / "metadata",
                transport=FakeTransport(),
                clock=lambda: dt.datetime(2026, 7, 19, 11, 0, tzinfo=dt.timezone.utc),
            )

            self.assertEqual(first, repeated)
            self.assertEqual(metadata_acquisition.verify_metadata(first.path), first)
            files = {item.name for item in first.path.iterdir()}
            self.assertEqual(files, metadata_acquisition.REQUIRED_FILES)
            self.assertNotIn("source.body", files)
            combined = b"".join(item.read_bytes() for item in first.path.iterdir() if item.is_file())
            self.assertNotIn(b"BODY_MUST_NOT_BE_PERSISTED", combined)
            metadata = json.loads((first.path / "metadata.json").read_text(encoding="utf-8"))
            receipt = json.loads((first.path / "receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["runtime_source_key"], "accountant-am")
            self.assertEqual(metadata["title"], "A1 accounting article index")
            self.assertFalse(receipt["source_body_persisted"])
            self.assertEqual(receipt["response_sha256"], raw_acquisition._sha256(html()))
            for path in [first.path, *first.path.rglob("*")]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_raw_body_mode_and_outside_canonical_url_are_denied(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(metadata_acquisition.LegalSourceMetadataError):
                metadata_acquisition.acquire_metadata(
                    self.write_request(root, request(acquisition_mode="single_document_https")),
                    root / "metadata",
                    transport=FakeTransport(),
                )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(metadata_acquisition.LegalSourceMetadataError):
                metadata_acquisition.acquire_metadata(
                    self.write_request(root),
                    root / "metadata",
                    transport=FakeTransport(body=html(canonical="https://example.com/outside")),
                )

    def test_non_html_invalid_utf8_and_missing_title_are_denied(self):
        cases = (
            FakeTransport(headers=(("Content-Type", "application/pdf"),)),
            FakeTransport(body=b"\xff"),
            FakeTransport(body=html(title="")),
        )
        for transport in cases:
            with self.subTest(transport=transport), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                with self.assertRaises(metadata_acquisition.LegalSourceMetadataError):
                    metadata_acquisition.acquire_metadata(
                        self.write_request(root),
                        root / "metadata",
                        transport=transport,
                    )

    def test_tampering_permission_relaxation_and_symlink_output_are_denied(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = metadata_acquisition.acquire_metadata(
                self.write_request(root), root / "metadata", transport=FakeTransport()
            )
            metadata = result.path / "metadata.json"
            metadata.write_bytes(metadata.read_bytes() + b"tamper")
            os.chmod(metadata, 0o600)
            with self.assertRaises(metadata_acquisition.LegalSourceMetadataError):
                metadata_acquisition.verify_metadata(result.path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = metadata_acquisition.acquire_metadata(
                self.write_request(root), root / "metadata", transport=FakeTransport()
            )
            os.chmod(result.path / "receipt.json", 0o640)
            with self.assertRaises(metadata_acquisition.LegalSourceMetadataError):
                metadata_acquisition.verify_metadata(result.path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real = root / "real"
            real.mkdir(mode=0o700)
            linked = root / "linked"
            linked.symlink_to(real, target_is_directory=True)
            with self.assertRaises(raw_acquisition.LegalSourceAcquisitionError):
                metadata_acquisition.acquire_metadata(
                    self.write_request(root), linked, transport=FakeTransport()
                )


if __name__ == "__main__":
    unittest.main()

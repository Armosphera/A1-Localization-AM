"""Fail-closed tests for bounded public legal-source acquisition."""

from __future__ import annotations

import datetime as dt
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import acquire_legal_source as acquisition

SOURCE_URL = "https://www.arlis.am/hy/acts/208618"


def request(**overrides):
    value = {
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
    value.update(overrides)
    return value


class FakeTransport:
    def __init__(self, result: acquisition.FetchResult):
        self.result = result
        self.calls = 0

    def fetch(self, url, *, validate_url):
        self.calls += 1
        validate_url(url)
        return self.result


class SequenceTransport:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def fetch(self, url, *, validate_url):
        self.calls += 1
        validate_url(url)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def fetched(**overrides):
    value = {
        "status_code": 200,
        "final_url": SOURCE_URL,
        "redirects": (),
        "headers": (
            ("Content-Type", "text/html; charset=UTF-8"),
            ("ETag", '"fixture-etag"'),
            ("Set-Cookie", "must-not-enter-receipt=1"),
        ),
        "body": b"<html><body>A1-authored acquisition fixture.</body></html>\n",
        "peer_certificate_sha256": "a" * 64,
    }
    value.update(overrides)
    return acquisition.FetchResult(**value)


class TestAcquireLegalSource(unittest.TestCase):
    def write_request(self, root: Path, value=None) -> Path:
        path = root / "request.json"
        path.write_text(
            json.dumps(value or request(), ensure_ascii=True, sort_keys=True),
            encoding="utf-8",
        )
        return path

    def test_success_is_immutable_minimized_idempotent_and_owner_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            request_path = self.write_request(root)
            transport = FakeTransport(fetched())
            first = acquisition.acquire(
                request_path,
                root / "sources",
                transport=transport,
                clock=lambda: dt.datetime(2026, 7, 14, 10, 0, tzinfo=dt.timezone.utc),
            )
            repeated = acquisition.acquire(
                request_path,
                root / "sources",
                transport=transport,
                clock=lambda: dt.datetime(2026, 7, 14, 11, 0, tzinfo=dt.timezone.utc),
            )

            self.assertEqual(first, repeated)
            self.assertEqual(transport.calls, 2)
            self.assertEqual(acquisition.verify_acquisition(first.path), first)
            receipt = json.loads((first.path / "receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["retrieved_at"], "2026-07-14T10:00:00Z")
            self.assertEqual(receipt["selected_headers"], {"etag": '"fixture-etag"'})
            self.assertNotIn("must-not-enter-receipt", (first.path / "receipt.json").read_text())
            self.assertFalse(receipt["production_release_enabled"])
            self.assertFalse(receipt["runtime_integration_enabled"])
            self.assertFalse(receipt["source_body_may_enter_git"])
            for path in [first.path, *first.path.rglob("*")]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_manual_file_request_is_denied_before_transport(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            request_path = self.write_request(
                root, request(acquisition_mode="manual_file")
            )
            transport = FakeTransport(fetched())
            with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                acquisition.acquire(
                    request_path, root / "sources", transport=transport
                )
            self.assertEqual(transport.calls, 0)

    def test_transient_failures_retry_with_bounded_backoff(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            transport = SequenceTransport(
                [
                    acquisition.TransientLegalSourceAcquisitionError("temporary"),
                    fetched(status_code=503),
                    fetched(),
                ]
            )
            delays = []
            result = acquisition.acquire(
                self.write_request(root),
                root / "sources",
                transport=transport,
                sleeper=delays.append,
            )
            receipt = json.loads((result.path / "receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(transport.calls, acquisition.MAX_ATTEMPTS)
            self.assertEqual(delays, [1.0, 2.0])
            self.assertEqual(receipt["attempt_count"], acquisition.MAX_ATTEMPTS)

    def test_retry_exhaustion_publishes_no_partial_acquisition(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            transport = SequenceTransport(
                [acquisition.TransientLegalSourceAcquisitionError("temporary")] * acquisition.MAX_ATTEMPTS
            )
            with self.assertRaises(acquisition.TransientLegalSourceAcquisitionError):
                acquisition.acquire(
                    self.write_request(root),
                    root / "sources",
                    transport=transport,
                    sleeper=lambda _seconds: None,
                )
            self.assertEqual(transport.calls, acquisition.MAX_ATTEMPTS)
            self.assertFalse(any((root / "sources").rglob("receipt.json")))

    def test_redirect_and_final_url_must_each_repass_the_exact_policy(self):
        outside = "https://example.com/private"
        for result in (
            fetched(final_url=outside),
            fetched(
                final_url=SOURCE_URL,
                redirects=(outside, SOURCE_URL),
            ),
        ):
            with self.subTest(result=result), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                    acquisition.acquire(
                        self.write_request(root),
                        root / "sources",
                        transport=FakeTransport(result),
                    )

    def test_bad_status_body_type_certificate_and_redirect_count_are_denied(self):
        cases = (
            fetched(status_code=500),
            fetched(body=b""),
            fetched(headers=(("Content-Type", "application/zip"),)),
            fetched(peer_certificate_sha256="not-a-hash"),
            fetched(
                final_url="https://www.arlis.am/hy/acts/208621",
                redirects=(
                    "https://www.arlis.am/hy/acts/208619",
                    "https://www.arlis.am/hy/acts/208620",
                    "https://www.arlis.am/hy/acts/208621",
                ),
            ),
        )
        for result in cases:
            with self.subTest(result=result), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                    acquisition.acquire(
                        self.write_request(root),
                        root / "sources",
                        transport=FakeTransport(result),
                    )
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            acquisition, "MAX_SOURCE_BYTES", 8
        ):
            root = Path(temporary)
            with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                acquisition.acquire(
                    self.write_request(root),
                    root / "sources",
                    transport=FakeTransport(fetched(body=b"123456789")),
                )

    def test_source_tampering_and_permission_relaxation_are_detected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = acquisition.acquire(
                self.write_request(root),
                root / "sources",
                transport=FakeTransport(fetched()),
            )
            source = result.path / "source.body"
            source.write_bytes(source.read_bytes() + b"tamper")
            os.chmod(source, 0o600)
            with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                acquisition.verify_acquisition(result.path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = acquisition.acquire(
                self.write_request(root),
                root / "sources",
                transport=FakeTransport(fetched()),
            )
            os.chmod(result.path / "receipt.json", 0o640)
            with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                acquisition.verify_acquisition(result.path)

    def test_output_root_cannot_traverse_a_symbolic_link(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real_root = root / "real-sources"
            real_root.mkdir(mode=0o700)
            linked_root = root / "linked-sources"
            linked_root.symlink_to(real_root, target_is_directory=True)
            with self.assertRaises(acquisition.LegalSourceAcquisitionError):
                acquisition.acquire(
                    self.write_request(root),
                    linked_root,
                    transport=FakeTransport(fetched()),
                )

    def test_dns_resolution_rejects_any_non_public_address(self):
        private = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("127.0.0.1", 443),
            )
        ]
        mixed = [
            *private,
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", 443),
            ),
        ]
        for answer in (private, mixed):
            with self.subTest(answer=answer), patch.object(
                acquisition.socket, "getaddrinfo", return_value=answer
            ), self.assertRaises(acquisition.LegalSourceAcquisitionError):
                acquisition._resolve_public_addresses("www.arlis.am", 443)

    def test_dns_resolution_returns_stable_public_addresses(self):
        public = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.35", 443),
            ),
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", 443),
            ),
        ]
        with patch.object(acquisition.socket, "getaddrinfo", return_value=public):
            self.assertEqual(
                acquisition._resolve_public_addresses("www.arlis.am", 443),
                ("93.184.216.34", "93.184.216.35"),
            )


if __name__ == "__main__":
    unittest.main()

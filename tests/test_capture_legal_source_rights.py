"""Fail-closed tests for legal-source terms and robots evidence capture."""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts import acquire_legal_source as raw_acquisition
from scripts import capture_legal_source_rights as rights


def _canonical(value):
    return rights._canonical_json(value)


def _spec():
    return json.loads(rights.DEFAULT_SPEC_PATH.read_text(encoding="utf-8"))


def _result(url: str, body: bytes, *, status: int = 200, content_type: str = "text/html"):
    return raw_acquisition.FetchResult(
        status_code=status,
        final_url=url,
        redirects=(),
        headers=(("Content-Type", f"{content_type}; charset=UTF-8"), ("ETag", '"fixture"')),
        body=body,
        peer_certificate_sha256="a" * 64,
    )


def _responses(spec):
    values = {}
    for source in spec["sources"]:
        source_id = source["source_id"]
        values[source["terms"]["url"]] = _result(
            source["terms"]["url"], f"TERMS_BODY_{source_id}".encode()
        )
        if source_id in {"arlis_am", "datalex_am"}:
            values[source["robots"]["url"]] = _result(
                source["robots"]["url"],
                f"NOT_FOUND_{source_id}".encode(),
                status=404,
            )
        else:
            values[source["robots"]["url"]] = _result(
                source["robots"]["url"],
                b"User-agent: *\nDisallow:\n",
                content_type="text/plain",
            )
    return values


class FakeTransport:
    def __init__(self, responses, *, transient_failures=0):
        self.responses = responses
        self.transient_failures = transient_failures
        self.calls = []

    def fetch(
        self,
        url,
        *,
        validate_url,
        accepted_statuses,
        max_bytes,
        allowed_content_types,
    ):
        self.calls.append(url)
        validate_url(url)
        if self.transient_failures:
            self.transient_failures -= 1
            raise raw_acquisition.TransientLegalSourceAcquisitionError("fixture transient failure")
        result = self.responses[url]
        if result.status_code not in accepted_statuses:
            raise rights.LegalSourceRightsError("fixture status outside contract")
        return result


class TestCaptureLegalSourceRights(unittest.TestCase):
    def write_spec(self, root: Path, value=None) -> Path:
        path = root / "spec.json"
        path.write_bytes(_canonical(value or _spec()))
        return path

    def capture(self, root: Path, *, spec=None, transport=None):
        value = spec or _spec()
        return rights.capture(
            self.write_spec(root, value),
            root / "private-rights",
            root / "public.json",
            transport=transport or FakeTransport(_responses(value)),
            clock=lambda: dt.datetime(2026, 7, 19, 12, 0, tzinfo=dt.timezone.utc),
            sleeper=lambda _delay: None,
        )

    def test_capture_is_owner_only_hash_bound_and_public_manifest_is_value_free(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = self.capture(root)
            repeated = self.capture(root)

            self.assertEqual(first, repeated)
            self.assertEqual(rights.verify_capture(first.path, root / "public.json"), first)
            for path in [first.path, *first.path.rglob("*")]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)

            private = b"".join(path.read_bytes() for path in first.path.rglob("*.body"))
            public = (root / "public.json").read_bytes()
            self.assertIn(b"TERMS_BODY_arlis_am", private)
            self.assertNotIn(b"TERMS_BODY_", public)
            self.assertNotIn(b"NOT_FOUND_", public)
            self.assertNotIn(b"body_file", public)

            manifest = json.loads(public)
            by_id = {item["source_id"]: item for item in manifest["sources"]}
            self.assertEqual(
                by_id["arlis_am"]["robots_crawl_signal"],
                "NO_ROOT_ROBOTS_FILE_OBSERVED",
            )
            self.assertEqual(by_id["petekamutner_am"]["robots_crawl_signal"], "ALLOW_ALL_OBSERVED")
            for source in manifest["sources"]:
                self.assertTrue(source["production_rights_status"].startswith("HOLD_"))
                self.assertFalse(source["robots_is_reuse_license"])
                self.assertFalse(source["production_rights_granted"])
                self.assertFalse(source["body_promotion_permitted"])

    def test_transient_failure_retries_without_weakening_the_capture(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            spec = _spec()
            transport = FakeTransport(_responses(spec), transient_failures=2)
            result = self.capture(root, spec=spec, transport=transport)
            receipt = json.loads((result.path / "receipt.json").read_text(encoding="utf-8"))
            first = receipt["sources"][0]["terms"]
            self.assertEqual(first["attempt_count"], 3)
            self.assertEqual(len(transport.calls), 10)

    def test_retry_exhaustion_unsafe_redirect_size_and_content_type_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            spec = _spec()
            with self.assertRaises(rights.LegalSourceRightsError):
                self.capture(
                    root,
                    spec=spec,
                    transport=FakeTransport(_responses(spec), transient_failures=3),
                )

        mutations = []
        spec = _spec()
        outside = _responses(spec)
        first_url = spec["sources"][0]["terms"]["url"]
        outside[first_url] = raw_acquisition.FetchResult(
            status_code=200,
            final_url="https://example.com/terms",
            redirects=("https://example.com/terms",),
            headers=(("Content-Type", "text/html"),),
            body=b"terms",
            peer_certificate_sha256="b" * 64,
        )
        mutations.append(FakeTransport(outside))

        oversized = _responses(spec)
        oversized[first_url] = _result(first_url, b"x" * (spec["sources"][0]["terms"]["max_bytes"] + 1))
        mutations.append(FakeTransport(oversized))

        wrong_type = _responses(spec)
        wrong_type[first_url] = _result(first_url, b"terms", content_type="application/json")
        mutations.append(FakeTransport(wrong_type))

        for transport in mutations:
            with (
                self.subTest(transport=transport),
                tempfile.TemporaryDirectory() as temporary,
                self.assertRaises(rights.LegalSourceRightsError),
            ):
                self.capture(Path(temporary), spec=spec, transport=transport)

    def test_spec_cannot_convert_robots_or_owner_approval_into_production_rights(self):
        cases = []
        production = _spec()
        production["production_release_enabled"] = True
        cases.append(production)

        rights_grant = _spec()
        rights_grant["sources"][0]["production_rights_status"] = "GRANTED_BY_ROBOTS"
        cases.append(rights_grant)

        body_promotion = _spec()
        body_promotion["sources"][0]["body_promotion_permitted"] = True
        cases.append(body_promotion)

        wrong_owner = _spec()
        wrong_owner["owner_authorization_sha256"] = "0" * 64
        cases.append(wrong_owner)

        for spec in cases:
            with self.subTest(spec=spec), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                with self.assertRaises(rights.LegalSourceRightsError):
                    self.capture(root, spec=spec, transport=FakeTransport(_responses(spec)))

    def test_duplicate_json_tampering_and_public_manifest_drift_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            duplicate = root / "duplicate.json"
            duplicate.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaises(rights.LegalSourceRightsError):
                rights.capture(
                    duplicate,
                    root / "private-rights",
                    root / "public.json",
                    transport=FakeTransport({}),
                )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = self.capture(root)
            body = next(result.path.rglob("terms.body"))
            body.write_bytes(body.read_bytes() + b"tamper")
            os.chmod(body, 0o600)
            with self.assertRaises(rights.LegalSourceRightsError):
                rights.verify_capture(result.path, root / "public.json")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = self.capture(root)
            manifest = json.loads((root / "public.json").read_text(encoding="utf-8"))
            manifest["production_release_enabled"] = True
            (root / "public.json").write_bytes(_canonical(manifest))
            with self.assertRaises(rights.LegalSourceRightsError):
                rights.verify_capture(result.path, root / "public.json")


if __name__ == "__main__":
    unittest.main()

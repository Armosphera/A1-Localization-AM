#!/usr/bin/env python3
"""Capture bounded legal-source terms and robots evidence into owner-only storage."""

from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import acquire_legal_source as raw_acquisition  # noqa: E402
from scripts import legal_source_intake_policy as intake_policy  # noqa: E402

CONTRACT_VERSION = "0.1.0-dev"
DEFAULT_SPEC_PATH = ROOT / "data" / "governance" / "legal_source_rights_capture_v1.json"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_source_rights" / "c4"
DEFAULT_PUBLIC_MANIFEST = ROOT / "data" / "governance" / "legal_source_rights_evidence_v1.json"
MAX_RIGHTS_BODY_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 20
MAX_REDIRECTS = 2
MAX_ATTEMPTS = 3
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
TRANSIENT_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
DATE_RE = re.compile(r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$")
CHECKSUM_LINE_RE = re.compile(r"^([0-9a-f]{64})  ([a-z0-9_./-]+)$")
EXPECTED_SOURCES = {
    "accountant_am": ("accountant-am", "metadata_only"),
    "arlis_am": ("arlis", "protected_official_content"),
    "datalex_am": ("datalex", "metadata_only"),
    "petekamutner_am": ("src-tax-customs", "protected_official_content"),
}
SPEC_KEYS = frozenset(
    {
        "schema_version",
        "evidence_id",
        "as_of_date",
        "owner_authorization_sha256",
        "production_release_enabled",
        "public_corpus_redistribution_enabled",
        "sources",
    }
)
SOURCE_KEYS = frozenset(
    {
        "source_id",
        "runtime_source_key",
        "capture_profile",
        "allowed_hosts",
        "terms",
        "robots",
        "terms_snapshot_status",
        "production_rights_status",
        "rights_basis_code",
        "body_promotion_permitted",
    }
)
ENDPOINT_KEYS = frozenset({"url", "accepted_statuses", "max_bytes", "allowed_content_types"})
RECEIPT_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "capture_id",
        "status",
        "captured_at",
        "as_of_date",
        "evidence_id",
        "owner_authorization_sha256",
        "spec_file",
        "spec_sha256",
        "robots_signals_are_not_reuse_licenses",
        "production_release_enabled",
        "public_corpus_redistribution_enabled",
        "sources",
    }
)
SOURCE_RECEIPT_KEYS = frozenset(
    {
        "source_id",
        "runtime_source_key",
        "capture_profile",
        "terms_snapshot_status",
        "robots_snapshot_status",
        "robots_crawl_signal",
        "robots_is_reuse_license",
        "production_rights_status",
        "rights_basis_code",
        "body_promotion_permitted",
        "terms",
        "robots",
    }
)
OBSERVATION_KEYS = frozenset(
    {
        "requested_url",
        "final_url",
        "redirects",
        "http_status",
        "content_type",
        "response_sha256",
        "response_bytes",
        "body_file",
        "peer_certificate_sha256",
        "selected_headers",
        "attempt_count",
    }
)
PUBLIC_MANIFEST_KEYS = frozenset(
    {
        "schema_version",
        "evidence_id",
        "as_of_date",
        "captured_at",
        "private_capture_id",
        "private_receipt_sha256",
        "owner_authorization_sha256",
        "robots_signals_are_not_reuse_licenses",
        "production_release_enabled",
        "public_corpus_redistribution_enabled",
        "sources",
    }
)
PUBLIC_SOURCE_KEYS = frozenset(
    {
        "source_id",
        "runtime_source_key",
        "capture_profile",
        "terms_snapshot_status",
        "robots_snapshot_status",
        "robots_crawl_signal",
        "robots_is_reuse_license",
        "production_rights_status",
        "rights_basis_code",
        "body_promotion_permitted",
        "production_rights_granted",
        "public_body_included",
        "terms",
        "robots",
    }
)
PUBLIC_OBSERVATION_KEYS = OBSERVATION_KEYS - {"body_file"}


class LegalSourceRightsError(RuntimeError):
    """A rights-evidence capture or receipt is malformed or unsafe."""


@dataclass(frozen=True)
class RightsCaptureResult:
    path: Path
    capture_id: str
    private_receipt_sha256: str
    public_manifest_sha256: str


class RightsTransport(Protocol):
    def fetch(
        self,
        url: str,
        *,
        validate_url: Callable[[str], None],
        accepted_statuses: frozenset[int],
        max_bytes: int,
        allowed_content_types: frozenset[str],
    ) -> raw_acquisition.FetchResult: ...


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise LegalSourceRightsError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LegalSourceRightsError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise LegalSourceRightsError(f"{path.name} must contain one JSON object")
    return value


def _canonical_json(value: Any) -> bytes:
    return raw_acquisition._canonical_json(value)


def _sha256(data: bytes) -> str:
    return raw_acquisition._sha256(data)


def _sha256_file(path: Path) -> str:
    return raw_acquisition._sha256_file(path)


def _safe_path(path: Path, label: str) -> Path:
    candidate = path.expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    raw_acquisition._reject_symlink(candidate, label)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise LegalSourceRightsError(f"{label} does not exist") from exc
    if not resolved.is_file():
        raise LegalSourceRightsError(f"{label} must be a regular file")
    return resolved


def _validate_url(url: str, allowed_hosts: frozenset[str]) -> None:
    if not isinstance(url, str) or len(url) > 2048:
        raise LegalSourceRightsError("rights evidence URL is invalid")
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or not host
        or host not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in {None, 443}
        or parsed.fragment
        or not parsed.path.startswith("/")
    ):
        raise LegalSourceRightsError("rights evidence URL is outside its exact HTTPS host boundary")


def _media_type(headers: tuple[tuple[str, str], ...], allowed: frozenset[str]) -> str:
    value = raw_acquisition._single_header(headers, "content-type", required=True)
    assert value is not None
    media_type = value.split(";", 1)[0].strip().lower()
    if media_type not in allowed:
        raise LegalSourceRightsError("rights evidence response content type is outside the allowlist")
    return media_type


def _validate_selected_headers(value: Any) -> None:
    if not isinstance(value, dict) or not set(value).issubset(raw_acquisition.SELECTED_RESPONSE_HEADERS):
        raise LegalSourceRightsError("rights evidence selected headers are invalid")
    for name, item in value.items():
        try:
            normalized = raw_acquisition._safe_header_value(item, name)
        except raw_acquisition.LegalSourceAcquisitionError as exc:
            raise LegalSourceRightsError("rights evidence selected headers are invalid") from exc
        if normalized != item:
            raise LegalSourceRightsError("rights evidence selected headers are not normalized")


class BoundedRightsTransport:
    """Direct, credential-free HTTPS transport that can evidence a bounded 404."""

    def __init__(self) -> None:
        self._context = ssl.create_default_context()

    def fetch(
        self,
        url: str,
        *,
        validate_url: Callable[[str], None],
        accepted_statuses: frozenset[int],
        max_bytes: int,
        allowed_content_types: frozenset[str],
    ) -> raw_acquisition.FetchResult:
        current_url = url
        redirects: list[str] = []
        for redirect_count in range(MAX_REDIRECTS + 1):
            validate_url(current_url)
            parsed = urlsplit(current_url)
            host = parsed.hostname
            if host is None:
                raise LegalSourceRightsError("rights evidence URL has no host")
            port = parsed.port or 443
            addresses = raw_acquisition._resolve_public_addresses(host, port)
            target = parsed.path or "/"
            if parsed.query:
                target = f"{target}?{parsed.query}"
            connection = raw_acquisition._PinnedHTTPSConnection(
                host,
                port,
                addresses[0],
                timeout=TIMEOUT_SECONDS,
                context=self._context,
            )
            try:
                connection.request(
                    "GET",
                    target,
                    headers={
                        "Accept": ", ".join(sorted(allowed_content_types)),
                        "Accept-Encoding": "identity",
                        "Connection": "close",
                        "Host": host,
                        "User-Agent": "A1-Suite-Legal-Rights-Evidence/0.1",
                    },
                )
                response = connection.getresponse()
                headers = tuple(response.getheaders())
                if response.status in REDIRECT_STATUSES:
                    if redirect_count >= MAX_REDIRECTS:
                        raise LegalSourceRightsError("rights evidence HTTPS redirect limit exceeded")
                    location = raw_acquisition._single_header(headers, "location", required=True)
                    assert location is not None
                    next_url = urljoin(current_url, location)
                    validate_url(next_url)
                    redirects.append(next_url)
                    current_url = next_url
                    continue
                if response.status in TRANSIENT_STATUSES:
                    raise raw_acquisition.TransientLegalSourceAcquisitionError(
                        f"rights evidence HTTPS returned transient status {response.status}"
                    )
                if response.status not in accepted_statuses:
                    raise LegalSourceRightsError(
                        f"rights evidence HTTPS returned unexpected status {response.status}"
                    )
                encoding = raw_acquisition._single_header(headers, "content-encoding")
                if encoding not in {None, "", "identity"}:
                    raise LegalSourceRightsError("compressed rights evidence is not accepted")
                length = raw_acquisition._single_header(headers, "content-length")
                if length is not None and (not length.isdigit() or int(length) > max_bytes):
                    raise LegalSourceRightsError("rights evidence content length exceeds its boundary")
                _media_type(headers, allowed_content_types)
                body = bytearray()
                while True:
                    chunk = response.read(min(64 * 1024, max_bytes + 1 - len(body)))
                    if not chunk:
                        break
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise LegalSourceRightsError("rights evidence body exceeds its boundary")
                return raw_acquisition.FetchResult(
                    status_code=response.status,
                    final_url=current_url,
                    redirects=tuple(redirects),
                    headers=headers,
                    body=bytes(body),
                    peer_certificate_sha256=connection.peer_certificate_sha256,
                )
            except raw_acquisition.TransientLegalSourceAcquisitionError:
                raise
            except LegalSourceRightsError:
                raise
            except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
                raise raw_acquisition.TransientLegalSourceAcquisitionError(
                    "rights evidence HTTPS acquisition failed"
                ) from exc
            finally:
                connection.close()
        raise LegalSourceRightsError("rights evidence HTTPS acquisition did not complete")


def _endpoint(value: Any, *, kind: str, allowed_hosts: frozenset[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != ENDPOINT_KEYS:
        raise LegalSourceRightsError(f"{kind} endpoint has an invalid exact schema")
    url = value.get("url")
    _validate_url(url, allowed_hosts)
    accepted_statuses = value.get("accepted_statuses")
    expected_statuses = [200] if kind == "terms" else [200, 404]
    allowed_content_types = value.get("allowed_content_types")
    max_bytes = value.get("max_bytes")
    if (
        accepted_statuses != expected_statuses
        or not isinstance(max_bytes, int)
        or isinstance(max_bytes, bool)
        or not 1 <= max_bytes <= MAX_RIGHTS_BODY_BYTES
        or not isinstance(allowed_content_types, list)
        or not allowed_content_types
        or len(allowed_content_types) != len(set(allowed_content_types))
        or not set(allowed_content_types).issubset({"text/html", "text/plain"})
    ):
        raise LegalSourceRightsError(f"{kind} endpoint weakens the bounded capture contract")
    return value


def _validated_spec(path: Path) -> tuple[dict[str, Any], bytes]:
    resolved = _safe_path(path, "rights capture spec")
    spec = _load_json(resolved)
    canonical = _canonical_json(spec)
    if resolved.read_bytes() != canonical or set(spec) != SPEC_KEYS:
        raise LegalSourceRightsError("rights capture spec is not exact canonical JSON")
    if (
        spec.get("schema_version") != 1
        or spec.get("evidence_id") != "a1-legal-source-rights-evidence-v1"
        or not DATE_RE.fullmatch(str(spec.get("as_of_date", "")))
        or spec.get("owner_authorization_sha256") != intake_policy.OWNER_RECEIPT_SHA256
        or spec.get("production_release_enabled") is not False
        or spec.get("public_corpus_redistribution_enabled") is not False
    ):
        raise LegalSourceRightsError("rights capture spec weakens the production hold")
    sources = spec.get("sources")
    if not isinstance(sources, list) or len(sources) != len(EXPECTED_SOURCES):
        raise LegalSourceRightsError("rights capture source inventory is incomplete")
    observed_ids: list[str] = []
    for source in sources:
        if not isinstance(source, dict) or set(source) != SOURCE_KEYS:
            raise LegalSourceRightsError("rights capture source has an invalid exact schema")
        source_id = source.get("source_id")
        observed_ids.append(source_id)
        expected = EXPECTED_SOURCES.get(source_id)
        allowed_hosts = source.get("allowed_hosts")
        policy_source = intake_policy.EXPECTED_SOURCES.get(source_id)
        if (
            expected is None
            or not isinstance(allowed_hosts, list)
            or len(allowed_hosts) != len(set(allowed_hosts))
            or set(allowed_hosts) != policy_source["hosts"]
            or (source.get("runtime_source_key"), source.get("capture_profile")) != expected
            or source.get("terms_snapshot_status") != "CAPTURED_PRIVATE_HASH_BOUND_NO_REUSE_GRANT"
            or not str(source.get("production_rights_status", "")).startswith("HOLD_")
            or not str(source.get("rights_basis_code", ""))
            or source.get("body_promotion_permitted") is not False
        ):
            raise LegalSourceRightsError(f"rights capture boundary drifted for {source_id}")
        hosts = frozenset(allowed_hosts)
        _endpoint(source.get("terms"), kind="terms", allowed_hosts=hosts)
        _endpoint(source.get("robots"), kind="robots", allowed_hosts=hosts)
    if observed_ids != sorted(EXPECTED_SOURCES):
        raise LegalSourceRightsError("rights capture sources must use the exact stable order")
    return spec, canonical


def _fetch_with_retry(
    transport: RightsTransport,
    endpoint: dict[str, Any],
    *,
    validate_url: Callable[[str], None],
    sleeper: Callable[[float], None],
) -> tuple[raw_acquisition.FetchResult, int]:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return (
                transport.fetch(
                    endpoint["url"],
                    validate_url=validate_url,
                    accepted_statuses=frozenset(endpoint["accepted_statuses"]),
                    max_bytes=endpoint["max_bytes"],
                    allowed_content_types=frozenset(endpoint["allowed_content_types"]),
                ),
                attempt,
            )
        except raw_acquisition.TransientLegalSourceAcquisitionError as exc:
            if attempt >= MAX_ATTEMPTS:
                raise LegalSourceRightsError("rights evidence HTTPS retry limit exhausted") from exc
            sleeper(float(2 ** (attempt - 1)))
    raise LegalSourceRightsError("rights evidence retry loop did not complete")


def _robots_signal(status: int, body: bytes) -> str:
    if status == 404:
        return "NO_ROOT_ROBOTS_FILE_OBSERVED"
    text = body.decode("utf-8-sig", errors="replace")
    directives = []
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        name, value = line.split(":", 1)
        directives.append((name.strip().lower(), value.strip()))
    if not directives:
        return "EMPTY_RULESET_OBSERVED"
    star_seen = any(name == "user-agent" and value == "*" for name, value in directives)
    nonempty_disallow = any(name == "disallow" and value for name, value in directives)
    if star_seen and not nonempty_disallow:
        return "ALLOW_ALL_OBSERVED"
    return "RULES_PRESENT_REVIEW_REQUIRED"


def _observation(
    fetched: raw_acquisition.FetchResult,
    *,
    endpoint: dict[str, Any],
    body_file: str,
    attempt_count: int,
    kind: str,
) -> dict[str, Any]:
    if fetched.status_code not in endpoint["accepted_statuses"]:
        raise LegalSourceRightsError("transport returned a status outside the endpoint contract")
    if len(fetched.body) > endpoint["max_bytes"] or (kind == "terms" and not fetched.body):
        raise LegalSourceRightsError("rights evidence body size is outside its endpoint boundary")
    media_type = _media_type(fetched.headers, frozenset(endpoint["allowed_content_types"]))
    if not HEX64_RE.fullmatch(fetched.peer_certificate_sha256):
        raise LegalSourceRightsError("rights evidence peer certificate identity is invalid")
    return {
        "requested_url": endpoint["url"],
        "final_url": fetched.final_url,
        "redirects": list(fetched.redirects),
        "http_status": fetched.status_code,
        "content_type": media_type,
        "response_sha256": _sha256(fetched.body),
        "response_bytes": len(fetched.body),
        "body_file": body_file,
        "peer_certificate_sha256": fetched.peer_certificate_sha256,
        "selected_headers": raw_acquisition._selected_headers(fetched.headers),
        "attempt_count": attempt_count,
    }


def _receipt_identity(receipt: dict[str, Any]) -> dict[str, Any]:
    return {key: receipt[key] for key in sorted(RECEIPT_KEYS - {"capture_id", "captured_at"})}


def _public_observation(value: dict[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != "body_file"}


def _public_manifest(receipt: dict[str, Any], receipt_sha256: str) -> dict[str, Any]:
    sources = []
    for source in receipt["sources"]:
        sources.append(
            {
                "source_id": source["source_id"],
                "runtime_source_key": source["runtime_source_key"],
                "capture_profile": source["capture_profile"],
                "terms_snapshot_status": source["terms_snapshot_status"],
                "robots_snapshot_status": source["robots_snapshot_status"],
                "robots_crawl_signal": source["robots_crawl_signal"],
                "robots_is_reuse_license": False,
                "production_rights_status": source["production_rights_status"],
                "rights_basis_code": source["rights_basis_code"],
                "body_promotion_permitted": False,
                "production_rights_granted": False,
                "public_body_included": False,
                "terms": _public_observation(source["terms"]),
                "robots": _public_observation(source["robots"]),
            }
        )
    return {
        "schema_version": 1,
        "evidence_id": receipt["evidence_id"],
        "as_of_date": receipt["as_of_date"],
        "captured_at": receipt["captured_at"],
        "private_capture_id": receipt["capture_id"],
        "private_receipt_sha256": receipt_sha256,
        "owner_authorization_sha256": receipt["owner_authorization_sha256"],
        "robots_signals_are_not_reuse_licenses": True,
        "production_release_enabled": False,
        "public_corpus_redistribution_enabled": False,
        "sources": sources,
    }


def _write_public_manifest(path: Path, manifest: dict[str, Any]) -> str:
    raw_acquisition._reject_symlink(path, "public rights evidence manifest")
    path.parent.mkdir(parents=True, exist_ok=True)
    body = _canonical_json(manifest)
    temporary = path.parent / f".{path.name}.{os.getpid()}.tmp"
    raw_acquisition._reject_symlink(temporary, "public rights evidence staging file")
    try:
        with temporary.open("xb") as handle:
            handle.write(body)
        os.replace(temporary, path)
    except OSError as exc:
        raise LegalSourceRightsError("could not publish the value-free rights evidence manifest") from exc
    finally:
        temporary.unlink(missing_ok=True)
    return _sha256(body)


def _parse_checksums(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise LegalSourceRightsError("rights evidence checksums cannot be read") from exc
    checksums: dict[str, str] = {}
    for line in lines:
        match = CHECKSUM_LINE_RE.fullmatch(line)
        if match is None:
            raise LegalSourceRightsError("rights evidence checksum line is invalid")
        digest, relative = match.groups()
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts or relative in checksums:
            raise LegalSourceRightsError("rights evidence checksum path is invalid or duplicated")
        checksums[relative] = digest
    return checksums


def _verify_capture(path: Path, *, require_identity_path: bool) -> dict[str, Any]:
    raw_acquisition._reject_symlink(path, "rights evidence capture")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise LegalSourceRightsError("rights evidence capture does not exist") from exc
    if not resolved.is_dir():
        raise LegalSourceRightsError("rights evidence capture must be a directory")
    try:
        raw_acquisition._verify_modes(resolved)
    except raw_acquisition.LegalSourceAcquisitionError as exc:
        raise LegalSourceRightsError(str(exc)) from exc
    receipt = _load_json(resolved / "receipt.json")
    if set(receipt) != RECEIPT_KEYS or receipt.get("schema_version") != 1:
        raise LegalSourceRightsError("rights evidence receipt has an invalid exact schema")
    if (
        receipt.get("contract_version") != CONTRACT_VERSION
        or receipt.get("status") != "captured_private_hash_bound_production_hold"
        or receipt.get("robots_signals_are_not_reuse_licenses") is not True
        or receipt.get("production_release_enabled") is not False
        or receipt.get("public_corpus_redistribution_enabled") is not False
        or receipt.get("owner_authorization_sha256") != intake_policy.OWNER_RECEIPT_SHA256
        or receipt.get("spec_file") != "capture_spec.json"
        or not HEX64_RE.fullmatch(str(receipt.get("capture_id", "")))
        or not HEX64_RE.fullmatch(str(receipt.get("spec_sha256", "")))
    ):
        raise LegalSourceRightsError("rights evidence receipt weakens the production hold")
    raw_acquisition._verify_timestamp(receipt.get("captured_at"))
    if require_identity_path and resolved.name != receipt["capture_id"]:
        raise LegalSourceRightsError("rights evidence path does not match its capture identity")
    if _sha256(_canonical_json(_receipt_identity(receipt))) != receipt["capture_id"]:
        raise LegalSourceRightsError("rights evidence capture identity is invalid")
    spec_bytes = (resolved / "capture_spec.json").read_bytes()
    spec = _load_json(resolved / "capture_spec.json")
    if spec_bytes != _canonical_json(spec) or _sha256(spec_bytes) != receipt["spec_sha256"]:
        raise LegalSourceRightsError("stored rights capture spec is not canonical or hash-identical")
    with tempfile.TemporaryDirectory() as temporary:
        spec_copy = Path(temporary) / "spec.json"
        spec_copy.write_bytes(spec_bytes)
        _validated_spec(spec_copy)
    if (
        receipt.get("as_of_date") != spec["as_of_date"]
        or receipt.get("evidence_id") != spec["evidence_id"]
        or receipt.get("owner_authorization_sha256") != spec["owner_authorization_sha256"]
    ):
        raise LegalSourceRightsError("rights evidence receipt and capture spec differ")
    spec_by_id = {item["source_id"]: item for item in spec["sources"]}
    source_by_id = {item["source_id"]: item for item in receipt.get("sources", []) if isinstance(item, dict)}
    if (
        set(source_by_id) != set(EXPECTED_SOURCES)
        or len(receipt.get("sources", [])) != len(EXPECTED_SOURCES)
        or [item.get("source_id") for item in receipt["sources"]] != sorted(EXPECTED_SOURCES)
    ):
        raise LegalSourceRightsError("rights evidence receipt source inventory is incomplete")
    required_files = {"checksums.sha256", "capture_spec.json", "receipt.json"}
    for source_id in sorted(EXPECTED_SOURCES):
        source = source_by_id[source_id]
        source_spec = spec_by_id[source_id]
        if (
            set(source) != SOURCE_RECEIPT_KEYS
            or source.get("source_id") != source_id
            or source.get("runtime_source_key") != source_spec["runtime_source_key"]
            or source.get("capture_profile") != source_spec["capture_profile"]
            or source.get("terms_snapshot_status") != source_spec["terms_snapshot_status"]
            or not str(source.get("robots_snapshot_status", "")).startswith("CAPTURED_")
            or source.get("production_rights_status") != source_spec["production_rights_status"]
            or source.get("rights_basis_code") != source_spec["rights_basis_code"]
            or source.get("body_promotion_permitted") is not False
            or source.get("robots_is_reuse_license") is not False
        ):
            raise LegalSourceRightsError(f"rights evidence source boundary drifted for {source_id}")
        for kind in ("terms", "robots"):
            observation = source.get(kind)
            if not isinstance(observation, dict):
                raise LegalSourceRightsError(f"rights evidence {kind} observation is missing")
            endpoint = source_spec[kind]
            body_file = observation.get("body_file")
            expected_file = f"sources/{source_id}/{kind}.body"
            required_files.add(expected_file)
            if (
                set(observation) != OBSERVATION_KEYS
                or body_file != expected_file
                or observation.get("requested_url") != endpoint["url"]
                or observation.get("http_status") not in endpoint["accepted_statuses"]
                or observation.get("content_type") not in endpoint["allowed_content_types"]
                or not HEX64_RE.fullmatch(str(observation.get("response_sha256", "")))
                or not HEX64_RE.fullmatch(str(observation.get("peer_certificate_sha256", "")))
                or not isinstance(observation.get("response_bytes"), int)
                or not 0 <= observation["response_bytes"] <= endpoint["max_bytes"]
                or (kind == "terms" and observation["response_bytes"] == 0)
                or not isinstance(observation.get("attempt_count"), int)
                or not 1 <= observation["attempt_count"] <= MAX_ATTEMPTS
                or not isinstance(observation.get("redirects"), list)
                or not isinstance(observation.get("selected_headers"), dict)
            ):
                raise LegalSourceRightsError(f"rights evidence {kind} identity is invalid")
            allowed_hosts = frozenset(source_spec["allowed_hosts"])
            _validate_url(observation.get("final_url"), allowed_hosts)
            for redirect in observation["redirects"]:
                _validate_url(redirect, allowed_hosts)
            _validate_selected_headers(observation["selected_headers"])
            body = (resolved / expected_file).read_bytes()
            if len(body) != observation["response_bytes"] or _sha256(body) != observation["response_sha256"]:
                raise LegalSourceRightsError(f"rights evidence {kind} body is not hash-identical")
        expected_signal = _robots_signal(source["robots"]["http_status"], (resolved / source["robots"]["body_file"]).read_bytes())
        if (
            source.get("robots_crawl_signal") != expected_signal
            or source.get("robots_snapshot_status") != f"CAPTURED_{expected_signal}"
        ):
            raise LegalSourceRightsError(f"rights evidence robots signal drifted for {source_id}")
    files = {item.relative_to(resolved).as_posix() for item in resolved.rglob("*") if item.is_file()}
    if files != required_files:
        raise LegalSourceRightsError("rights evidence file inventory is invalid")
    checksums = _parse_checksums(resolved / "checksums.sha256")
    if set(checksums) != required_files - {"checksums.sha256"}:
        raise LegalSourceRightsError("rights evidence checksum inventory is incomplete")
    for relative, digest in checksums.items():
        if _sha256_file(resolved / relative) != digest:
            raise LegalSourceRightsError(f"rights evidence checksum mismatch: {relative}")
    return receipt


def verify_capture(path: Path, public_manifest_path: Path | None = None) -> RightsCaptureResult:
    receipt = _verify_capture(path, require_identity_path=True)
    receipt_sha256 = _sha256_file(path / "receipt.json")
    manifest = _public_manifest(receipt, receipt_sha256)
    manifest_sha256 = _sha256(_canonical_json(manifest))
    if public_manifest_path is not None:
        observed = validate_public_manifest(public_manifest_path)
        if observed != manifest or public_manifest_path.read_bytes() != _canonical_json(observed):
            raise LegalSourceRightsError("public rights evidence manifest is stale or non-canonical")
    return RightsCaptureResult(path, receipt["capture_id"], receipt_sha256, manifest_sha256)


def validate_public_manifest(
    path: Path = DEFAULT_PUBLIC_MANIFEST,
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec, _spec_bytes = _validated_spec(spec_path)
    manifest = _load_json(path)
    if path.read_bytes() != _canonical_json(manifest) or set(manifest) != PUBLIC_MANIFEST_KEYS:
        raise LegalSourceRightsError("public rights evidence manifest is not exact canonical JSON")
    if (
        manifest.get("schema_version") != 1
        or manifest.get("evidence_id") != spec["evidence_id"]
        or manifest.get("as_of_date") != spec["as_of_date"]
        or manifest.get("owner_authorization_sha256") != spec["owner_authorization_sha256"]
        or manifest.get("robots_signals_are_not_reuse_licenses") is not True
        or manifest.get("production_release_enabled") is not False
        or manifest.get("public_corpus_redistribution_enabled") is not False
        or not HEX64_RE.fullmatch(str(manifest.get("private_capture_id", "")))
        or not HEX64_RE.fullmatch(str(manifest.get("private_receipt_sha256", "")))
    ):
        raise LegalSourceRightsError("public rights evidence manifest weakens the production hold")
    raw_acquisition._verify_timestamp(manifest.get("captured_at"))
    sources = manifest.get("sources")
    if (
        not isinstance(sources, list)
        or len(sources) != len(EXPECTED_SOURCES)
        or [item.get("source_id") for item in sources if isinstance(item, dict)] != sorted(EXPECTED_SOURCES)
    ):
        raise LegalSourceRightsError("public rights evidence source inventory is incomplete")
    spec_by_id = {item["source_id"]: item for item in spec["sources"]}
    for source in sources:
        if not isinstance(source, dict) or set(source) != PUBLIC_SOURCE_KEYS:
            raise LegalSourceRightsError("public rights evidence source has an invalid exact schema")
        source_id = source["source_id"]
        source_spec = spec_by_id[source_id]
        if (
            source.get("runtime_source_key") != source_spec["runtime_source_key"]
            or source.get("capture_profile") != source_spec["capture_profile"]
            or source.get("terms_snapshot_status") != source_spec["terms_snapshot_status"]
            or source.get("production_rights_status") != source_spec["production_rights_status"]
            or source.get("rights_basis_code") != source_spec["rights_basis_code"]
            or source.get("body_promotion_permitted") is not False
            or source.get("production_rights_granted") is not False
            or source.get("public_body_included") is not False
            or source.get("robots_is_reuse_license") is not False
            or not str(source.get("robots_snapshot_status", "")).startswith("CAPTURED_")
            or source.get("robots_snapshot_status") != f"CAPTURED_{source.get('robots_crawl_signal')}"
        ):
            raise LegalSourceRightsError(f"public rights evidence boundary drifted for {source_id}")
        for kind in ("terms", "robots"):
            observation = source.get(kind)
            endpoint = source_spec[kind]
            if (
                not isinstance(observation, dict)
                or set(observation) != PUBLIC_OBSERVATION_KEYS
                or observation.get("requested_url") != endpoint["url"]
                or observation.get("http_status") not in endpoint["accepted_statuses"]
                or observation.get("content_type") not in endpoint["allowed_content_types"]
                or not HEX64_RE.fullmatch(str(observation.get("response_sha256", "")))
                or not HEX64_RE.fullmatch(str(observation.get("peer_certificate_sha256", "")))
                or not isinstance(observation.get("response_bytes"), int)
                or not 0 <= observation["response_bytes"] <= endpoint["max_bytes"]
                or (kind == "terms" and observation["response_bytes"] == 0)
                or not isinstance(observation.get("attempt_count"), int)
                or not 1 <= observation["attempt_count"] <= MAX_ATTEMPTS
                or not isinstance(observation.get("redirects"), list)
                or not isinstance(observation.get("selected_headers"), dict)
            ):
                raise LegalSourceRightsError(f"public rights evidence {kind} observation is invalid")
            allowed_hosts = frozenset(source_spec["allowed_hosts"])
            _validate_url(observation.get("final_url"), allowed_hosts)
            for redirect in observation["redirects"]:
                _validate_url(redirect, allowed_hosts)
            _validate_selected_headers(observation["selected_headers"])
        signal = source.get("robots_crawl_signal")
        robots_status = source["robots"]["http_status"]
        if (
            (robots_status == 404 and signal != "NO_ROOT_ROBOTS_FILE_OBSERVED")
            or (robots_status == 200 and signal == "NO_ROOT_ROBOTS_FILE_OBSERVED")
            or signal
            not in {
                "NO_ROOT_ROBOTS_FILE_OBSERVED",
                "ALLOW_ALL_OBSERVED",
                "EMPTY_RULESET_OBSERVED",
                "RULES_PRESENT_REVIEW_REQUIRED",
            }
        ):
            raise LegalSourceRightsError(f"public robots signal is inconsistent for {source_id}")
    return manifest


def capture(
    spec_path: Path = DEFAULT_SPEC_PATH,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    public_manifest_path: Path = DEFAULT_PUBLIC_MANIFEST,
    *,
    transport: RightsTransport | None = None,
    clock: Callable[[], dt.datetime] | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> RightsCaptureResult:
    spec, spec_bytes = _validated_spec(spec_path)
    fetcher = transport or BoundedRightsTransport()
    bodies: dict[str, bytes] = {}
    source_receipts = []
    for source in spec["sources"]:
        allowed_hosts = frozenset(source["allowed_hosts"])

        def validate_url(url: str, *, hosts: frozenset[str] = allowed_hosts) -> None:
            _validate_url(url, hosts)

        observations = {}
        for kind in ("terms", "robots"):
            endpoint = source[kind]
            fetched, attempt_count = _fetch_with_retry(
                fetcher,
                endpoint,
                validate_url=validate_url,
                sleeper=sleeper,
            )
            validate_url(fetched.final_url)
            for redirect in fetched.redirects:
                validate_url(redirect)
            body_file = f"sources/{source['source_id']}/{kind}.body"
            observations[kind] = _observation(
                fetched,
                endpoint=endpoint,
                body_file=body_file,
                attempt_count=attempt_count,
                kind=kind,
            )
            bodies[body_file] = fetched.body
        robots_signal = _robots_signal(observations["robots"]["http_status"], bodies[observations["robots"]["body_file"]])
        source_receipts.append(
            {
                "source_id": source["source_id"],
                "runtime_source_key": source["runtime_source_key"],
                "capture_profile": source["capture_profile"],
                "terms_snapshot_status": source["terms_snapshot_status"],
                "robots_snapshot_status": f"CAPTURED_{robots_signal}",
                "robots_crawl_signal": robots_signal,
                "robots_is_reuse_license": False,
                "production_rights_status": source["production_rights_status"],
                "rights_basis_code": source["rights_basis_code"],
                "body_promotion_permitted": False,
                "terms": observations["terms"],
                "robots": observations["robots"],
            }
        )
    moment = (clock or (lambda: dt.datetime.now(dt.timezone.utc)))()
    receipt = {
        "schema_version": 1,
        "contract_version": CONTRACT_VERSION,
        "capture_id": "",
        "status": "captured_private_hash_bound_production_hold",
        "captured_at": raw_acquisition._timestamp(moment),
        "as_of_date": spec["as_of_date"],
        "evidence_id": spec["evidence_id"],
        "owner_authorization_sha256": spec["owner_authorization_sha256"],
        "spec_file": "capture_spec.json",
        "spec_sha256": _sha256(spec_bytes),
        "robots_signals_are_not_reuse_licenses": True,
        "production_release_enabled": False,
        "public_corpus_redistribution_enabled": False,
        "sources": source_receipts,
    }
    receipt["capture_id"] = _sha256(_canonical_json(_receipt_identity(receipt)))
    try:
        destination_root = raw_acquisition._protected_output_root(output_root)
    except raw_acquisition.LegalSourceAcquisitionError as exc:
        raise LegalSourceRightsError(str(exc)) from exc
    target = destination_root / receipt["capture_id"]
    raw_acquisition._reject_symlink(target, "rights evidence target")
    if target.exists():
        existing = _verify_capture(target, require_identity_path=True)
        if _receipt_identity(existing) != _receipt_identity(receipt):
            raise LegalSourceRightsError("existing rights evidence identity differs from this capture")
    else:
        stage = Path(tempfile.mkdtemp(prefix=".rights-", dir=destination_root))
        os.chmod(stage, 0o700)
        try:
            files = {"capture_spec.json": spec_bytes}
            files.update(bodies)
            receipt_bytes = _canonical_json(receipt)
            files["receipt.json"] = receipt_bytes
            for relative, body in files.items():
                destination = stage / relative
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                raw_acquisition._write_protected(destination, body)
            for directory in [stage, *(item for item in stage.rglob("*") if item.is_dir())]:
                os.chmod(directory, 0o700)
            checksums = "".join(
                f"{_sha256(body)}  {relative}\n" for relative, body in sorted(files.items())
            ).encode("ascii")
            raw_acquisition._write_protected(stage / "checksums.sha256", checksums)
            _verify_capture(stage, require_identity_path=False)
            stage.rename(target)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    verified = _verify_capture(target, require_identity_path=True)
    receipt_sha256 = _sha256_file(target / "receipt.json")
    public_manifest = _public_manifest(verified, receipt_sha256)
    public_manifest_sha256 = _write_public_manifest(public_manifest_path, public_manifest)
    return RightsCaptureResult(target, receipt["capture_id"], receipt_sha256, public_manifest_sha256)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--public-manifest", type=Path, default=DEFAULT_PUBLIC_MANIFEST)
    parser.add_argument("--verify", type=Path)
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        result = (
            verify_capture(args.verify, args.public_manifest)
            if args.verify is not None
            else capture(args.spec, args.output_root, args.public_manifest)
        )
    except (LegalSourceRightsError, raw_acquisition.LegalSourceAcquisitionError) as exc:
        print(f"legal source rights evidence failed: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "capture_id": result.capture_id,
                "path": str(result.path),
                "private_receipt_sha256": result.private_receipt_sha256,
                "public_manifest_sha256": result.public_manifest_sha256,
                "production_rights_effect": "none",
            },
            ensure_ascii=True,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Acquire one policy-approved public legal document into protected local storage."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import stat
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import legal_source_intake_policy as intake_policy  # noqa: E402

CONTRACT_VERSION = "0.1.0-dev"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_sources"
MAX_SOURCE_BYTES = 20 * 1024 * 1024
TIMEOUT_SECONDS = 20
MAX_REDIRECTS = 2
MAX_ATTEMPTS = 3
ALLOWED_CONTENT_TYPES = frozenset(
    {"application/pdf", "application/xml", "text/html", "text/plain"}
)
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
TRANSIENT_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})
SELECTED_RESPONSE_HEADERS = frozenset({"etag", "last-modified"})
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CHECKSUM_LINE = re.compile(r"^([0-9a-f]{64})  ([a-zA-Z0-9._-]+)$")
RECEIPT_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "acquisition_id",
        "status",
        "retrieved_at",
        "development_only",
        "production_release_enabled",
        "runtime_integration_enabled",
        "source_body_may_enter_git",
        "authorization_id",
        "authorization_sha256",
        "policy_version",
        "policy_sha256",
        "source_id",
        "content_class",
        "authority_class",
        "requested_url",
        "final_url",
        "redirects",
        "acquisition_mode",
        "intended_uses",
        "http_status",
        "content_type",
        "source_file",
        "source_sha256",
        "source_bytes",
        "request_file",
        "request_sha256",
        "selected_headers",
        "peer_certificate_sha256",
        "attempt_count",
    }
)
REQUIRED_FILES = frozenset(
    {"checksums.sha256", "receipt.json", "request.json", "source.body"}
)


class LegalSourceAcquisitionError(RuntimeError):
    """The requested acquisition or stored receipt is unsafe or malformed."""


class TransientLegalSourceAcquisitionError(LegalSourceAcquisitionError):
    """A bounded retry may recover this transport failure."""


@dataclass(frozen=True)
class FetchResult:
    status_code: int
    final_url: str
    redirects: tuple[str, ...]
    headers: tuple[tuple[str, str], ...]
    body: bytes
    peer_certificate_sha256: str


@dataclass(frozen=True)
class AcquisitionResult:
    path: Path
    acquisition_id: str
    source_sha256: str
    source_bytes: int
    content_type: str


class AcquisitionTransport(Protocol):
    def fetch(
        self,
        url: str,
        *,
        validate_url: Callable[[str], None],
    ) -> FetchResult: ...


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise LegalSourceAcquisitionError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LegalSourceAcquisitionError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise LegalSourceAcquisitionError(f"{path.name} must contain one JSON object")
    return value


def _canonical_json(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    ).encode("ascii")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _reject_symlink(path: Path, label: str) -> None:
    if path.is_symlink():
        raise LegalSourceAcquisitionError(f"{label} cannot be a symbolic link")


def _request_path(path: Path) -> Path:
    candidate = path.expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    _reject_symlink(candidate, "intake request")
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise LegalSourceAcquisitionError("intake request does not exist") from exc
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise LegalSourceAcquisitionError("intake request must be a regular file")
    return resolved


def _protected_output_root(path: Path) -> Path:
    candidate = path.expanduser()
    _reject_symlink(candidate, "output root")
    resolved = candidate.resolve(strict=False)
    repository = ROOT.resolve()
    private = (ROOT / "private").resolve()
    lexical = candidate.absolute()
    if (
        _inside(lexical, repository) and not _inside(resolved, private)
    ) or (_inside(resolved, repository) and not _inside(resolved, private)):
        raise LegalSourceAcquisitionError(
            "external source bodies must stay outside Git or below private/"
        )
    try:
        if resolved.exists():
            if not resolved.is_dir():
                raise LegalSourceAcquisitionError("output root must be a directory")
            if resolved.stat().st_mode & 0o077:
                raise LegalSourceAcquisitionError(
                    "existing output root must deny group and world access"
                )
        else:
            resolved.mkdir(parents=True, mode=0o700)
        os.chmod(resolved, 0o700)
    except OSError as exc:
        raise LegalSourceAcquisitionError("output root cannot be protected") from exc
    return resolved


def _write_protected(path: Path, data: bytes) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(data)
        os.chmod(path, 0o600)
    except OSError as exc:
        raise LegalSourceAcquisitionError(
            f"could not write protected acquisition file {path.name}"
        ) from exc


def _safe_header_value(value: str, label: str) -> str:
    if not isinstance(value, str) or len(value) > 512:
        raise LegalSourceAcquisitionError(f"{label} response header is invalid")
    normalized = unicodedata.normalize("NFC", value.strip())
    if any(unicodedata.category(character) == "Cc" for character in normalized):
        raise LegalSourceAcquisitionError(f"{label} response header is invalid")
    return normalized


def _header_values(
    headers: tuple[tuple[str, str], ...], name: str
) -> tuple[str, ...]:
    return tuple(value for key, value in headers if key.lower() == name)


def _single_header(
    headers: tuple[tuple[str, str], ...], name: str, *, required: bool = False
) -> str | None:
    values = _header_values(headers, name)
    if not values:
        if required:
            raise LegalSourceAcquisitionError(f"response requires one {name} header")
        return None
    if len(values) != 1:
        raise LegalSourceAcquisitionError(f"response contains duplicate {name} headers")
    return _safe_header_value(values[0], name)


def _selected_headers(headers: tuple[tuple[str, str], ...]) -> dict[str, str]:
    selected = {}
    for name in sorted(SELECTED_RESPONSE_HEADERS):
        value = _single_header(headers, name)
        if value is not None:
            selected[name] = value
    return selected


def _content_type(headers: tuple[tuple[str, str], ...]) -> str:
    value = _single_header(headers, "content-type", required=True)
    assert value is not None
    media_type = value.split(";", 1)[0].strip().lower()
    if media_type not in ALLOWED_CONTENT_TYPES:
        raise LegalSourceAcquisitionError(
            f"response content type is outside the allowlist: {media_type or 'empty'}"
        )
    return media_type


def _resolve_public_addresses(host: str, port: int) -> tuple[str, ...]:
    try:
        values = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_STREAM,
            proto=socket.IPPROTO_TCP,
        )
    except OSError as exc:
        raise LegalSourceAcquisitionError("source host could not be resolved") from exc
    addresses = {item[4][0] for item in values}
    if not addresses:
        raise LegalSourceAcquisitionError("source host resolved to no address")
    parsed = []
    for address in addresses:
        try:
            value = ipaddress.ip_address(address)
        except ValueError as exc:
            raise LegalSourceAcquisitionError("source host resolved unsafely") from exc
        if not value.is_global:
            raise LegalSourceAcquisitionError(
                "source host resolved to a non-public network address"
            )
        parsed.append(value)
    return tuple(str(value) for value in sorted(parsed, key=lambda item: (item.version, int(item))))


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(
        self,
        host: str,
        port: int,
        address: str,
        *,
        timeout: int,
        context: ssl.SSLContext,
    ) -> None:
        super().__init__(host=host, port=port, timeout=timeout, context=context)
        self._pinned_address = address
        self.peer_certificate_sha256 = ""

    def connect(self) -> None:
        if self._tunnel_host:
            raise LegalSourceAcquisitionError("HTTPS proxy tunnels are not supported")
        raw_socket = socket.create_connection(
            (self._pinned_address, self.port),
            self.timeout,
            self.source_address,
        )
        try:
            self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            raise
        certificate = self.sock.getpeercert(binary_form=True)
        if not certificate:
            self.close()
            raise LegalSourceAcquisitionError("HTTPS peer certificate is unavailable")
        self.peer_certificate_sha256 = _sha256(certificate)


class BoundedHttpsTransport:
    """Direct HTTPS transport with public-IP pinning and no ambient credentials."""

    def __init__(self) -> None:
        self._context = ssl.create_default_context()

    def fetch(
        self,
        url: str,
        *,
        validate_url: Callable[[str], None],
    ) -> FetchResult:
        current_url = url
        redirects: list[str] = []
        for redirect_count in range(MAX_REDIRECTS + 1):
            validate_url(current_url)
            parsed = urlsplit(current_url)
            host = parsed.hostname
            if host is None:
                raise LegalSourceAcquisitionError("source URL has no host")
            port = parsed.port or 443
            addresses = _resolve_public_addresses(host, port)
            target = parsed.path or "/"
            if parsed.query:
                target = f"{target}?{parsed.query}"
            connection = _PinnedHTTPSConnection(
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
                        "Accept": "application/pdf, application/xml, text/html, text/plain",
                        "Accept-Encoding": "identity",
                        "Connection": "close",
                        "Host": host,
                        "User-Agent": "A1-Suite-Legal-Source-Acquisition/0.1",
                    },
                )
                response = connection.getresponse()
                headers = tuple(response.getheaders())
                if response.status in REDIRECT_STATUSES:
                    if redirect_count >= MAX_REDIRECTS:
                        raise LegalSourceAcquisitionError("HTTPS redirect limit exceeded")
                    location = _single_header(headers, "location", required=True)
                    assert location is not None
                    next_url = urljoin(current_url, location)
                    validate_url(next_url)
                    redirects.append(next_url)
                    current_url = next_url
                    continue
                if response.status in TRANSIENT_STATUSES:
                    raise TransientLegalSourceAcquisitionError(
                        f"HTTPS acquisition returned transient status {response.status}"
                    )
                if response.status != 200:
                    raise LegalSourceAcquisitionError(
                        f"HTTPS acquisition returned status {response.status}"
                    )
                encoding = _single_header(headers, "content-encoding")
                if encoding not in {None, "", "identity"}:
                    raise LegalSourceAcquisitionError(
                        "compressed transfer encodings are not accepted"
                    )
                length = _single_header(headers, "content-length")
                if length is not None and (not length.isdigit() or int(length) > MAX_SOURCE_BYTES):
                    raise LegalSourceAcquisitionError(
                        "response content length is outside the byte boundary"
                    )
                body = bytearray()
                while True:
                    chunk = response.read(min(64 * 1024, MAX_SOURCE_BYTES + 1 - len(body)))
                    if not chunk:
                        break
                    body.extend(chunk)
                    if len(body) > MAX_SOURCE_BYTES:
                        raise LegalSourceAcquisitionError(
                            "response body exceeds the byte boundary"
                        )
                return FetchResult(
                    status_code=response.status,
                    final_url=current_url,
                    redirects=tuple(redirects),
                    headers=headers,
                    body=bytes(body),
                    peer_certificate_sha256=connection.peer_certificate_sha256,
                )
            except TransientLegalSourceAcquisitionError:
                raise
            except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
                raise TransientLegalSourceAcquisitionError("HTTPS acquisition failed") from exc
            finally:
                connection.close()
        raise LegalSourceAcquisitionError("HTTPS acquisition did not complete")


def _validate_retrieval_url(
    request: dict[str, Any],
    expected: intake_policy.IntakeDecision,
    url: str,
) -> None:
    candidate = dict(request)
    candidate["source_url"] = url
    try:
        decision = intake_policy.evaluate(candidate)
    except intake_policy.IntakePolicyError as exc:
        raise LegalSourceAcquisitionError(
            "retrieval URL is outside the exact intake policy"
        ) from exc
    if (
        decision.source_id != expected.source_id
        or decision.content_class != expected.content_class
        or decision.authority_class != expected.authority_class
        or decision.acquisition_mode != expected.acquisition_mode
    ):
        raise LegalSourceAcquisitionError("retrieval URL changed the intake authority")


def _timestamp(value: dt.datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise LegalSourceAcquisitionError("acquisition clock requires a timezone")
    return (
        value.astimezone(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _fetch_with_retry(
    fetcher: AcquisitionTransport,
    url: str,
    *,
    validate_url: Callable[[str], None],
    sleeper: Callable[[float], None],
) -> tuple[FetchResult, int]:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = fetcher.fetch(url, validate_url=validate_url)
            if result.status_code in TRANSIENT_STATUSES:
                raise TransientLegalSourceAcquisitionError(
                    f"transport returned transient status {result.status_code}"
                )
            return result, attempt
        except TransientLegalSourceAcquisitionError:
            if attempt >= MAX_ATTEMPTS:
                raise
            sleeper(float(2 ** (attempt - 1)))
    raise LegalSourceAcquisitionError("HTTPS acquisition retry loop did not complete")


def _identity(receipt: dict[str, Any]) -> dict[str, Any]:
    return {
        key: receipt[key]
        for key in sorted(RECEIPT_KEYS - {"acquisition_id", "retrieved_at"})
    }


def _result(path: Path, receipt: dict[str, Any]) -> AcquisitionResult:
    return AcquisitionResult(
        path=path,
        acquisition_id=receipt["acquisition_id"],
        source_sha256=receipt["source_sha256"],
        source_bytes=receipt["source_bytes"],
        content_type=receipt["content_type"],
    )


def acquire(
    request_path: Path,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    *,
    transport: AcquisitionTransport | None = None,
    clock: Callable[[], dt.datetime] | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> AcquisitionResult:
    request_path = _request_path(request_path)
    request = _load_json(request_path)
    try:
        decision = intake_policy.evaluate(request)
    except intake_policy.IntakePolicyError as exc:
        raise LegalSourceAcquisitionError("intake request is denied") from exc
    if decision.acquisition_mode != "single_document_https":
        raise LegalSourceAcquisitionError(
            "network acquisition requires single_document_https mode"
        )
    def validate_url(url: str) -> None:
        _validate_retrieval_url(request, decision, url)

    fetcher = transport or BoundedHttpsTransport()
    fetched, attempt_count = _fetch_with_retry(
        fetcher,
        decision.source_url,
        validate_url=validate_url,
        sleeper=sleeper,
    )
    if fetched.status_code != 200:
        raise LegalSourceAcquisitionError("transport did not return an HTTP 200 result")
    validate_url(fetched.final_url)
    for redirect in fetched.redirects:
        validate_url(redirect)
    if not fetched.body or len(fetched.body) > MAX_SOURCE_BYTES:
        raise LegalSourceAcquisitionError("response body size is outside the boundary")
    if not SHA256_RE.fullmatch(fetched.peer_certificate_sha256):
        raise LegalSourceAcquisitionError("peer certificate identity is invalid")
    content_type = _content_type(fetched.headers)
    source_sha256 = _sha256(fetched.body)
    request_bytes = _canonical_json(request)
    request_sha256 = _sha256(request_bytes)
    authorization, policy = intake_policy.load_controls()
    moment = (clock or (lambda: dt.datetime.now(dt.timezone.utc)))()
    receipt = {
        "schema_version": 1,
        "contract_version": CONTRACT_VERSION,
        "acquisition_id": "",
        "status": "owner_authorized_controlled_development",
        "retrieved_at": _timestamp(moment),
        "development_only": True,
        "production_release_enabled": False,
        "runtime_integration_enabled": False,
        "source_body_may_enter_git": False,
        "authorization_id": decision.authorization_id,
        "authorization_sha256": _sha256_file(intake_policy.AUTHORIZATION_PATH),
        "policy_version": decision.policy_version,
        "policy_sha256": _sha256_file(intake_policy.POLICY_PATH),
        "source_id": decision.source_id,
        "content_class": decision.content_class,
        "authority_class": decision.authority_class,
        "requested_url": decision.source_url,
        "final_url": fetched.final_url,
        "redirects": list(fetched.redirects),
        "acquisition_mode": decision.acquisition_mode,
        "intended_uses": list(decision.intended_uses),
        "http_status": fetched.status_code,
        "content_type": content_type,
        "source_file": "source.body",
        "source_sha256": source_sha256,
        "source_bytes": len(fetched.body),
        "request_file": "request.json",
        "request_sha256": request_sha256,
        "selected_headers": _selected_headers(fetched.headers),
        "peer_certificate_sha256": fetched.peer_certificate_sha256,
        "attempt_count": attempt_count,
    }
    if (
        authorization["authorization_id"] != receipt["authorization_id"]
        or policy["policy_version"] != receipt["policy_version"]
    ):
        raise LegalSourceAcquisitionError("loaded control identity drifted")
    receipt["acquisition_id"] = _sha256(_canonical_json(_identity(receipt)))
    destination_root = _protected_output_root(output_root)
    source_root = destination_root / decision.source_id
    _reject_symlink(source_root, "source acquisition root")
    try:
        source_root.mkdir(mode=0o700, exist_ok=True)
        os.chmod(source_root, 0o700)
    except OSError as exc:
        raise LegalSourceAcquisitionError("source acquisition root cannot be protected") from exc
    target = source_root / receipt["acquisition_id"]
    _reject_symlink(target, "acquisition target")
    if target.exists():
        existing = verify_acquisition(target)
        existing_receipt = _load_json(target / "receipt.json")
        if _identity(existing_receipt) != _identity(receipt):
            raise LegalSourceAcquisitionError(
                "existing acquisition identity does not match the fetched source"
            )
        return existing
    stage = Path(tempfile.mkdtemp(prefix=".acquire-", dir=source_root))
    os.chmod(stage, 0o700)
    try:
        receipt_bytes = _canonical_json(receipt)
        _write_protected(stage / "request.json", request_bytes)
        _write_protected(stage / "source.body", fetched.body)
        _write_protected(stage / "receipt.json", receipt_bytes)
        checksums = {
            "receipt.json": _sha256(receipt_bytes),
            "request.json": request_sha256,
            "source.body": source_sha256,
        }
        checksum_bytes = "".join(
            f"{digest}  {name}\n" for name, digest in sorted(checksums.items())
        ).encode("ascii")
        _write_protected(stage / "checksums.sha256", checksum_bytes)
        _verify_acquisition(stage, require_identity_path=False)
        stage.rename(target)
        return verify_acquisition(target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def _parse_checksums(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise LegalSourceAcquisitionError("acquisition checksums cannot be read") from exc
    values: dict[str, str] = {}
    for line in lines:
        match = CHECKSUM_LINE.fullmatch(line)
        if match is None:
            raise LegalSourceAcquisitionError("acquisition checksum line is invalid")
        digest, relative = match.groups()
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts or relative in values:
            raise LegalSourceAcquisitionError(
                "acquisition checksum path is invalid or duplicated"
            )
        values[relative] = digest
    if set(values) != REQUIRED_FILES - {"checksums.sha256"}:
        raise LegalSourceAcquisitionError("acquisition checksum inventory is incomplete")
    return values


def _verify_modes(path: Path) -> None:
    for item in [path, *path.rglob("*")]:
        if item.is_symlink():
            raise LegalSourceAcquisitionError("acquisition cannot contain symbolic links")
        mode = item.stat().st_mode
        if item.is_dir():
            if mode & 0o077:
                raise LegalSourceAcquisitionError(
                    "acquisition directories must be owner-only"
                )
        elif not stat.S_ISREG(mode) or mode & 0o077:
            raise LegalSourceAcquisitionError(
                "acquisition files must be regular and owner-only"
            )


def _verify_timestamp(value: Any) -> None:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise LegalSourceAcquisitionError("receipt timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LegalSourceAcquisitionError("receipt timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != dt.timedelta(0):
        raise LegalSourceAcquisitionError("receipt timestamp must use UTC")


def _verify_acquisition(
    path: Path, *, require_identity_path: bool
) -> AcquisitionResult:
    _reject_symlink(path, "acquisition")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise LegalSourceAcquisitionError("acquisition does not exist") from exc
    if not resolved.is_dir():
        raise LegalSourceAcquisitionError("acquisition must be a directory")
    _verify_modes(resolved)
    files = {
        item.relative_to(resolved).as_posix()
        for item in resolved.rglob("*")
        if item.is_file()
    }
    if files != REQUIRED_FILES:
        raise LegalSourceAcquisitionError("acquisition file inventory is invalid")
    checksums = _parse_checksums(resolved / "checksums.sha256")
    for relative, digest in checksums.items():
        if _sha256_file(resolved / relative) != digest:
            raise LegalSourceAcquisitionError(
                f"acquisition checksum mismatch: {relative}"
            )
    receipt = _load_json(resolved / "receipt.json")
    if set(receipt) != RECEIPT_KEYS or receipt.get("schema_version") != 1:
        raise LegalSourceAcquisitionError("receipt has an invalid exact schema")
    if (
        receipt.get("contract_version") != CONTRACT_VERSION
        or receipt.get("status") != "owner_authorized_controlled_development"
        or receipt.get("development_only") is not True
        or receipt.get("production_release_enabled") is not False
        or receipt.get("runtime_integration_enabled") is not False
        or receipt.get("source_body_may_enter_git") is not False
        or receipt.get("acquisition_mode") != "single_document_https"
        or receipt.get("http_status") != 200
        or receipt.get("source_file") != "source.body"
        or receipt.get("request_file") != "request.json"
        or not isinstance(receipt.get("attempt_count"), int)
        or not 1 <= receipt["attempt_count"] <= MAX_ATTEMPTS
    ):
        raise LegalSourceAcquisitionError("receipt scope or acquisition mode drifted")
    _verify_timestamp(receipt.get("retrieved_at"))
    if (
        not SHA256_RE.fullmatch(str(receipt.get("acquisition_id", "")))
        or not SHA256_RE.fullmatch(str(receipt.get("source_sha256", "")))
        or not SHA256_RE.fullmatch(str(receipt.get("request_sha256", "")))
        or not SHA256_RE.fullmatch(
            str(receipt.get("peer_certificate_sha256", ""))
        )
        or not SHA256_RE.fullmatch(str(receipt.get("authorization_sha256", "")))
        or not SHA256_RE.fullmatch(str(receipt.get("policy_sha256", "")))
    ):
        raise LegalSourceAcquisitionError("receipt contains an invalid hash identity")
    if require_identity_path and (
        resolved.name != receipt["acquisition_id"]
        or resolved.parent.name != receipt.get("source_id")
    ):
        raise LegalSourceAcquisitionError("acquisition path does not match its identity")
    if _sha256(_canonical_json(_identity(receipt))) != receipt["acquisition_id"]:
        raise LegalSourceAcquisitionError("acquisition identity does not match its receipt")
    request_bytes = (resolved / "request.json").read_bytes()
    request = _load_json(resolved / "request.json")
    if (
        request_bytes != _canonical_json(request)
        or _sha256(request_bytes) != receipt["request_sha256"]
    ):
        raise LegalSourceAcquisitionError("stored request is not canonical or hash-identical")
    try:
        decision = intake_policy.evaluate(request)
    except intake_policy.IntakePolicyError as exc:
        raise LegalSourceAcquisitionError(
            "stored request is no longer allowed by the exact policy"
        ) from exc
    redirects = receipt.get("redirects")
    if (
        not isinstance(redirects, list)
        or len(redirects) > MAX_REDIRECTS
        or any(not isinstance(item, str) for item in redirects)
        or (redirects and redirects[-1] != receipt.get("final_url"))
        or (
            not redirects
            and receipt.get("final_url") != receipt.get("requested_url")
        )
    ):
        raise LegalSourceAcquisitionError("stored redirect lineage is invalid")
    for url in [
        receipt.get("requested_url"),
        *redirects,
        receipt.get("final_url"),
    ]:
        if not isinstance(url, str):
            raise LegalSourceAcquisitionError("receipt URL lineage is invalid")
        _validate_retrieval_url(request, decision, url)
    if (
        decision.source_id != receipt.get("source_id")
        or decision.content_class != receipt.get("content_class")
        or decision.authority_class != receipt.get("authority_class")
        or decision.source_url != receipt.get("requested_url")
        or decision.authorization_id != receipt.get("authorization_id")
        or decision.policy_version != receipt.get("policy_version")
        or list(decision.intended_uses) != receipt.get("intended_uses")
    ):
        raise LegalSourceAcquisitionError("receipt does not match the intake decision")
    if (
        receipt["authorization_sha256"]
        != _sha256_file(intake_policy.AUTHORIZATION_PATH)
        or receipt["policy_sha256"] != _sha256_file(intake_policy.POLICY_PATH)
    ):
        raise LegalSourceAcquisitionError("receipt control hashes drifted")
    source = resolved / "source.body"
    if (
        not isinstance(receipt.get("source_bytes"), int)
        or receipt["source_bytes"] <= 0
        or receipt["source_bytes"] > MAX_SOURCE_BYTES
        or source.stat().st_size != receipt["source_bytes"]
        or _sha256_file(source) != receipt["source_sha256"]
    ):
        raise LegalSourceAcquisitionError("stored source body identity is invalid")
    if receipt.get("content_type") not in ALLOWED_CONTENT_TYPES:
        raise LegalSourceAcquisitionError("stored content type is not allowed")
    selected_headers = receipt.get("selected_headers")
    if not isinstance(selected_headers, dict) or not set(selected_headers).issubset(
        SELECTED_RESPONSE_HEADERS
    ):
        raise LegalSourceAcquisitionError("stored response headers are not minimized")
    for name, value in selected_headers.items():
        if _safe_header_value(value, name) != value:
            raise LegalSourceAcquisitionError("stored response header is not canonical")
    return _result(resolved, receipt)


def verify_acquisition(path: Path) -> AcquisitionResult:
    return _verify_acquisition(path, require_identity_path=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--request", type=Path, help="exact C1D intake request JSON")
    mode.add_argument("--verify", type=Path, help="protected acquisition directory")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help="ignored owner-only storage root",
    )
    arguments = parser.parse_args()
    try:
        if arguments.verify is not None:
            result = verify_acquisition(arguments.verify)
        else:
            assert arguments.request is not None
            result = acquire(arguments.request, arguments.output_root)
        print(json.dumps(asdict(result), default=str, ensure_ascii=True, sort_keys=True))
        return 0
    except (
        LegalSourceAcquisitionError,
        OSError,
        ValueError,
        TypeError,
    ) as exc:
        print(f"[legal-source-acquisition] DENY {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

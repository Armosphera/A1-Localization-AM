#!/usr/bin/env python3
"""Extract one exact ARLIS act through a source-bound structural profile."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import acquire_legal_source as acquisition  # noqa: E402

CONTRACT_VERSION = "0.2.0-dev"
EXTRACTOR_VERSION = "0.2.0"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_extractions" / "profiled"
MAX_HTML_BYTES = acquisition.MAX_SOURCE_BYTES
MIN_TEXT_BYTES = 10 * 1024
MAX_TEXT_BYTES = 20 * 1024 * 1024
TARGET_ID = "act_body"
STOP_ID = "act_sidebar"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,127}\Z")
SOURCE_URL_RE = re.compile(r"https://www\.arlis\.am/hy/acts/[0-9]+\Z")
ARTICLE_LINE_RE = re.compile(r"(?:⚖)?Հոդված\s+([0-9]+(?:[.․][0-9]+){0,2})[.․]\Z")
CHECKSUM_LINE_RE = re.compile(r"([0-9a-f]{64})  (extracted\.txt|profile\.json|receipt\.json)\Z")
BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "blockquote",
        "br",
        "caption",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "p",
        "section",
        "table",
        "td",
        "th",
        "tr",
    }
)
SKIP_TAGS = frozenset({"noscript", "script", "style", "template"})
VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
PROFILE_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "profile_id",
        "source_id",
        "source_url",
        "acquisition_id",
        "source_sha256",
        "title",
        "act_number",
        "required_markers",
        "target_element_id",
        "stop_element_id",
        "text_sha256",
        "text_bytes",
        "line_count",
        "article_ids",
        "article_ids_sha256",
    }
)
RECEIPT_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "extractor_version",
        "extraction_id",
        "status",
        "performed_at",
        "development_only",
        "production_release_enabled",
        "runtime_integration_enabled",
        "source_body_may_enter_git",
        "acquisition_id",
        "source_id",
        "source_url",
        "source_sha256",
        "source_bytes",
        "source_content_type",
        "method",
        "profile_file",
        "profile_sha256",
        "target_element_id",
        "stop_element_id",
        "target_element_count",
        "stop_element_count",
        "target_depth_at_stop",
        "text_file",
        "text_sha256",
        "text_bytes",
        "line_count",
        "article_ids",
        "article_ids_sha256",
        "review_status",
        "reviewed_by",
    }
)
REQUIRED_FILES = frozenset({"checksums.sha256", "extracted.txt", "profile.json", "receipt.json"})


class ProfiledArlisExtractionError(RuntimeError):
    """An acquisition, profile, extraction, or verification contract failed."""


@dataclass(frozen=True)
class ParseResult:
    text: bytes
    line_count: int
    article_ids: tuple[str, ...]
    target_count: int
    stop_count: int
    target_depth_at_stop: int


@dataclass(frozen=True)
class ExtractionResult:
    path: Path
    extraction_id: str
    text_sha256: str
    text_bytes: int
    line_count: int
    article_count: int


class _BoundedActParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.target_count = 0
        self.stop_count = 0
        self.target_depth_at_stop = -1
        self._target_depth = 0
        self._skip_depth = 0
        self._boundary_closed = False
        self._stop_after_target = False
        self._parts: list[str] = []

    @property
    def text(self) -> str:
        return "".join(self._parts)

    def _identifier(self, attrs: list[tuple[str, str | None]]) -> str | None:
        return dict(attrs).get("id")

    def _boundary(self, identifier: str | None) -> bool:
        if identifier == STOP_ID:
            self.stop_count += 1
            if self.target_count == 1 and not self._boundary_closed:
                self._stop_after_target = True
                self.target_depth_at_stop = self._target_depth
            self._boundary_closed = True
            self._target_depth = 0
            self._skip_depth = 0
            self._parts.append("\n")
            return True
        return self._boundary_closed

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        identifier = self._identifier(attrs)
        if identifier == TARGET_ID:
            self.target_count += 1
            if self.target_count == 1 and not self._boundary_closed:
                self._target_depth = 1
                self._parts.append("\n")
                return
        if self._boundary(identifier):
            return
        if self._target_depth == 0:
            return
        if tag in VOID_TAGS:
            if not self._skip_depth and tag in BLOCK_TAGS:
                self._parts.append("\n")
            return
        self._target_depth += 1
        if self._skip_depth:
            self._skip_depth += 1
            return
        if tag in SKIP_TAGS:
            self._skip_depth = 1
            return
        if tag in BLOCK_TAGS:
            self._parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        identifier = self._identifier(attrs)
        if identifier == TARGET_ID:
            self.target_count += 1
        if self._boundary(identifier):
            return
        if self._target_depth and not self._skip_depth and tag in BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._boundary_closed or self._target_depth == 0:
            return
        if self._skip_depth:
            self._skip_depth -= 1
        elif tag in BLOCK_TAGS:
            self._parts.append("\n")
        self._target_depth -= 1
        if self._target_depth == 0:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._boundary_closed and self._target_depth and not self._skip_depth:
            self._parts.append(data)


def _canonical_json(value: Any) -> bytes:
    try:
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ProfiledArlisExtractionError("value is not canonically serializable") from exc


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProfiledArlisExtractionError(f"JSON contains duplicate key: {key}")
        result[key] = value
    return result


def _load_json_bytes(payload: bytes, *, label: str, maximum: int = 1024 * 1024) -> dict[str, Any]:
    if not payload or len(payload) > maximum:
        raise ProfiledArlisExtractionError(f"{label} size is invalid")
    try:
        value = json.loads(payload, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ProfiledArlisExtractionError(f"{label} is invalid JSON") from exc
    if not isinstance(value, dict):
        raise ProfiledArlisExtractionError(f"{label} must be one JSON object")
    return value


def _load_json(path: Path, *, label: str, canonical: bool = False) -> tuple[dict[str, Any], bytes]:
    try:
        info = os.lstat(path)
        payload = path.read_bytes()
    except OSError as exc:
        raise ProfiledArlisExtractionError(f"{label} cannot be read") from exc
    if path.is_symlink() or not stat.S_ISREG(info.st_mode) or len(payload) != info.st_size:
        raise ProfiledArlisExtractionError(f"{label} must be one stable regular file")
    value = _load_json_bytes(payload, label=label)
    if canonical and payload != _canonical_json(value):
        raise ProfiledArlisExtractionError(f"{label} is not canonical JSON")
    return value, payload


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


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


def _protected_output_root(path: Path) -> Path:
    candidate = path.expanduser()
    if candidate.is_symlink():
        raise ProfiledArlisExtractionError("output root cannot be a symbolic link")
    resolved = candidate.resolve(strict=False)
    repository = ROOT.resolve()
    private = (ROOT / "private").resolve()
    if _inside(resolved, repository) and not _inside(resolved, private):
        raise ProfiledArlisExtractionError("external legal text must stay outside Git or below private/")
    try:
        if resolved.exists():
            if not resolved.is_dir() or resolved.stat().st_mode & 0o077:
                raise ProfiledArlisExtractionError("output root must be an owner-only directory")
        else:
            resolved.mkdir(parents=True, mode=0o700)
        os.chmod(resolved, 0o700)
    except OSError as exc:
        raise ProfiledArlisExtractionError("output root cannot be protected") from exc
    return resolved


def _write_protected(path: Path, payload: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(path.parent, 0o700)
        with path.open("xb") as handle:
            handle.write(payload)
        os.chmod(path, 0o600)
    except OSError as exc:
        raise ProfiledArlisExtractionError(f"could not write {path.name}") from exc


def _timestamp(moment: dt.datetime) -> str:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ProfiledArlisExtractionError("extraction clock requires a timezone")
    return moment.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _article_key(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split("."))


def _normalize_visible_text(value: str) -> tuple[bytes, tuple[str, ...], int]:
    value = unicodedata.normalize("NFC", value.replace("\xa0", " "))
    lines: list[str] = []
    for raw_line in value.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if line and (not lines or line != lines[-1]):
            lines.append(line)
    if not lines:
        raise ProfiledArlisExtractionError("ARLIS act body is empty after normalization")
    text = ("\n\n".join(lines) + "\n").encode("utf-8")
    if len(text) < MIN_TEXT_BYTES or len(text) > MAX_TEXT_BYTES:
        raise ProfiledArlisExtractionError("extracted text size is outside the byte boundary")
    article_ids: list[str] = []
    for line in lines:
        match = ARTICLE_LINE_RE.fullmatch(line)
        if match is not None:
            article_ids.append(match.group(1).replace("․", "."))
    if not article_ids or len(set(article_ids)) != len(article_ids):
        raise ProfiledArlisExtractionError("article identities are empty or duplicated")
    if any(_article_key(left) >= _article_key(right) for left, right in zip(article_ids, article_ids[1:], strict=False)):
        raise ProfiledArlisExtractionError("article identities are not strictly increasing")
    return text, tuple(article_ids), len(lines)


def parse_html(payload: bytes) -> ParseResult:
    if not payload or len(payload) > MAX_HTML_BYTES:
        raise ProfiledArlisExtractionError("ARLIS HTML size is outside the boundary")
    try:
        html = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProfiledArlisExtractionError("ARLIS HTML must be strict UTF-8") from exc
    parser = _BoundedActParser()
    try:
        parser.feed(html)
        parser.close()
    except (AssertionError, ValueError) as exc:
        raise ProfiledArlisExtractionError("ARLIS HTML parsing failed") from exc
    if parser.target_count != 1 or parser.stop_count != 1 or not parser._stop_after_target:
        raise ProfiledArlisExtractionError("ARLIS HTML requires one act body followed by one sidebar boundary")
    text, article_ids, line_count = _normalize_visible_text(parser.text)
    return ParseResult(
        text=text,
        line_count=line_count,
        article_ids=article_ids,
        target_count=parser.target_count,
        stop_count=parser.stop_count,
        target_depth_at_stop=parser.target_depth_at_stop,
    )


def _validate_profile(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != PROFILE_KEYS:
        raise ProfiledArlisExtractionError("extraction profile has an invalid exact schema")
    if value.get("schema_version") != 1 or value.get("contract_version") != CONTRACT_VERSION:
        raise ProfiledArlisExtractionError("extraction profile version is unsupported")
    if not isinstance(value.get("profile_id"), str) or SAFE_ID_RE.fullmatch(value["profile_id"]) is None:
        raise ProfiledArlisExtractionError("extraction profile identity is invalid")
    if (
        value.get("source_id") != "arlis_am"
        or not isinstance(value.get("source_url"), str)
        or SOURCE_URL_RE.fullmatch(value["source_url"]) is None
        or not isinstance(value.get("acquisition_id"), str)
        or SHA256_RE.fullmatch(value["acquisition_id"]) is None
        or not isinstance(value.get("source_sha256"), str)
        or SHA256_RE.fullmatch(value["source_sha256"]) is None
    ):
        raise ProfiledArlisExtractionError("extraction profile source identity is invalid")
    for field in ("title", "act_number"):
        item = value.get(field)
        if not isinstance(item, str) or not item.strip() or len(item) > 500:
            raise ProfiledArlisExtractionError(f"extraction profile {field} is invalid")
    markers = value.get("required_markers")
    if (
        not isinstance(markers, list)
        or not 2 <= len(markers) <= 16
        or len(set(markers)) != len(markers)
        or not all(isinstance(item, str) and item.strip() and len(item) <= 500 for item in markers)
    ):
        raise ProfiledArlisExtractionError("extraction profile markers are invalid")
    if value.get("target_element_id") != TARGET_ID or value.get("stop_element_id") != STOP_ID:
        raise ProfiledArlisExtractionError("extraction profile boundaries are invalid")
    if (
        not isinstance(value.get("text_sha256"), str)
        or SHA256_RE.fullmatch(value["text_sha256"]) is None
        or not isinstance(value.get("text_bytes"), int)
        or not MIN_TEXT_BYTES <= value["text_bytes"] <= MAX_TEXT_BYTES
        or not isinstance(value.get("line_count"), int)
        or value["line_count"] <= 0
    ):
        raise ProfiledArlisExtractionError("extraction profile text identity is invalid")
    article_ids = value.get("article_ids")
    if (
        not isinstance(article_ids, list)
        or not article_ids
        or len(set(article_ids)) != len(article_ids)
        or not all(isinstance(item, str) and ARTICLE_LINE_RE.fullmatch(f"Հոդված {item}.") for item in article_ids)
        or any(_article_key(left) >= _article_key(right) for left, right in zip(article_ids, article_ids[1:], strict=False))
    ):
        raise ProfiledArlisExtractionError("extraction profile article identities are invalid")
    expected_article_hash = _sha256(_canonical_json(article_ids))
    if value.get("article_ids_sha256") != expected_article_hash:
        raise ProfiledArlisExtractionError("extraction profile article identity hash differs")
    return value


def _verified_acquisition(path: Path) -> tuple[acquisition.AcquisitionResult, dict[str, Any], bytes]:
    try:
        acquired = acquisition.verify_acquisition(path)
    except acquisition.LegalSourceAcquisitionError as exc:
        raise ProfiledArlisExtractionError("source acquisition verification failed") from exc
    receipt, _payload = _load_json(acquired.path / "receipt.json", label="acquisition receipt")
    if (
        receipt.get("source_id") != "arlis_am"
        or receipt.get("content_class") != "official_legal_act_text"
        or receipt.get("content_type") != "text/html"
        or receipt.get("development_only") is not True
        or receipt.get("production_release_enabled") is not False
    ):
        raise ProfiledArlisExtractionError("acquisition is not an ARLIS development HTML act")
    try:
        source = (acquired.path / "source.body").read_bytes()
    except OSError as exc:
        raise ProfiledArlisExtractionError("verified source body cannot be read") from exc
    if len(source) != acquired.source_bytes or _sha256(source) != acquired.source_sha256:
        raise ProfiledArlisExtractionError("source changed after acquisition verification")
    return acquired, receipt, source


def create_profile(
    acquisition_path: Path,
    output: Path,
    *,
    profile_id: str,
    title: str,
    act_number: str,
    required_markers: list[str],
    required_article_ids: list[str],
) -> dict[str, Any]:
    acquired, receipt, source = _verified_acquisition(acquisition_path)
    parsed = parse_html(source)
    decoded = parsed.text.decode("utf-8")
    markers = list(dict.fromkeys([title, act_number, *required_markers]))
    if any(marker not in decoded for marker in markers):
        raise ProfiledArlisExtractionError("a required profile marker is absent from the exact act body")
    if not required_article_ids or not set(required_article_ids) <= set(parsed.article_ids):
        raise ProfiledArlisExtractionError("required profile articles are absent from the exact act body")
    value = _validate_profile(
        {
            "schema_version": 1,
            "contract_version": CONTRACT_VERSION,
            "profile_id": profile_id,
            "source_id": "arlis_am",
            "source_url": receipt["requested_url"],
            "acquisition_id": acquired.acquisition_id,
            "source_sha256": acquired.source_sha256,
            "title": unicodedata.normalize("NFC", title.strip()),
            "act_number": unicodedata.normalize("NFC", act_number.strip()),
            "required_markers": markers,
            "target_element_id": TARGET_ID,
            "stop_element_id": STOP_ID,
            "text_sha256": _sha256(parsed.text),
            "text_bytes": len(parsed.text),
            "line_count": parsed.line_count,
            "article_ids": list(parsed.article_ids),
            "article_ids_sha256": _sha256(_canonical_json(list(parsed.article_ids))),
        }
    )
    payload = _canonical_json(value)
    target = output.expanduser().absolute()
    if target.is_symlink():
        raise ProfiledArlisExtractionError("profile output cannot be a symbolic link")
    root = _protected_output_root(target.parent)
    target = root / target.name
    if target.exists():
        existing, existing_payload = _load_json(target, label="existing profile", canonical=True)
        if existing != value or existing_payload != payload:
            raise ProfiledArlisExtractionError("existing profile differs from the exact source")
        return existing
    _write_protected(target, payload)
    return value


def _receipt_identity(receipt: dict[str, Any]) -> dict[str, Any]:
    return {key: receipt[key] for key in sorted(RECEIPT_KEYS - {"extraction_id", "performed_at"})}


def _result(path: Path, receipt: dict[str, Any]) -> ExtractionResult:
    return ExtractionResult(
        path=path,
        extraction_id=receipt["extraction_id"],
        text_sha256=receipt["text_sha256"],
        text_bytes=receipt["text_bytes"],
        line_count=receipt["line_count"],
        article_count=len(receipt["article_ids"]),
    )


def extract(
    acquisition_path: Path,
    profile_path: Path,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    *,
    clock: Any | None = None,
) -> ExtractionResult:
    acquired, acquisition_receipt, source = _verified_acquisition(acquisition_path)
    profile, profile_payload = _load_json(profile_path, label="extraction profile", canonical=True)
    profile = _validate_profile(profile)
    if (
        profile["source_url"] != acquisition_receipt["requested_url"]
        or profile["acquisition_id"] != acquired.acquisition_id
        or profile["source_sha256"] != acquired.source_sha256
    ):
        raise ProfiledArlisExtractionError("extraction profile does not bind the verified acquisition")
    parsed = parse_html(source)
    decoded = parsed.text.decode("utf-8")
    if (
        _sha256(parsed.text) != profile["text_sha256"]
        or len(parsed.text) != profile["text_bytes"]
        or parsed.line_count != profile["line_count"]
        or list(parsed.article_ids) != profile["article_ids"]
        or any(marker not in decoded for marker in profile["required_markers"])
    ):
        raise ProfiledArlisExtractionError("exact ARLIS content differs from the extraction profile")
    moment = (clock or (lambda: dt.datetime.now(dt.timezone.utc)))()
    receipt = {
        "schema_version": 1,
        "contract_version": CONTRACT_VERSION,
        "extractor_version": EXTRACTOR_VERSION,
        "extraction_id": "",
        "status": "machine_extracted_unreviewed",
        "performed_at": _timestamp(moment),
        "development_only": True,
        "production_release_enabled": False,
        "runtime_integration_enabled": False,
        "source_body_may_enter_git": False,
        "acquisition_id": acquired.acquisition_id,
        "source_id": "arlis_am",
        "source_url": acquisition_receipt["requested_url"],
        "source_sha256": acquired.source_sha256,
        "source_bytes": acquired.source_bytes,
        "source_content_type": acquired.content_type,
        "method": "arlis_unique_act_body_to_sidebar_parser_v1",
        "profile_file": "profile.json",
        "profile_sha256": _sha256(profile_payload),
        "target_element_id": TARGET_ID,
        "stop_element_id": STOP_ID,
        "target_element_count": parsed.target_count,
        "stop_element_count": parsed.stop_count,
        "target_depth_at_stop": parsed.target_depth_at_stop,
        "text_file": "extracted.txt",
        "text_sha256": _sha256(parsed.text),
        "text_bytes": len(parsed.text),
        "line_count": parsed.line_count,
        "article_ids": list(parsed.article_ids),
        "article_ids_sha256": _sha256(_canonical_json(list(parsed.article_ids))),
        "review_status": "machine_extracted_unreviewed",
        "reviewed_by": "A1 Suite deterministic profiled extractor",
    }
    receipt["extraction_id"] = _sha256(_canonical_json(_receipt_identity(receipt)))
    destination = _protected_output_root(output_root)
    target = destination / receipt["extraction_id"]
    if target.is_symlink():
        raise ProfiledArlisExtractionError("extraction target cannot be a symbolic link")
    if target.exists():
        existing = verify_extraction(target)
        existing_receipt, _payload = _load_json(target / "receipt.json", label="existing receipt", canonical=True)
        if _receipt_identity(existing_receipt) != _receipt_identity(receipt):
            raise ProfiledArlisExtractionError("existing extraction identity does not match")
        return existing
    stage = Path(tempfile.mkdtemp(prefix=".extract-", dir=destination))
    os.chmod(stage, 0o700)
    try:
        receipt_payload = _canonical_json(receipt)
        _write_protected(stage / "extracted.txt", parsed.text)
        _write_protected(stage / "profile.json", profile_payload)
        _write_protected(stage / "receipt.json", receipt_payload)
        checksums = {
            "extracted.txt": receipt["text_sha256"],
            "profile.json": receipt["profile_sha256"],
            "receipt.json": _sha256(receipt_payload),
        }
        _write_protected(
            stage / "checksums.sha256",
            "".join(f"{digest}  {name}\n" for name, digest in sorted(checksums.items())).encode("ascii"),
        )
        _verify_extraction(stage, require_identity_path=False)
        stage.rename(target)
        return verify_extraction(target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def _verify_modes(path: Path) -> None:
    for item in [path, *path.rglob("*")]:
        if item.is_symlink():
            raise ProfiledArlisExtractionError("extraction cannot contain symbolic links")
        mode = item.stat().st_mode
        if item.is_dir():
            if mode & 0o077:
                raise ProfiledArlisExtractionError("extraction directories must be owner-only")
        elif not stat.S_ISREG(mode) or mode & 0o077:
            raise ProfiledArlisExtractionError("extraction files must be regular and owner-only")


def _verify_timestamp(value: Any) -> None:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProfiledArlisExtractionError("extraction timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProfiledArlisExtractionError("extraction timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != dt.timedelta(0):
        raise ProfiledArlisExtractionError("extraction timestamp must use UTC")


def _verify_extraction(path: Path, *, require_identity_path: bool) -> ExtractionResult:
    if path.is_symlink():
        raise ProfiledArlisExtractionError("extraction cannot be a symbolic link")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise ProfiledArlisExtractionError("extraction does not exist") from exc
    if not resolved.is_dir():
        raise ProfiledArlisExtractionError("extraction must be a directory")
    _verify_modes(resolved)
    files = {item.relative_to(resolved).as_posix() for item in resolved.rglob("*") if item.is_file()}
    if files != REQUIRED_FILES:
        raise ProfiledArlisExtractionError("extraction file inventory is invalid")
    profile, profile_payload = _load_json(resolved / "profile.json", label="stored profile", canonical=True)
    profile = _validate_profile(profile)
    receipt, receipt_payload = _load_json(resolved / "receipt.json", label="extraction receipt", canonical=True)
    if not isinstance(receipt, dict) or set(receipt) != RECEIPT_KEYS or receipt.get("schema_version") != 1:
        raise ProfiledArlisExtractionError("extraction receipt has an invalid exact schema")
    if (
        receipt.get("contract_version") != CONTRACT_VERSION
        or receipt.get("extractor_version") != EXTRACTOR_VERSION
        or receipt.get("status") != "machine_extracted_unreviewed"
        or receipt.get("development_only") is not True
        or receipt.get("production_release_enabled") is not False
        or receipt.get("runtime_integration_enabled") is not False
        or receipt.get("source_body_may_enter_git") is not False
        or receipt.get("source_id") != "arlis_am"
        or receipt.get("source_content_type") != "text/html"
        or receipt.get("method") != "arlis_unique_act_body_to_sidebar_parser_v1"
        or receipt.get("profile_file") != "profile.json"
        or receipt.get("profile_sha256") != _sha256(profile_payload)
        or receipt.get("target_element_id") != TARGET_ID
        or receipt.get("stop_element_id") != STOP_ID
        or receipt.get("target_element_count") != 1
        or receipt.get("stop_element_count") != 1
        or not isinstance(receipt.get("target_depth_at_stop"), int)
        or receipt["target_depth_at_stop"] < 0
        or receipt.get("text_file") != "extracted.txt"
        or receipt.get("review_status") != "machine_extracted_unreviewed"
        or receipt.get("reviewed_by") != "A1 Suite deterministic profiled extractor"
    ):
        raise ProfiledArlisExtractionError("extraction receipt scope drifted")
    _verify_timestamp(receipt.get("performed_at"))
    for key in ("extraction_id", "acquisition_id", "source_sha256", "profile_sha256", "text_sha256", "article_ids_sha256"):
        if not isinstance(receipt.get(key), str) or SHA256_RE.fullmatch(receipt[key]) is None:
            raise ProfiledArlisExtractionError(f"extraction receipt has invalid {key}")
    if (
        not isinstance(receipt.get("source_url"), str)
        or SOURCE_URL_RE.fullmatch(receipt["source_url"]) is None
        or not isinstance(receipt.get("source_bytes"), int)
        or receipt["source_bytes"] <= 0
        or receipt.get("source_url") != profile["source_url"]
        or receipt.get("acquisition_id") != profile["acquisition_id"]
        or receipt.get("source_sha256") != profile["source_sha256"]
    ):
        raise ProfiledArlisExtractionError("extraction source identity is invalid")
    if require_identity_path and resolved.name != receipt["extraction_id"]:
        raise ProfiledArlisExtractionError("extraction path does not match its identity")
    if _sha256(_canonical_json(_receipt_identity(receipt))) != receipt["extraction_id"]:
        raise ProfiledArlisExtractionError("extraction identity does not match its receipt")
    try:
        text = (resolved / "extracted.txt").read_bytes()
        decoded = text.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise ProfiledArlisExtractionError("extracted text must be readable strict UTF-8") from exc
    normalized, article_ids, line_count = _normalize_visible_text(decoded)
    if (
        text != normalized
        or _sha256(text) != receipt["text_sha256"]
        or receipt["text_sha256"] != profile["text_sha256"]
        or len(text) != receipt.get("text_bytes")
        or len(text) != profile["text_bytes"]
        or line_count != receipt.get("line_count")
        or line_count != profile["line_count"]
        or list(article_ids) != receipt.get("article_ids")
        or list(article_ids) != profile["article_ids"]
        or receipt["article_ids_sha256"] != profile["article_ids_sha256"]
        or any(marker not in decoded for marker in profile["required_markers"])
    ):
        raise ProfiledArlisExtractionError("extracted text identity is invalid")
    try:
        lines = (resolved / "checksums.sha256").read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ProfiledArlisExtractionError("extraction checksums cannot be read") from exc
    observed: dict[str, str] = {}
    for line in lines:
        match = CHECKSUM_LINE_RE.fullmatch(line)
        if match is None or match.group(2) in observed:
            raise ProfiledArlisExtractionError("extraction checksum line is invalid or duplicated")
        observed[match.group(2)] = match.group(1)
    expected = {
        "extracted.txt": receipt["text_sha256"],
        "profile.json": receipt["profile_sha256"],
        "receipt.json": _sha256(receipt_payload),
    }
    if observed != expected:
        raise ProfiledArlisExtractionError("extraction checksum inventory is invalid")
    return _result(resolved, receipt)


def verify_extraction(path: Path) -> ExtractionResult:
    return _verify_extraction(path, require_identity_path=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    profile_parser = commands.add_parser("profile")
    profile_parser.add_argument("--acquisition", type=Path, required=True)
    profile_parser.add_argument("--profile-id", required=True)
    profile_parser.add_argument("--title", required=True)
    profile_parser.add_argument("--act-number", required=True)
    profile_parser.add_argument("--required-marker", action="append", default=[])
    profile_parser.add_argument("--required-article-id", action="append", required=True)
    profile_parser.add_argument("--output", type=Path, required=True)
    extract_parser = commands.add_parser("extract")
    extract_parser.add_argument("--acquisition", type=Path, required=True)
    extract_parser.add_argument("--profile", type=Path, required=True)
    extract_parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--path", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "profile":
            value = create_profile(
                args.acquisition,
                args.output,
                profile_id=args.profile_id,
                title=args.title,
                act_number=args.act_number,
                required_markers=args.required_marker,
                required_article_ids=args.required_article_id,
            )
            result = {
                "article_count": len(value["article_ids"]),
                "article_ids_sha256": value["article_ids_sha256"],
                "profile_id": value["profile_id"],
                "profile_sha256": _sha256(_canonical_json(value)),
                "source_sha256": value["source_sha256"],
                "status": "PASS_EXACT_ARLIS_EXTRACTION_PROFILE",
                "text_sha256": value["text_sha256"],
            }
        elif args.command == "extract":
            result = asdict(extract(args.acquisition, args.profile, args.output_root))
        else:
            result = asdict(verify_extraction(args.path))
        print(json.dumps(result, default=str, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ProfiledArlisExtractionError, ValueError, TypeError) as exc:
        print(f"[arlis-profiled-extraction] DENY {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

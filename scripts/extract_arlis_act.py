#!/usr/bin/env python3
"""Extract the official act body from one verified ARLIS HTML acquisition."""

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
from collections.abc import Callable
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import acquire_legal_source as acquisition  # noqa: E402

CONTRACT_VERSION = "0.1.0-dev"
EXTRACTOR_VERSION = "0.1.0"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_extractions"
MAX_HTML_BYTES = acquisition.MAX_SOURCE_BYTES
MIN_TEXT_BYTES = 10 * 1024
MAX_TEXT_BYTES = 5 * 1024 * 1024
TARGET_ID = "act_body"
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
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CHECKSUM_LINE = re.compile(r"^([0-9a-f]{64})  (extracted\.txt|receipt\.json)$")
ARTICLE_LINE = re.compile(r"^Հոդված ([0-9]+)\.$")
REQUIRED_MARKERS = (
    "ՀԱՅԱՍՏԱՆԻ ՀԱՆՐԱՊԵՏՈՒԹՅԱՆ",
    "ՀԱՇՎԱՊԱՀԱԿԱՆ ՀԱՇՎԱՌՄԱՆ ՄԱՍԻՆ",
    "ՀՕ-282-Ն",
    "ՀՕ-186-Ն",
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
        "target_element_id",
        "target_element_count",
        "text_file",
        "text_sha256",
        "text_bytes",
        "line_count",
        "article_numbers",
        "review_status",
        "reviewed_by",
    }
)
REQUIRED_FILES = frozenset({"checksums.sha256", "extracted.txt", "receipt.json"})


class ArlisExtractionError(RuntimeError):
    """The ARLIS acquisition or deterministic extraction is invalid."""


@dataclass(frozen=True)
class ExtractionResult:
    path: Path
    extraction_id: str
    text_sha256: str
    text_bytes: int
    line_count: int
    article_count: int


class _ActBodyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.target_count = 0
        self._target_depth = 0
        self._skip_depth = 0
        self._parts: list[str] = []

    @property
    def text(self) -> str:
        return "".join(self._parts)

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        attributes = dict(attrs)
        if attributes.get("id") == TARGET_ID:
            self.target_count += 1
            if self._target_depth == 0:
                self._target_depth = 1
                self._parts.append("\n")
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

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if dict(attrs).get("id") == TARGET_ID:
            self.target_count += 1
        if self._target_depth and not self._skip_depth and tag in BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._target_depth == 0:
            return
        if self._skip_depth:
            self._skip_depth -= 1
        elif tag in BLOCK_TAGS:
            self._parts.append("\n")
        self._target_depth -= 1
        if self._target_depth == 0:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._target_depth and not self._skip_depth:
            self._parts.append(data)


def _canonical_json(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    ).encode("ascii")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ArlisExtractionError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ArlisExtractionError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise ArlisExtractionError(f"{path.name} must contain one JSON object")
    return value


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


def _protected_output_root(path: Path) -> Path:
    candidate = path.expanduser()
    if candidate.is_symlink():
        raise ArlisExtractionError("output root cannot be a symbolic link")
    resolved = candidate.resolve(strict=False)
    repository = ROOT.resolve()
    private = (ROOT / "private").resolve()
    lexical = candidate.absolute()
    if (
        _inside(lexical, repository) and not _inside(resolved, private)
    ) or (_inside(resolved, repository) and not _inside(resolved, private)):
        raise ArlisExtractionError(
            "external extracted text must stay outside Git or below private/"
        )
    try:
        if resolved.exists():
            if not resolved.is_dir() or resolved.stat().st_mode & 0o077:
                raise ArlisExtractionError("output root must be an owner-only directory")
        else:
            resolved.mkdir(parents=True, mode=0o700)
        os.chmod(resolved, 0o700)
    except OSError as exc:
        raise ArlisExtractionError("output root cannot be protected") from exc
    return resolved


def _write_protected(path: Path, data: bytes) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(data)
        os.chmod(path, 0o600)
    except OSError as exc:
        raise ArlisExtractionError(f"could not write {path.name}") from exc


def _timestamp(value: dt.datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ArlisExtractionError("extraction clock requires a timezone")
    return (
        value.astimezone(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _normalize_visible_text(value: str) -> tuple[bytes, tuple[int, ...], int]:
    value = unicodedata.normalize("NFC", value.replace("\xa0", " "))
    lines = []
    for raw_line in value.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if line and (not lines or line != lines[-1]):
            lines.append(line)
    if not lines:
        raise ArlisExtractionError("ARLIS act body is empty after normalization")
    text = ("\n\n".join(lines) + "\n").encode("utf-8")
    if len(text) < MIN_TEXT_BYTES or len(text) > MAX_TEXT_BYTES:
        raise ArlisExtractionError("extracted text size is outside the byte boundary")
    decoded = text.decode("utf-8")
    for marker in REQUIRED_MARKERS:
        if marker not in decoded:
            raise ArlisExtractionError(f"ARLIS act body is missing marker: {marker}")
    article_numbers = tuple(
        sorted(
            {
                int(match.group(1))
                for line in lines
                if (match := ARTICLE_LINE.fullmatch(line)) is not None
            }
        )
    )
    expected_articles = tuple(range(1, 31))
    if article_numbers != expected_articles:
        raise ArlisExtractionError(
            "ARLIS accounting-law extraction requires exact Articles 1 through 30"
        )
    return text, article_numbers, len(lines)


def extract_html(data: bytes) -> tuple[bytes, tuple[int, ...], int, int]:
    if not data or len(data) > MAX_HTML_BYTES:
        raise ArlisExtractionError("ARLIS HTML size is outside the boundary")
    try:
        html = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ArlisExtractionError("ARLIS HTML must be strict UTF-8") from exc
    parser = _ActBodyParser()
    try:
        parser.feed(html)
        parser.close()
    except (AssertionError, ValueError) as exc:
        raise ArlisExtractionError("ARLIS HTML parsing failed") from exc
    if parser.target_count != 1 or parser._target_depth != 0:
        raise ArlisExtractionError("ARLIS HTML requires one complete #act_body")
    text, articles, line_count = _normalize_visible_text(parser.text)
    return text, articles, line_count, parser.target_count


def _identity(receipt: dict[str, Any]) -> dict[str, Any]:
    return {
        key: receipt[key]
        for key in sorted(RECEIPT_KEYS - {"extraction_id", "performed_at"})
    }


def _result(path: Path, receipt: dict[str, Any]) -> ExtractionResult:
    return ExtractionResult(
        path=path,
        extraction_id=receipt["extraction_id"],
        text_sha256=receipt["text_sha256"],
        text_bytes=receipt["text_bytes"],
        line_count=receipt["line_count"],
        article_count=len(receipt["article_numbers"]),
    )


def extract(
    acquisition_path: Path,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    *,
    clock: Callable[[], dt.datetime] | None = None,
) -> ExtractionResult:
    try:
        acquired = acquisition.verify_acquisition(acquisition_path)
    except acquisition.LegalSourceAcquisitionError as exc:
        raise ArlisExtractionError("source acquisition verification failed") from exc
    acquisition_receipt = _load_json(acquired.path / "receipt.json")
    if (
        acquisition_receipt.get("source_id") != "arlis_am"
        or acquisition_receipt.get("content_class") != "official_legal_act_text"
        or acquisition_receipt.get("content_type") != "text/html"
        or acquisition_receipt.get("development_only") is not True
        or acquisition_receipt.get("production_release_enabled") is not False
    ):
        raise ArlisExtractionError("acquisition is not an ARLIS development HTML act")
    source = acquired.path / "source.body"
    try:
        source_data = source.read_bytes()
    except OSError as exc:
        raise ArlisExtractionError("verified source body cannot be read") from exc
    if len(source_data) != acquired.source_bytes or _sha256(source_data) != acquired.source_sha256:
        raise ArlisExtractionError("source changed after acquisition verification")
    text, articles, line_count, target_count = extract_html(source_data)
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
        "source_id": acquisition_receipt["source_id"],
        "source_url": acquisition_receipt["requested_url"],
        "source_sha256": acquired.source_sha256,
        "source_bytes": acquired.source_bytes,
        "source_content_type": acquired.content_type,
        "method": "arlis_act_body_html_parser",
        "target_element_id": TARGET_ID,
        "target_element_count": target_count,
        "text_file": "extracted.txt",
        "text_sha256": _sha256(text),
        "text_bytes": len(text),
        "line_count": line_count,
        "article_numbers": list(articles),
        "review_status": "machine_extracted_unreviewed",
        "reviewed_by": "A1 Suite deterministic extractor",
    }
    receipt["extraction_id"] = _sha256(_canonical_json(_identity(receipt)))
    destination_root = _protected_output_root(output_root)
    target = destination_root / receipt["extraction_id"]
    if target.is_symlink():
        raise ArlisExtractionError("extraction target cannot be a symbolic link")
    if target.exists():
        existing = verify_extraction(target)
        existing_receipt = _load_json(target / "receipt.json")
        if _identity(existing_receipt) != _identity(receipt):
            raise ArlisExtractionError("existing extraction identity does not match")
        return existing
    stage = Path(tempfile.mkdtemp(prefix=".extract-", dir=destination_root))
    os.chmod(stage, 0o700)
    try:
        receipt_bytes = _canonical_json(receipt)
        _write_protected(stage / "extracted.txt", text)
        _write_protected(stage / "receipt.json", receipt_bytes)
        checksums = {
            "extracted.txt": receipt["text_sha256"],
            "receipt.json": _sha256(receipt_bytes),
        }
        _write_protected(
            stage / "checksums.sha256",
            "".join(
                f"{digest}  {name}\n" for name, digest in sorted(checksums.items())
            ).encode("ascii"),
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
            raise ArlisExtractionError("extraction cannot contain symbolic links")
        mode = item.stat().st_mode
        if item.is_dir():
            if mode & 0o077:
                raise ArlisExtractionError("extraction directories must be owner-only")
        elif not stat.S_ISREG(mode) or mode & 0o077:
            raise ArlisExtractionError("extraction files must be regular and owner-only")


def _verify_timestamp(value: Any) -> None:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ArlisExtractionError("extraction timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ArlisExtractionError("extraction timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != dt.timedelta(0):
        raise ArlisExtractionError("extraction timestamp must use UTC")


def _verify_extraction(
    path: Path, *, require_identity_path: bool
) -> ExtractionResult:
    if path.is_symlink():
        raise ArlisExtractionError("extraction cannot be a symbolic link")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise ArlisExtractionError("extraction does not exist") from exc
    if not resolved.is_dir():
        raise ArlisExtractionError("extraction must be a directory")
    _verify_modes(resolved)
    files = {
        item.relative_to(resolved).as_posix()
        for item in resolved.rglob("*")
        if item.is_file()
    }
    if files != REQUIRED_FILES:
        raise ArlisExtractionError("extraction file inventory is invalid")
    receipt = _load_json(resolved / "receipt.json")
    if set(receipt) != RECEIPT_KEYS or receipt.get("schema_version") != 1:
        raise ArlisExtractionError("extraction receipt has an invalid exact schema")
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
        or receipt.get("method") != "arlis_act_body_html_parser"
        or receipt.get("target_element_id") != TARGET_ID
        or receipt.get("target_element_count") != 1
        or receipt.get("text_file") != "extracted.txt"
        or receipt.get("review_status") != "machine_extracted_unreviewed"
        or receipt.get("reviewed_by") != "A1 Suite deterministic extractor"
    ):
        raise ArlisExtractionError("extraction receipt scope drifted")
    _verify_timestamp(receipt.get("performed_at"))
    for key in ("extraction_id", "source_sha256", "text_sha256"):
        if not SHA256_RE.fullmatch(str(receipt.get(key, ""))):
            raise ArlisExtractionError(f"extraction receipt has invalid {key}")
    if (
        not SHA256_RE.fullmatch(str(receipt.get("acquisition_id", "")))
        or not isinstance(receipt.get("source_url"), str)
        or not re.fullmatch(
            r"https://www\.arlis\.am/hy/acts/[0-9]+", receipt["source_url"]
        )
        or not isinstance(receipt.get("source_bytes"), int)
        or receipt["source_bytes"] <= 0
        or not isinstance(receipt.get("text_bytes"), int)
        or receipt["text_bytes"] < MIN_TEXT_BYTES
        or receipt["text_bytes"] > MAX_TEXT_BYTES
        or not isinstance(receipt.get("line_count"), int)
        or receipt["line_count"] <= 0
        or receipt.get("article_numbers") != list(range(1, 31))
    ):
        raise ArlisExtractionError("extraction receipt identity metadata is invalid")
    if require_identity_path and resolved.name != receipt["extraction_id"]:
        raise ArlisExtractionError("extraction path does not match its identity")
    if _sha256(_canonical_json(_identity(receipt))) != receipt["extraction_id"]:
        raise ArlisExtractionError("extraction identity does not match its receipt")
    try:
        text = (resolved / "extracted.txt").read_bytes()
        decoded = text.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise ArlisExtractionError("extracted text must be readable strict UTF-8") from exc
    normalized, articles, line_count = _normalize_visible_text(decoded)
    if (
        text != normalized
        or _sha256(text) != receipt["text_sha256"]
        or len(text) != receipt.get("text_bytes")
        or line_count != receipt.get("line_count")
        or list(articles) != receipt.get("article_numbers")
    ):
        raise ArlisExtractionError("extracted text identity is invalid")
    try:
        checksum_lines = (resolved / "checksums.sha256").read_text(
            encoding="ascii"
        ).splitlines()
    except (OSError, UnicodeError) as exc:
        raise ArlisExtractionError("extraction checksums cannot be read") from exc
    expected = {
        "extracted.txt": receipt["text_sha256"],
        "receipt.json": _sha256_file(resolved / "receipt.json"),
    }
    observed = {}
    for line in checksum_lines:
        match = CHECKSUM_LINE.fullmatch(line)
        if match is None:
            raise ArlisExtractionError("extraction checksum line is invalid")
        digest, name = match.groups()
        if name in observed:
            raise ArlisExtractionError("extraction checksum line is duplicated")
        observed[name] = digest
    if observed != expected:
        raise ArlisExtractionError("extraction checksum inventory is invalid")
    return _result(resolved, receipt)


def verify_extraction(path: Path) -> ExtractionResult:
    return _verify_extraction(path, require_identity_path=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--acquisition", type=Path, help="verified acquisition directory")
    mode.add_argument("--verify", type=Path, help="protected extraction directory")
    parser.add_argument(
        "--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT, help="ignored output root"
    )
    arguments = parser.parse_args()
    try:
        if arguments.verify is not None:
            result = verify_extraction(arguments.verify)
        else:
            assert arguments.acquisition is not None
            result = extract(arguments.acquisition, arguments.output_root)
        print(json.dumps(asdict(result), default=str, ensure_ascii=True, sort_keys=True))
        return 0
    except (ArlisExtractionError, OSError, UnicodeError, ValueError, TypeError) as exc:
        print(f"[arlis-extraction] DENY {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

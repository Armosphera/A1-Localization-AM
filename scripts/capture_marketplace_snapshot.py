#!/usr/bin/env python3
"""Capture a normalized Odoo Apps ranking snapshot for offline admission review."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

DEFAULT_URL = "https://apps.odoo.com/apps/modules/browse?order=Downloads&price=Free&series=19.0"
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
DOWNLOADS_RE = re.compile(r"Total Downloads:\s*(\d+),\s*Last month:\s*(\d+)\Z")
MODULE_PATH_RE = re.compile(r"/apps/modules/19\.0/([a-zA-Z_][a-zA-Z0-9_]*)\Z")


class SnapshotCaptureError(ValueError):
    """Raised when the official marketplace response cannot be normalized safely."""


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_text(parts: list[str]) -> str:
    value = " ".join(" ".join(parts).split())
    return value.replace("\u2013", "-").replace("\u2014", "-")


class MarketplaceCardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: list[dict[str, Any]] = []
        self._card: dict[str, Any] | None = None
        self._card_div_depth = 0
        self._title_parts: list[str] | None = None
        self._author_parts: list[str] | None = None
        self._author_div_depth: int | None = None

    @staticmethod
    def _attrs(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
        return {name: value or "" for name, value in attrs}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = self._attrs(attrs)
        classes = set(attributes.get("class", "").split())
        if tag == "div" and self._card is None and "loempia_app_entry" in classes:
            self._card = {}
            self._card_div_depth = 1
            return
        if self._card is None:
            return
        if tag == "div":
            self._card_div_depth += 1
            if "loempia_panel_author" in classes:
                self._author_parts = []
                self._author_div_depth = self._card_div_depth
        elif tag == "a" and "module" not in self._card:
            match = MODULE_PATH_RE.fullmatch(attributes.get("href", ""))
            if match:
                self._card["module"] = match.group(1)
        elif tag == "h5":
            self._title_parts = []
        elif tag == "span":
            match = DOWNLOADS_RE.fullmatch(attributes.get("title", ""))
            if match:
                self._card["total_downloads"] = int(match.group(1))
                self._card["last_month_downloads"] = int(match.group(2))

    def handle_data(self, data: str) -> None:
        if self._title_parts is not None:
            self._title_parts.append(data)
        if self._author_parts is not None:
            self._author_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._card is None:
            return
        if tag == "h5" and self._title_parts is not None:
            self._card["title"] = normalize_text(self._title_parts)
            self._title_parts = None
        if tag != "div":
            return
        if self._author_div_depth == self._card_div_depth and self._author_parts is not None:
            self._card["publisher"] = normalize_text(self._author_parts)
            self._author_parts = None
            self._author_div_depth = None
        self._card_div_depth -= 1
        if self._card_div_depth:
            return
        required = {"last_month_downloads", "module", "publisher", "title", "total_downloads"}
        if set(self._card) != required:
            missing = sorted(required - set(self._card))
            raise SnapshotCaptureError(f"marketplace card is incomplete: {missing}")
        self.entries.append(self._card)
        self._card = None


def parse_entries(document: bytes, *, expected_count: int = 20) -> list[dict[str, Any]]:
    try:
        text = document.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SnapshotCaptureError("marketplace response is not UTF-8") from exc
    parser = MarketplaceCardParser()
    parser.feed(text)
    parser.close()
    if len(parser.entries) != expected_count:
        raise SnapshotCaptureError(
            f"marketplace ranked page returned {len(parser.entries)} cards; expected {expected_count}"
        )
    modules = [entry["module"] for entry in parser.entries]
    if len(modules) != len(set(modules)):
        raise SnapshotCaptureError("marketplace ranked page contains duplicate modules")
    return [{"rank": rank, **entry} for rank, entry in enumerate(parser.entries, start=1)]


def validate_source_url(value: str) -> None:
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "apps.odoo.com"
        or parsed.path != "/apps/modules/browse"
        or parse_qs(parsed.query) != {"order": ["Downloads"], "price": ["Free"], "series": ["19.0"]}
        or parsed.fragment
    ):
        raise SnapshotCaptureError("marketplace source URL must be the exact official Odoo 19 free ranking")


def fetch_document(source_url: str) -> bytes:
    validate_source_url(source_url)
    request = Request(source_url, headers={"User-Agent": "A1-Suite-Marketplace-Review/1.0"})
    with urlopen(request, timeout=30) as response:  # noqa: S310 - exact origin and redirect target are validated.
        validate_source_url(response.geturl())
        content_type = response.headers.get_content_type()
        if content_type != "text/html":
            raise SnapshotCaptureError(f"unexpected marketplace content type: {content_type}")
        document = response.read(MAX_RESPONSE_BYTES + 1)
    if len(document) > MAX_RESPONSE_BYTES:
        raise SnapshotCaptureError("marketplace response exceeds the 4 MiB limit")
    return document


def build_snapshot(document: bytes, *, source_url: str, captured_at: str, expected_count: int = 20) -> dict[str, Any]:
    validate_source_url(source_url)
    entries = parse_entries(document, expected_count=expected_count)
    return {
        "schema_version": 1,
        "captured_at": captured_at,
        "source_url": source_url,
        "filters": {"series": "19.0", "price": "Free", "order": "Downloads"},
        "page": 1,
        "page_size": len(entries),
        "canonical_entries_sha256": canonical_sha256(entries),
        "entries": entries,
    }


def write_snapshot(path: Path, payload: dict[str, Any]) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, default=20)
    parser.add_argument("--captured-at")
    args = parser.parse_args()
    captured_at = args.captured_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    document = fetch_document(args.url)
    snapshot = build_snapshot(
        document,
        source_url=args.url,
        captured_at=captured_at,
        expected_count=args.expected_count,
    )
    write_snapshot(args.output, snapshot)
    print(
        f"[A1] marketplace snapshot captured: {len(snapshot['entries'])} entries, "
        f"sha256={snapshot['canonical_entries_sha256']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

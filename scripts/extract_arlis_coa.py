#!/usr/bin/env python3
"""Extract the ARLIS N 39-N chart of accounts from immutable local evidence.

The production path is deliberately offline-first: an operator captures the official
ARLIS response, hashes it, and passes that exact file to this parser.  The extractor
preserves every candidate source row and emits deterministic review items instead of
guessing through malformed or duplicate account codes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

SOURCE_ACT_NUMBER = "N 39-Ն"
SOURCE_VERSION_CODE = "ARLIS-39N-2026"
SOURCE_VALID_FROM = "2026-03-25"
SOURCE_URL = "https://www.arlis.am/hy/acts/222875"
PARSER_VERSION = 2

CLASS_NAMES_HY = {
    "1": "Ոչ ընթացիկ ակտիվներ",
    "2": "Ընթացիկ ակտիվներ",
    "3": "Սեփական կապիտալ",
    "4": "Ոչ ընթացիկ պարտավորություններ",
    "5": "Ընթացիկ պարտավորություններ",
    "6": "Եկամուտներ",
    "7": "Ծախսեր",
    "8": "Կառավարչական հաշվառման հաշիվներ",
    "9": "Արտահաշվեկշռային հաշիվներ",
}

ACCOUNT_RE = re.compile(r"^\s*(?P<code>[1-9][0-9]{1,3})(?:[\.)\s]+|\t+)(?P<name>.+?)\s*$")
CLASS_RE = re.compile(r"^ԴԱՍ\s+(?P<class>[1-9])\s*[\.)]?\s*(?P<name>.+?)\s*$", re.IGNORECASE)
NUMERIC_CODE_RE = re.compile(r"^[1-9][0-9]{1,3}$")
GROUP_RANGE_RE = re.compile(r"^(?P<start>[1-9][0-9])-(?P<end>[1-9][0-9])$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

ACCOUNT_FIELDNAMES = [
    "source_act_number",
    "source_url",
    "version_code",
    "valid_from",
    "account_code",
    "parent_code",
    "level",
    "class_code",
    "class_name_hy",
    "account_name_hy",
    "account_name_ru",
    "account_name_en",
    "normal_balance",
    "statement_section",
    "instruction_ref",
    "review_status",
    "notes",
    "account_kind",
    "source_document_sha256",
    "source_locator",
    "source_row_sha256",
    "source_account_code_raw",
    "source_name_raw",
    "candidate_row_id",
    "extraction_issues",
]

REJECTED_FIELDNAMES = [
    "candidate_row_id",
    "source_locator",
    "source_row_sha256",
    "issue_fingerprint",
    "issue_codes",
    "raw_code",
    "normalized_code",
    "raw_name",
    "raw_cells_json",
]


@dataclass
class AccountRow:
    source_act_number: str
    source_url: str
    version_code: str
    valid_from: str
    account_code: str
    parent_code: str
    level: int
    class_code: str
    class_name_hy: str
    account_name_hy: str
    account_name_ru: str = ""
    account_name_en: str = ""
    normal_balance: str = ""
    statement_section: str = ""
    instruction_ref: str = ""
    review_status: str = "auto_extracted"
    notes: str = ""
    account_kind: str = ""
    source_document_sha256: str = ""
    source_locator: str = ""
    source_row_sha256: str = ""
    source_account_code_raw: str = ""
    source_name_raw: str = ""
    candidate_row_id: str = ""
    extraction_issues: str = ""


@dataclass
class RejectedRow:
    candidate_row_id: str
    source_locator: str
    source_row_sha256: str
    issue_fingerprint: str
    issue_codes: str
    raw_code: str
    normalized_code: str
    raw_name: str
    raw_cells_json: str


@dataclass
class ExtractionResult:
    rows: list[AccountRow]
    rejected_rows: list[RejectedRow]
    source_format: str
    source_table_index: int | None = None
    source_table_row_count: int | None = None


@dataclass
class _HtmlRow:
    cells: list[str]
    line_number: int
    row_number: int


@dataclass
class _HtmlTable:
    table_number: int
    rows: list[_HtmlRow] = field(default_factory=list)


class _TableCollector(HTMLParser):
    """Small dependency-free HTML table collector for the ARLIS source snapshot."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[_HtmlTable] = []
        self._table_depth = 0
        self._table: _HtmlTable | None = None
        self._row_cells: list[str] | None = None
        self._row_line = 0
        self._cell_parts: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        tag = tag.lower()
        if tag == "table":
            if self._table_depth == 0:
                self._table = _HtmlTable(table_number=len(self.tables) + 1)
            self._table_depth += 1
        elif tag == "tr" and self._table_depth == 1:
            self._row_cells = []
            self._row_line = self.getpos()[0]
        elif tag == "td" and self._table_depth == 1 and self._row_cells is not None:
            self._cell_parts = []
        elif tag == "br" and self._cell_parts is not None:
            self._cell_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._cell_parts is not None:
            self._cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "td" and self._cell_parts is not None and self._row_cells is not None:
            self._row_cells.append(normalize_line("".join(self._cell_parts)))
            self._cell_parts = None
        elif tag == "tr" and self._row_cells is not None and self._table is not None:
            self._table.rows.append(
                _HtmlRow(
                    cells=self._row_cells,
                    line_number=self._row_line,
                    row_number=len(self._table.rows) + 1,
                )
            )
            self._row_cells = None
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1
            if self._table_depth == 0 and self._table is not None:
                self.tables.append(self._table)
                self._table = None


def normalize_line(line: str) -> str:
    line = line.replace("\u00a0", " ").strip()
    return re.sub(r"\s+", " ", line)


def normalize_source_code(code: str) -> str:
    return re.sub(r"\s+", "", code).replace("–", "-").replace("—", "-")


def infer_parent(code: str) -> str:
    if len(code) <= 1:
        return ""
    if len(code) == 2:
        return code[0]
    if len(code) == 3:
        return code[:2]
    if len(code) == 4:
        return code[:3]
    return code[:-1]


def infer_level(code: str) -> int:
    if len(code) <= 1:
        return 1
    return min(len(code), 4)


def infer_statement_section(class_code: str) -> str:
    return {
        "1": "balance_sheet_asset",
        "2": "balance_sheet_asset",
        "3": "balance_sheet_equity",
        "4": "balance_sheet_liability",
        "5": "balance_sheet_liability",
        "6": "profit_or_loss_income",
        "7": "profit_or_loss_expense",
        "8": "management_accounting",
        "9": "off_balance_sheet",
    }.get(class_code, "review")


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _canonical_cells(cells: list[str]) -> str:
    return json.dumps(cells, ensure_ascii=False, separators=(",", ":"))


def _row_hash(cells: list[str]) -> str:
    return _sha256_text(_canonical_cells(cells))


def _candidate_id(source_document_sha256: str, locator: str, source_row_sha256: str) -> str:
    return _sha256_text(f"{source_document_sha256}|{locator}|{source_row_sha256}")


def _normalized_issues(issues: Iterable[str]) -> list[str]:
    return sorted({issue for issue in issues if issue})


def _group_covers(group_code: str, prefix: str) -> bool:
    if group_code == prefix:
        return True
    match = GROUP_RANGE_RE.fullmatch(group_code)
    return bool(match and int(match.group("start")) <= int(prefix) <= int(match.group("end")))


def _make_account_row(
    *,
    code: str,
    parent_code: str,
    level: int,
    class_code: str,
    name: str,
    account_kind: str,
    locator: str,
    cells: list[str],
    raw_code: str,
    raw_name: str,
    source_document_sha256: str,
    source_url: str,
    version_code: str,
    valid_from: str,
    issues: Iterable[str] = (),
    review_status: str = "auto_extracted",
) -> AccountRow:
    normalized_issues = _normalized_issues(issues)
    source_row_sha256 = _row_hash(cells)
    if normalized_issues:
        review_status = "needs_review"
    return AccountRow(
        source_act_number=SOURCE_ACT_NUMBER,
        source_url=source_url,
        version_code=version_code,
        valid_from=valid_from,
        account_code=code,
        parent_code=parent_code,
        level=level,
        class_code=class_code,
        class_name_hy=CLASS_NAMES_HY.get(class_code, ""),
        account_name_hy=name,
        statement_section=infer_statement_section(class_code),
        review_status=review_status,
        account_kind=account_kind,
        source_document_sha256=source_document_sha256,
        source_locator=locator,
        source_row_sha256=source_row_sha256,
        source_account_code_raw=raw_code,
        source_name_raw=raw_name,
        candidate_row_id=_candidate_id(source_document_sha256, locator, source_row_sha256),
        extraction_issues=";".join(normalized_issues),
    )


def _make_rejected_row(
    *,
    locator: str,
    cells: list[str],
    issues: Iterable[str],
    source_document_sha256: str,
    raw_code: str = "",
    normalized_code: str = "",
    raw_name: str = "",
) -> RejectedRow:
    normalized_issues = _normalized_issues(issues)
    source_row_sha256 = _row_hash(cells)
    candidate_row_id = _candidate_id(source_document_sha256, locator, source_row_sha256)
    fingerprint_input = {
        "candidate_row_id": candidate_row_id,
        "issue_codes": normalized_issues,
    }
    issue_fingerprint = _sha256_text(
        json.dumps(fingerprint_input, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    )
    return RejectedRow(
        candidate_row_id=candidate_row_id,
        source_locator=locator,
        source_row_sha256=source_row_sha256,
        issue_fingerprint=issue_fingerprint,
        issue_codes=";".join(normalized_issues),
        raw_code=raw_code,
        normalized_code=normalized_code,
        raw_name=raw_name,
        raw_cells_json=_canonical_cells(cells),
    )


def _append_issue(row: AccountRow, issue: str) -> None:
    issues = _normalized_issues([*row.extraction_issues.split(";"), issue])
    row.extraction_issues = ";".join(issues)
    row.review_status = "needs_review"


def _finalize_review_items(
    rows: list[AccountRow],
    rejected_by_candidate: dict[str, RejectedRow],
    source_cells: dict[str, list[str]],
) -> list[RejectedRow]:
    rows_by_code: dict[str, list[AccountRow]] = {}
    for row in rows:
        rows_by_code.setdefault(row.account_code, []).append(row)
    for code, duplicates in rows_by_code.items():
        if len(duplicates) <= 1:
            continue
        for row in duplicates:
            _append_issue(row, "duplicate_account_code")
            cells = source_cells[row.candidate_row_id]
            rejected_by_candidate[row.candidate_row_id] = _make_rejected_row(
                locator=row.source_locator,
                cells=cells,
                issues=row.extraction_issues.split(";"),
                source_document_sha256=row.source_document_sha256,
                raw_code=row.source_account_code_raw,
                normalized_code=code,
                raw_name=row.source_name_raw,
            )
    return sorted(rejected_by_candidate.values(), key=lambda item: (item.source_locator, item.issue_codes))


def _find_coa_table(tables: list[_HtmlTable]) -> _HtmlTable:
    matches: list[_HtmlTable] = []
    for table in tables:
        if not table.rows:
            continue
        header = " ".join(table.rows[0].cells)
        class_codes = {
            match.group("class")
            for row in table.rows
            if len(row.cells) == 1 and (match := CLASS_RE.fullmatch(row.cells[0]))
        }
        if "Հաշիվների խմբի ծածկագիր" in header and class_codes == set(CLASS_NAMES_HY):
            matches.append(table)
    if len(matches) != 1:
        raise ValueError(f"expected exactly one ARLIS COA table, found {len(matches)}")
    return matches[0]


def _parse_html(
    text: str,
    *,
    source_url: str,
    version_code: str,
    valid_from: str,
    source_document_sha256: str,
) -> ExtractionResult:
    collector = _TableCollector()
    collector.feed(text)
    table = _find_coa_table(collector.tables)
    rows: list[AccountRow] = []
    rejected_by_candidate: dict[str, RejectedRow] = {}
    source_cells: dict[str, list[str]] = {}
    current_class = ""
    current_group = ""
    current_first_order = ""

    for source_row in table.rows:
        cells = source_row.cells
        locator = f"table={table.table_number};row={source_row.row_number};line={source_row.line_number}"
        if not any(cells):
            continue
        if source_row.row_number == 1 and "Հաշիվների խմբի ծածկագիր" in " ".join(cells):
            continue

        class_match = CLASS_RE.fullmatch(cells[0]) if len(cells) == 1 else None
        if class_match:
            current_class = class_match.group("class")
            current_group = ""
            current_first_order = ""
            source_name = normalize_line(class_match.group("name")).strip(" .;։")
            row = _make_account_row(
                code=current_class,
                parent_code="",
                level=1,
                class_code=current_class,
                name=CLASS_NAMES_HY[current_class],
                account_kind="class",
                locator=locator,
                cells=cells,
                raw_code=current_class,
                raw_name=source_name,
                source_document_sha256=source_document_sha256,
                source_url=source_url,
                version_code=version_code,
                valid_from=valid_from,
                review_status="class_seed",
            )
            rows.append(row)
            source_cells[row.candidate_row_id] = cells
            continue

        if len(cells) != 4:
            rejected = _make_rejected_row(
                locator=locator,
                cells=cells,
                issues=["unexpected_column_count"],
                source_document_sha256=source_document_sha256,
                raw_name=" ".join(cells),
            )
            rejected_by_candidate[rejected.candidate_row_id] = rejected
            continue

        code_candidates: list[tuple[int, str, str]] = []
        for column, raw_code in enumerate(cells[:3]):
            normalized_code = normalize_source_code(raw_code)
            if NUMERIC_CODE_RE.fullmatch(normalized_code) or GROUP_RANGE_RE.fullmatch(normalized_code):
                code_candidates.append((column, raw_code, normalized_code))

        if not code_candidates:
            if any(cells[:3]) or cells[3]:
                rejected = _make_rejected_row(
                    locator=locator,
                    cells=cells,
                    issues=["unrecognized_or_missing_account_code"],
                    source_document_sha256=source_document_sha256,
                    raw_code=" | ".join(cells[:3]),
                    raw_name=cells[3],
                )
                rejected_by_candidate[rejected.candidate_row_id] = rejected
            continue
        if len(code_candidates) != 1:
            rejected = _make_rejected_row(
                locator=locator,
                cells=cells,
                issues=["ambiguous_multiple_account_codes"],
                source_document_sha256=source_document_sha256,
                raw_code=" | ".join(item[1] for item in code_candidates),
                normalized_code=" | ".join(item[2] for item in code_candidates),
                raw_name=cells[3],
            )
            rejected_by_candidate[rejected.candidate_row_id] = rejected
            continue

        column, raw_code, code = code_candidates[0]
        raw_name = cells[3]
        name = normalize_line(raw_name)
        issues: list[str] = []
        class_code = code[0]
        if not current_class:
            issues.append("account_before_class_heading")
        elif class_code != current_class:
            issues.append("class_context_mismatch")
        if not name:
            issues.append("missing_account_name")
        if normalize_source_code(raw_code) != raw_code:
            issues.append("source_code_normalized")

        if column == 0:
            account_kind = "group_range" if "-" in code else "group"
            level = 2
            parent_code = class_code
            range_match = GROUP_RANGE_RE.fullmatch(code)
            if range_match:
                if range_match.group("start")[0] != range_match.group("end")[0]:
                    issues.append("group_range_crosses_class")
                if int(range_match.group("start")) > int(range_match.group("end")):
                    issues.append("group_range_descending")
            elif len(code) != 2:
                issues.append("unexpected_code_width_for_column")
            current_group = code
            current_first_order = ""
        elif column == 1:
            account_kind = "first_order"
            level = 3
            parent_code = current_group
            if len(code) != 3:
                issues.append("unexpected_code_width_for_column")
            if not current_group:
                issues.append("missing_group_context")
            elif len(code) >= 2 and not _group_covers(current_group, code[:2]):
                issues.append("group_context_mismatch")
            current_first_order = code
        else:
            account_kind = "second_order"
            level = 4
            parent_code = current_first_order
            if len(code) != 4:
                issues.append("unexpected_code_width_for_column")
            if not current_first_order:
                issues.append("missing_first_order_context")
            elif not code.startswith(current_first_order):
                issues.append("first_order_context_mismatch")
            if parent_code == code:
                issues.append("self_parent")

        row = _make_account_row(
            code=code,
            parent_code=parent_code,
            level=level,
            class_code=class_code,
            name=name,
            account_kind=account_kind,
            locator=locator,
            cells=cells,
            raw_code=raw_code,
            raw_name=raw_name,
            source_document_sha256=source_document_sha256,
            source_url=source_url,
            version_code=version_code,
            valid_from=valid_from,
            issues=issues,
        )
        rows.append(row)
        source_cells[row.candidate_row_id] = cells
        if row.extraction_issues:
            rejected_by_candidate[row.candidate_row_id] = _make_rejected_row(
                locator=locator,
                cells=cells,
                issues=row.extraction_issues.split(";"),
                source_document_sha256=source_document_sha256,
                raw_code=raw_code,
                normalized_code=code,
                raw_name=raw_name,
            )

    rejected_rows = _finalize_review_items(rows, rejected_by_candidate, source_cells)
    return ExtractionResult(
        rows=rows,
        rejected_rows=rejected_rows,
        source_format="html",
        source_table_index=table.table_number,
        source_table_row_count=len(table.rows),
    )


def _parse_text(
    text: str,
    *,
    source_url: str,
    version_code: str,
    valid_from: str,
    source_document_sha256: str,
) -> ExtractionResult:
    rows: list[AccountRow] = []
    rejected_by_candidate: dict[str, RejectedRow] = {}
    source_cells: dict[str, list[str]] = {}
    current_class = ""
    for line_number, raw in enumerate(text.splitlines(), start=1):
        line = normalize_line(raw)
        if not line:
            continue
        locator = f"line={line_number}"
        cells = [line]
        class_match = CLASS_RE.fullmatch(line)
        if class_match:
            current_class = class_match.group("class")
            source_name = normalize_line(class_match.group("name")).strip(" .;։")
            row = _make_account_row(
                code=current_class,
                parent_code="",
                level=1,
                class_code=current_class,
                name=CLASS_NAMES_HY.get(current_class, source_name),
                account_kind="class",
                locator=locator,
                cells=cells,
                raw_code=current_class,
                raw_name=source_name,
                source_document_sha256=source_document_sha256,
                source_url=source_url,
                version_code=version_code,
                valid_from=valid_from,
                review_status="class_seed",
            )
            rows.append(row)
            source_cells[row.candidate_row_id] = cells
            continue
        match = ACCOUNT_RE.fullmatch(line)
        if not match:
            rejected = _make_rejected_row(
                locator=locator,
                cells=cells,
                issues=["unrecognized_text_line"],
                source_document_sha256=source_document_sha256,
                raw_name=line,
            )
            rejected_by_candidate[rejected.candidate_row_id] = rejected
            continue
        code = match.group("code")
        name = match.group("name").strip(" .;։")
        class_code = code[0]
        issues = [] if class_code == current_class else ["class_context_mismatch"]
        account_kind = {2: "group", 3: "first_order", 4: "second_order"}.get(len(code), "unknown")
        row = _make_account_row(
            code=code,
            parent_code=infer_parent(code),
            level=infer_level(code),
            class_code=class_code,
            name=name,
            account_kind=account_kind,
            locator=locator,
            cells=cells,
            raw_code=code,
            raw_name=name,
            source_document_sha256=source_document_sha256,
            source_url=source_url,
            version_code=version_code,
            valid_from=valid_from,
            issues=issues,
        )
        rows.append(row)
        source_cells[row.candidate_row_id] = cells
        if row.extraction_issues:
            rejected_by_candidate[row.candidate_row_id] = _make_rejected_row(
                locator=locator,
                cells=cells,
                issues=row.extraction_issues.split(";"),
                source_document_sha256=source_document_sha256,
                raw_code=code,
                normalized_code=code,
                raw_name=name,
            )
    rejected_rows = _finalize_review_items(rows, rejected_by_candidate, source_cells)
    return ExtractionResult(rows=rows, rejected_rows=rejected_rows, source_format="text")


def extract_accounts(
    text: str,
    *,
    source_url: str,
    version_code: str = SOURCE_VERSION_CODE,
    valid_from: str = SOURCE_VALID_FROM,
    source_document_sha256: str = "",
) -> ExtractionResult:
    if re.search(r"<table\b", text, flags=re.IGNORECASE):
        return _parse_html(
            text,
            source_url=source_url,
            version_code=version_code,
            valid_from=valid_from,
            source_document_sha256=source_document_sha256,
        )
    return _parse_text(
        text,
        source_url=source_url,
        version_code=version_code,
        valid_from=valid_from,
        source_document_sha256=source_document_sha256,
    )


def parse_accounts(
    text: str,
    *,
    source_url: str,
    version_code: str = SOURCE_VERSION_CODE,
    valid_from: str = SOURCE_VALID_FROM,
) -> list[AccountRow]:
    """Backward-compatible rows-only facade used by older fixtures and callers."""

    return extract_accounts(
        text,
        source_url=source_url,
        version_code=version_code,
        valid_from=valid_from,
    ).rows


def write_csv(rows: Iterable[AccountRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ACCOUNT_FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def write_rejected_csv(rows: Iterable[RejectedRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REJECTED_FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def write_json(result: ExtractionResult, path: Path, metadata: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "metadata": metadata,
        "rows": [asdict(row) for row in result.rows],
        "rejected_rows": [asdict(row) for row in result.rejected_rows],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _capture_date_from_headers(path: Path | None) -> str:
    if path is None:
        return ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.lower().startswith("date:"):
            return line.split(":", 1)[1].strip()
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract ARLIS N 39-Ն COA accounts from immutable local evidence.")
    parser.add_argument("--input", required=True, help="Saved ARLIS HTML/text/PDF-text file")
    parser.add_argument("--csv", required=True, help="Candidate CSV path")
    parser.add_argument("--json", required=True, help="Candidate JSON path")
    parser.add_argument("--rejected", help="Rejected/review-item CSV path")
    parser.add_argument("--manifest", help="Hash-bound extraction manifest path")
    parser.add_argument("--capture-headers", help="Optional saved HTTP response headers")
    parser.add_argument("--source-url", default=SOURCE_URL)
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    csv_path = Path(args.csv)
    json_path = Path(args.json)
    rejected_path = Path(args.rejected) if args.rejected else csv_path.with_name(f"{csv_path.stem}_rejected_rows.csv")
    manifest_path = Path(args.manifest) if args.manifest else csv_path.with_name(f"{csv_path.stem}_manifest.json")
    headers_path = Path(args.capture_headers) if args.capture_headers else None
    source_document_sha256 = file_hash(input_path)
    text = input_path.read_text(encoding="utf-8")
    result = extract_accounts(
        text,
        source_url=args.source_url,
        source_document_sha256=source_document_sha256,
    )
    issue_counts: dict[str, int] = {}
    for rejected in result.rejected_rows:
        for issue in rejected.issue_codes.split(";"):
            issue_counts[issue] = issue_counts.get(issue, 0) + 1
    metadata: dict[str, object] = {
        "schema_version": 2,
        "parser_version": PARSER_VERSION,
        "source_act_number": SOURCE_ACT_NUMBER,
        "source_url": args.source_url,
        "version_code": SOURCE_VERSION_CODE,
        "valid_from": SOURCE_VALID_FROM,
        "input_file": input_path.name,
        "input_sha256": source_document_sha256,
        "capture_headers_file": headers_path.name if headers_path else "",
        "capture_headers_sha256": file_hash(headers_path) if headers_path else "",
        "capture_http_date": _capture_date_from_headers(headers_path),
        "source_format": result.source_format,
        "source_table_index": result.source_table_index,
        "source_table_row_count": result.source_table_row_count,
        "candidate_row_count": len(result.rows),
        "unique_account_code_count": len({row.account_code for row in result.rows}),
        "review_item_count": len(result.rejected_rows),
        "issue_counts": dict(sorted(issue_counts.items())),
        "class_coverage": sorted({row.class_code for row in result.rows}),
        "promotion_status": "blocked_pending_clean_finance_review_and_hash_bound_signature",
        "note": "Extractor output is immutable-source evidence and requires finance review before Odoo seed promotion.",
    }
    write_csv(result.rows, csv_path)
    write_rejected_csv(result.rejected_rows, rejected_path)
    write_json(result, json_path, metadata)
    manifest = {
        **metadata,
        "candidate_csv_file": csv_path.name,
        "candidate_csv_sha256": file_hash(csv_path),
        "candidate_json_file": json_path.name,
        "candidate_json_sha256": file_hash(json_path),
        "rejected_csv_file": rejected_path.name,
        "rejected_csv_sha256": file_hash(rejected_path),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**manifest, "manifest_file": manifest_path.name}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

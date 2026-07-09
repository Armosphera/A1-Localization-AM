#!/usr/bin/env python3
"""Offline-first ARLIS N 39-Ն chart-of-accounts parser.

The parser intentionally works from a saved HTML/text/PDF-text extract. Live fetching is
not enabled in the skeleton to avoid uncontrolled scraping and to keep production source
capture auditable.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Optional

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

ACCOUNT_RE = re.compile(r"^\s*(?P<code>[1-9][0-9]{1,4})(?:[\.)\s]+|\t+)(?P<name>.+?)\s*$")
CLASS_RE = re.compile(r"(?:ԴԱՍ\s+|^)(?P<class>[1-9])(?:\s|\.|\))+(?P<name>.+?)\s*$", re.IGNORECASE)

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


def normalize_line(line: str) -> str:
    line = line.replace("\u00a0", " ").strip()
    line = re.sub(r"\s+", " ", line)
    return line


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
    if len(code) == 1:
        return 1
    if len(code) == 2:
        return 2
    if len(code) == 3:
        return 3
    if len(code) == 4:
        return 4
    return 5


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


def parse_accounts(text: str, *, source_url: str, version_code: str = "ARLIS-39N-2026", valid_from: str = "2026-03-25") -> List[AccountRow]:
    rows: list[AccountRow] = []
    current_class: Optional[str] = None
    seen: set[str] = set()
    for raw in text.splitlines():
        line = normalize_line(raw)
        if not line:
            continue
        cls = CLASS_RE.match(line)
        if cls:
            class_code = cls.group("class")
            # Avoid false positives on normal account rows like "111 ..."
            if len(class_code) == 1:
                current_class = class_code
                code = class_code
                if code not in seen:
                    rows.append(AccountRow(
                        source_act_number="N 39-Ն",
                        source_url=source_url,
                        version_code=version_code,
                        valid_from=valid_from,
                        account_code=code,
                        parent_code="",
                        level=1,
                        class_code=class_code,
                        class_name_hy=CLASS_NAMES_HY.get(class_code, cls.group("name")),
                        account_name_hy=CLASS_NAMES_HY.get(class_code, cls.group("name")),
                        statement_section=infer_statement_section(class_code),
                        review_status="class_seed" if class_code in CLASS_NAMES_HY else "needs_review",
                    ))
                    seen.add(code)
                continue
        m = ACCOUNT_RE.match(line)
        if not m:
            continue
        code = m.group("code")
        name = m.group("name").strip(" .;։")
        if code in seen:
            continue
        class_code = code[0]
        if current_class and class_code != current_class:
            # ARLIS table lines are occasionally copied without class headers.
            # Prefer code-derived class for safety.
            current_class = class_code
        rows.append(AccountRow(
            source_act_number="N 39-Ն",
            source_url=source_url,
            version_code=version_code,
            valid_from=valid_from,
            account_code=code,
            parent_code=infer_parent(code),
            level=infer_level(code),
            class_code=class_code,
            class_name_hy=CLASS_NAMES_HY.get(class_code, ""),
            account_name_hy=name,
            statement_section=infer_statement_section(class_code),
        ))
        seen.add(code)
    return rows


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(rows: Iterable[AccountRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(rows[0]).keys()) if rows else [
            "source_act_number", "source_url", "version_code", "valid_from", "account_code", "parent_code", "level", "class_code", "class_name_hy", "account_name_hy", "account_name_ru", "account_name_en", "normal_balance", "statement_section", "instruction_ref", "review_status", "notes"
        ])
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def write_json(rows: Iterable[AccountRow], path: Path, metadata: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"metadata": metadata, "rows": [asdict(r) for r in rows]}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract ARLIS N 39-Ն COA accounts from a saved text/HTML extract.")
    parser.add_argument("--input", required=True, help="Saved ARLIS HTML/text/PDF-text file")
    parser.add_argument("--csv", required=True, help="Output CSV path")
    parser.add_argument("--json", required=True, help="Output JSON path")
    parser.add_argument("--source-url", default="https://www.arlis.am/hy/acts/222875")
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    text = input_path.read_text(encoding="utf-8")
    rows = parse_accounts(text, source_url=args.source_url)
    metadata = {
        "source_act_number": "N 39-Ն",
        "source_url": args.source_url,
        "input_file": str(input_path),
        "input_sha256": file_hash(input_path),
        "row_count": len(rows),
        "note": "offline-first parser output requires human review before production use",
    }
    write_csv(rows, Path(args.csv))
    write_json(rows, Path(args.json), metadata)
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

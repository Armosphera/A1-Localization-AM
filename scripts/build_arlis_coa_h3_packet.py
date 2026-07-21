#!/usr/bin/env python3
"""Build a source-corroborated, non-approving H3 review packet for the ARLIS COA."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import stat
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

if __package__:
    from .review_arlis_coa import read_rows, sha256_file, validate_rows
else:
    from review_arlis_coa import read_rows, sha256_file, validate_rows

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "A1 Suite, built on Odoo Community 19"
PENDING_STATUS = "pending_h3_review"
SOURCE_ACT = "N 39-Ն"
SOURCE_VERSION = "ARLIS-39N-2026"
SOURCE_INSTRUCTION_MARKER = "ՀԱՇՎԱՊԱՀԱԿԱՆ ՀԱՇՎԱՌՄԱՆ ՀԱՇԻՎՆԵՐԻ ԿԻՐԱՌՄԱՆ ՀՐԱՀԱՆԳ"
MAX_INPUT_BYTES = 32 * 1024 * 1024

EXTRA_FIELDNAMES = [
    "h3_suggestion_basis",
    "h3_source_correction",
    "h3_decision",
    "h3_reviewer_notes",
]

CLASS_BALANCE = {
    "1": "debit",
    "2": "debit",
    "3": "credit",
    "4": "credit",
    "5": "credit",
    "6": "credit",
    "7": "debit",
    "8": "both",
    "9": "off_balance",
}

CORROBORATION_PARAGRAPHS = {
    "intangibles_137x": "0a13c18aa9c13ba8f13af024eec80be1d021d9cda7819431826fb0c8e6127962",
    "income_6223": "407362fbeafe69eda35a47a549f5619e0d863b81b07f994339b357d8e156ba94",
    "expense_7194": "a56b9a97fa4991ba0d249264a88046c46b360e84999dea4f326cf797f83d3e3c",
    "group_94_95_heading": "a5a723bd0089915d1f02c1a4db101112a21a87b7b50f4f99d0c4f5554ecb86be",
    "group_94_95_accounts": "cef762162d3bba67d6ce249af82c678d7d589301dc826f861c86ac0d82848b7f",
}

CODE_CORRECTIONS = {
    "d60ae138d8a99595226c4125e1809f0d67feb6eaa191b70829823e6aba07f8ad": (
        "1361",
        "1371",
        "intangibles_137x",
    ),
    "c38d34c71c1403b32c928cfb1c01b821933820bd55f12ef1a66c710f9b4320fc": (
        "1362",
        "1372",
        "intangibles_137x",
    ),
    "2037ccc0a82246b2e9eab9c47cbac6a98cee5cab48085b3abdc4c3301f31a0c4": (
        "1364",
        "1374",
        "intangibles_137x",
    ),
    "bcf45b48a1812f47a515d570a2c83d8d67cd4d3543162bbd975035138a98c36a": (
        "6222",
        "6223",
        "income_6223",
    ),
    "c7a80e1eec429e4e371989fb8ee565a2c8cc471add2bea9d90e3228d659ede39": (
        "719",
        "7194",
        "expense_7194",
    ),
    "aa728a83273792615ac5b20474d58eb2e7710e099f7958b4b2501f01548b8f2a": (
        "94",
        "94-95",
        "group_94_95_heading",
    ),
}

ISSUE_EVIDENCE = {
    "d60ae138d8a99595226c4125e1809f0d67feb6eaa191b70829823e6aba07f8ad": "intangibles_137x",
    "c38d34c71c1403b32c928cfb1c01b821933820bd55f12ef1a66c710f9b4320fc": "intangibles_137x",
    "2037ccc0a82246b2e9eab9c47cbac6a98cee5cab48085b3abdc4c3301f31a0c4": "intangibles_137x",
    "547d3696760dd1ecb48a3623d81ec980d80a3bd70237b3bc113ad77dd16dec78": "income_6223",
    "bcf45b48a1812f47a515d570a2c83d8d67cd4d3543162bbd975035138a98c36a": "income_6223",
    "9fd317e960e16da419c59871a787ac8d12bb17a70c003bc59ac71321683fb958": "expense_7194",
    "c7a80e1eec429e4e371989fb8ee565a2c8cc471add2bea9d90e3228d659ede39": "expense_7194",
    "b993b9409565be78850e83b65603cc178219984e91ef8da9c636ba3f499e236a": "group_94_95_accounts",
    "a0b89a1816fbac5616ff71ca6dada087ab549ba7cae00c177dda83f7783497a3": "group_94_95_accounts",
    "ebdbbb68fb59b7102e91e69317da2e7e15d7a26752ad5664e4c148c84db711e4": "group_94_95_accounts",
    "e5f8d5c192d824f8b0e987c8cf56e6fca4c106def680a510fd6b05474730e75a": "group_94_95_accounts",
}

FIRST_ORDER_POLICY_FALLBACKS = {
    "171": "both",
    "331": "both",
}


class H3PacketError(ValueError):
    """Raised when source evidence or the review packet contract drifts."""


class _TextCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise H3PacketError(message)


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _normalized_html_text(fragment: str) -> str:
    parser = _TextCollector()
    parser.feed(fragment)
    return re.sub(r"\s+", " ", "".join(parser.parts).replace("\u00a0", " ")).strip()


def source_lines(source_html: str) -> list[dict[str, Any]]:
    return [
        {
            "line": line_number,
            "text": text,
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
        for line_number, fragment in enumerate(source_html.splitlines(), start=1)
        if (text := _normalized_html_text(fragment))
    ]


def verify_corroboration(lines: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_hash: dict[str, list[dict[str, Any]]] = {}
    for item in lines:
        by_hash.setdefault(str(item["sha256"]), []).append(item)
    result: dict[str, dict[str, Any]] = {}
    for evidence_key, paragraph_hash in CORROBORATION_PARAGRAPHS.items():
        matches = by_hash.get(paragraph_hash, [])
        _require(len(matches) == 1, f"official corroboration paragraph {evidence_key!r} is missing or ambiguous")
        result[evidence_key] = matches[0]
    return result


def _evidence_ref(evidence: dict[str, dict[str, Any]], key: str) -> str:
    item = evidence[key]
    return f"arlis:line={item['line']};sha256={item['sha256']}"


def _append_text(current: str, addition: str, *, separator: str = " | ") -> str:
    if not addition:
        return current
    return addition if not current else f"{current}{separator}{addition}"


def apply_structural_corrections(
    rows: list[dict[str, str]], evidence: dict[str, dict[str, Any]]
) -> list[dict[str, str]]:
    by_id = {row["candidate_row_id"]: row for row in rows}
    _require(len(by_id) == len(rows), "candidate_row_id values are not unique")
    changes: list[dict[str, str]] = []

    for candidate_id, (old_code, new_code, evidence_key) in CODE_CORRECTIONS.items():
        _require(candidate_id in by_id, f"expected correction candidate {candidate_id} is missing")
        row = by_id[candidate_id]
        _require(row["account_code"] == old_code, f"correction source code drifted for {candidate_id}")
        row["account_code"] = new_code
        if candidate_id == "aa728a83273792615ac5b20474d58eb2e7710e099f7958b4b2501f01548b8f2a":
            row["account_kind"] = "group_range"
        reference = _evidence_ref(evidence, evidence_key)
        row["instruction_ref"] = _append_text(row.get("instruction_ref", ""), reference)
        row["notes"] = _append_text(
            row.get("notes", ""),
            f"H3 proposal only: official instruction corroborates {old_code} -> {new_code} at {reference}; reviewer must confirm.",
        )
        row["h3_source_correction"] = "yes"
        changes.append(
            {
                "candidate_row_id": candidate_id,
                "field": "account_code",
                "from": old_code,
                "to": new_code,
                "evidence": reference,
            }
        )

    group_reference = _evidence_ref(evidence, "group_94_95_accounts")
    for row in rows:
        if row["account_kind"] == "first_order" and row["parent_code"] == "94" and row["account_code"][:2] in {
            "94",
            "95",
        }:
            row["parent_code"] = "94-95"
            row["instruction_ref"] = _append_text(row.get("instruction_ref", ""), group_reference)
            row["notes"] = _append_text(
                row.get("notes", ""),
                f"H3 proposal only: parent 94 -> 94-95 follows the official instruction at {group_reference}; reviewer must confirm.",
            )
            row["h3_source_correction"] = "yes"
            changes.append(
                {
                    "candidate_row_id": row["candidate_row_id"],
                    "field": "parent_code",
                    "from": "94",
                    "to": "94-95",
                    "evidence": group_reference,
                }
            )

    for candidate_id, evidence_key in ISSUE_EVIDENCE.items():
        _require(candidate_id in by_id, f"expected source-review candidate {candidate_id} is missing")
        row = by_id[candidate_id]
        reference = _evidence_ref(evidence, evidence_key)
        row["notes"] = _append_text(
            row.get("notes", ""),
            f"Source issue disposition is proposed from the official instruction at {reference}; H3 confirmation remains required.",
        )
    return changes


def _normalized_balance_text(value: str) -> str:
    return value.lower().replace("-", "").replace("–", "").replace("—", "")


def _direct_balance(value: str) -> str:
    normalized = _normalized_balance_text(value)
    if re.search(r"հաշիվ[ընը]*\s+ակտիվապասիվային է", normalized) or re.search(
        r"հաշիվ[ընը]*\s+ակտիվ պասիվային է", normalized
    ):
        return "both"
    if re.search(r"հաշիվ[ընը]*\s+ակտիվային է", normalized):
        return "debit"
    if re.search(r"հաշիվ[ընը]*\s+պասիվային է", normalized):
        return "credit"
    return ""


def _subaccount_balance(value: str) -> str:
    normalized = _normalized_balance_text(value)
    if "ակտիվապասիվային հաշիվ" in normalized or "ակտիվ պասիվային հաշիվ" in normalized:
        return "both"
    if "ակտիվային հաշիվ" in normalized:
        return "debit"
    if "պասիվային հաշիվ" in normalized:
        return "credit"
    return ""


def infer_balance_suggestions(
    rows: list[dict[str, str]], lines: list[dict[str, Any]]
) -> dict[str, dict[str, str]]:
    marker_indexes = [index for index, item in enumerate(lines) if SOURCE_INSTRUCTION_MARKER in str(item["text"])]
    _require(len(marker_indexes) == 1, "official instruction section marker is missing or ambiguous")
    heading_re = re.compile(r"^Հաշիվ\s+((?:\d\s*){3})\s*«")
    headings: list[tuple[int, str]] = []
    for index, item in enumerate(lines[marker_indexes[0] :], start=marker_indexes[0]):
        match = heading_re.search(str(item["text"]))
        if match:
            headings.append((index, re.sub(r"\s+", "", match.group(1))))
    heading_by_code = {code: index for index, code in headings}
    _require(len(heading_by_code) == len(headings), "official instruction contains duplicate first-order headings")

    first_order_codes = {row["account_code"] for row in rows if row["account_kind"] == "first_order"}
    second_order_codes = {row["account_code"] for row in rows if row["account_kind"] == "second_order"}
    first_order: dict[str, dict[str, str]] = {}
    second_order: dict[str, dict[str, str]] = {}

    for position, (start_index, code) in enumerate(headings):
        if code not in first_order_codes:
            continue
        end_index = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        section = lines[start_index + 1 : end_index]
        for item in section:
            balance = _direct_balance(str(item["text"]))
            if balance:
                first_order[code] = {
                    "normal_balance": balance,
                    "basis": "official_instruction_direct",
                    "instruction_ref": f"arlis:line={item['line']};sha256={item['sha256']}",
                }
                break

        code_re = re.compile(r"(?<!\d)([1-9]\d{3})\s+«")
        for item in section:
            text = str(item["text"])
            matches = list(code_re.finditer(text))
            for match_index, match in enumerate(matches):
                second_code = match.group(1)
                if second_code not in second_order_codes:
                    continue
                segment_end = matches[match_index + 1].start() if match_index + 1 < len(matches) else len(text)
                balance = _subaccount_balance(text[match.end() : segment_end])
                if not balance:
                    continue
                candidate = {
                    "normal_balance": balance,
                    "basis": "official_instruction_subaccount_direct",
                    "instruction_ref": f"arlis:line={item['line']};sha256={item['sha256']}",
                }
                existing = second_order.get(second_code)
                _require(existing is None or existing == candidate, f"conflicting subaccount balance evidence for {second_code}")
                second_order[second_code] = candidate

    for code in sorted(first_order_codes):
        if code in first_order:
            continue
        child_balances = {
            item["normal_balance"]
            for child_code, item in second_order.items()
            if child_code.startswith(code)
        }
        if child_balances:
            first_order[code] = {
                "normal_balance": "both" if len(child_balances) > 1 else next(iter(child_balances)),
                "basis": "official_instruction_subaccount_composite",
                "instruction_ref": ";".join(
                    sorted(
                        {
                            item["instruction_ref"]
                            for child_code, item in second_order.items()
                            if child_code.startswith(code)
                        }
                    )
                ),
            }
        elif code in FIRST_ORDER_POLICY_FALLBACKS:
            first_order[code] = {
                "normal_balance": FIRST_ORDER_POLICY_FALLBACKS[code],
                "basis": "accounting_policy_fallback_requires_h3",
                "instruction_ref": "",
            }
        elif code.startswith("9"):
            first_order[code] = {
                "normal_balance": "off_balance",
                "basis": "statutory_off_balance_class",
                "instruction_ref": "",
            }
        else:
            raise H3PacketError(f"normal-balance evidence is missing for first-order account {code}")

    suggestions: dict[str, dict[str, str]] = {}
    for row in rows:
        code = row["account_code"]
        kind = row["account_kind"]
        if row["class_code"] == "9":
            item = {
                "normal_balance": "off_balance",
                "basis": "statutory_off_balance_class",
                "instruction_ref": "",
            }
        elif kind in {"class", "group", "group_range"}:
            item = {
                "normal_balance": CLASS_BALANCE[row["class_code"]],
                "basis": "class_default_requires_h3",
                "instruction_ref": "",
            }
        elif kind == "first_order":
            item = first_order[code]
        elif kind == "second_order" and code in second_order:
            item = second_order[code]
        elif kind == "second_order":
            parent = row["parent_code"]
            _require(parent in first_order, f"first-order balance suggestion is missing for parent {parent}")
            parent_item = first_order[parent]
            item = {
                "normal_balance": parent_item["normal_balance"],
                "basis": "inherited_from_first_order_requires_h3",
                "instruction_ref": parent_item["instruction_ref"],
            }
        else:
            raise H3PacketError(f"unsupported account kind {kind!r} for {code}")
        suggestions[row["candidate_row_id"]] = item
    _require(len(suggestions) == len(rows), "normal-balance suggestions do not cover every source row")
    return suggestions


def prepare_rows(
    rows: list[dict[str, str]], lines: list[dict[str, Any]], evidence: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    prepared = [{**row, **{field: "" for field in EXTRA_FIELDNAMES}} for row in rows]
    changes = apply_structural_corrections(prepared, evidence)
    suggestions = infer_balance_suggestions(prepared, lines)
    for row in prepared:
        suggestion = suggestions[row["candidate_row_id"]]
        row["normal_balance"] = suggestion["normal_balance"]
        row["review_status"] = PENDING_STATUS
        row["h3_suggestion_basis"] = suggestion["basis"]
        row["instruction_ref"] = _append_text(row.get("instruction_ref", ""), suggestion["instruction_ref"])
        row.setdefault("h3_source_correction", "")
    return prepared, changes


def _csv_bytes(fieldnames: list[str], rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def _write_new(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    candidate = path.expanduser().absolute()
    candidate.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent = candidate.parent.lstat()
    _require(
        stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.getuid()
        and not stat.S_IMODE(parent.st_mode) & 0o022,
        f"unsafe output parent: {candidate.parent}",
    )
    _require(not candidate.exists() and not candidate.is_symlink(), f"output already exists: {candidate}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(candidate, flags, mode)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(candidate, mode)
    except Exception:
        candidate.unlink(missing_ok=True)
        raise


def build_packet(
    *,
    candidate_csv: Path,
    candidate_manifest: Path,
    source_html: Path,
    output_csv: Path,
    receipt_path: Path,
) -> dict[str, Any]:
    manifest = json.loads(candidate_manifest.read_text(encoding="utf-8"))
    _require(isinstance(manifest, dict), "candidate manifest must contain an object")
    _require(manifest.get("source_act_number") == SOURCE_ACT, "candidate manifest source act drifted")
    _require(manifest.get("version_code") == SOURCE_VERSION, "candidate manifest version drifted")
    _require(manifest.get("candidate_csv_sha256") == sha256_file(candidate_csv), "candidate CSV hash differs")
    _require(manifest.get("promotion_status", "").startswith("blocked_"), "candidate is not fail-closed")

    source_payload = source_html.read_bytes()
    _require(0 < len(source_payload) <= MAX_INPUT_BYTES, "official source size is invalid")
    source_sha256 = _sha256_bytes(source_payload)
    _require(manifest.get("input_sha256") == source_sha256, "official source hash differs from manifest")
    source_text = source_payload.decode("utf-8")
    lines = source_lines(source_text)
    evidence = verify_corroboration(lines)

    rows = read_rows(candidate_csv, require_provenance=True)
    _require(len(rows) == manifest.get("candidate_row_count") == 961, "candidate row count differs")
    _require(len({row["candidate_row_id"] for row in rows}) == len(rows), "candidate IDs are duplicated")
    _require({row["source_document_sha256"] for row in rows} == {source_sha256}, "row source hashes differ")

    prepared, changes = prepare_rows(rows, lines, evidence)
    structural = validate_rows(
        prepared,
        require_provenance=True,
        require_review_fields=True,
    )
    _require(structural["status"] == "valid", f"pre-review structure is invalid: {structural['error_counts']}")
    promotion_probe = validate_rows(
        prepared,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    _require(
        promotion_probe["error_counts"] == {"not_approved": len(prepared)},
        f"pre-review promotion boundary drifted: {promotion_probe['error_counts']}",
    )

    original_fields = list(rows[0])
    output_payload = _csv_bytes([*original_fields, *EXTRA_FIELDNAMES], prepared)
    receipt = {
        "schema_version": 1,
        "status": "PENDING_H3_ACCOUNTANT_REVIEW",
        "release_effect": "HOLD",
        "product": PRODUCT,
        "gate": "ARLIS_39N_COA_H3",
        "source_document_sha256": source_sha256,
        "candidate_manifest_sha256": sha256_file(candidate_manifest),
        "candidate_csv_sha256": sha256_file(candidate_csv),
        "pre_review_csv_sha256": _sha256_bytes(output_payload),
        "row_count": len(prepared),
        "unique_account_code_count": structural["unique_account_code_count"],
        "source_review_item_count": len(ISSUE_EVIDENCE),
        "source_correction_count": len(changes),
        "normal_balance_suggestion_counts": dict(sorted(Counter(row["normal_balance"] for row in prepared).items())),
        "suggestion_basis_counts": dict(sorted(Counter(row["h3_suggestion_basis"] for row in prepared).items())),
        "promotion_probe_error_counts": promotion_probe["error_counts"],
        "promotion_authorized": False,
        "native_odoo_accounting_authorized": False,
        "ai_pre_review_is_h3_approval": False,
        "provenance": "Generated by AI from exact official-source evidence; every accounting-policy decision remains pending H3 review.",
        "corroboration": {
            key: {"line": item["line"], "sha256": item["sha256"]} for key, item in sorted(evidence.items())
        },
        "changes": changes,
    }
    _write_new(output_csv, output_payload)
    try:
        _write_new(receipt_path, canonical_json(receipt))
    except Exception:
        output_csv.expanduser().absolute().unlink(missing_ok=True)
        raise
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--candidate-csv",
        type=Path,
        default=ROOT / "data/processed/arlis_39n_coa_candidate.csv",
    )
    parser.add_argument(
        "--candidate-manifest",
        type=Path,
        default=ROOT / "data/processed/arlis_39n_coa_candidate_manifest.json",
    )
    parser.add_argument("--source-html", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        receipt = build_packet(
            candidate_csv=args.candidate_csv,
            candidate_manifest=args.candidate_manifest,
            source_html=args.source_html,
            output_csv=args.output_csv,
            receipt_path=args.receipt,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, H3PacketError) as exc:
        print(f"[arlis-coa-h3] FAIL: {exc}")
        return 1
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

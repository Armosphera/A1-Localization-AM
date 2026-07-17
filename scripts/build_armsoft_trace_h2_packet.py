#!/usr/bin/env python3
"""Build and validate the exact bilingual H2 packet for Armsoft traceability."""

from __future__ import annotations

import argparse
import ast
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validate_translations import parse_po, validate_po  # noqa: E402

ADDON = ROOT / "addons_a1/a1_suite_armsoft_trace"
POT_PATH = ADDON / "i18n/a1_suite_armsoft_trace.pot"
CATALOG_PATHS = {"hy": ADDON / "i18n/hy.po", "ru": ADDON / "i18n/ru.po"}
MANIFEST_PATH = ROOT / "data/review/armsoft_trace_h2_manifest.json"
REVIEW_CSV_PATH = ROOT / "data/review/armsoft_trace_h2_review.csv"
SIGNOFF_TEMPLATE_PATH = ROOT / "data/review/armsoft_trace_h2_signoff_template.json"
LANGUAGE_NAMES = {"hy": "Armenian", "ru": "Russian"}
LANGUAGE_SCRIPTS = {"hy": re.compile(r"[\u0531-\u0586]"), "ru": re.compile(r"[А-Яа-яЁё]")}
FORBIDDEN_MARKETING = ("A1 Suite by Odoo", "A1 Sol by Odoo", "Odoo Enterprise")
CSV_FIELDS = (
    "item_id",
    "module",
    "module_version",
    "language",
    "language_name",
    "source",
    "candidate_translation",
    "occurrences",
    "source_sha256",
    "translation_sha256",
    "review_status",
    "corrected_translation",
    "reviewer_comment",
)
STATIC_CSV_FIELDS = CSV_FIELDS[:10]
MAX_REVIEW_BYTES = 2 * 1024 * 1024


class H2PacketError(ValueError):
    """Raised when the bilingual review packet cannot be reproduced safely."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def canonical_bytes(value: Any) -> bytes:
    return (canonical_json(value) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise H2PacketError(message)


def _module_version(addon: Path) -> str:
    try:
        manifest = ast.literal_eval((addon / "__manifest__.py").read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError) as exc:
        raise H2PacketError("Armsoft trace manifest cannot be parsed") from exc
    version = manifest.get("version") if isinstance(manifest, dict) else None
    _require(isinstance(version, str) and version == "19.0.0.1.0", "Armsoft trace version drift")
    return version


def _blocks(path: Path) -> list[str]:
    return [block for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")) if "msgid " in block]


def _po_value(block: str, field: str) -> str | None:
    lines = block.splitlines()
    for index, line in enumerate(lines):
        prefix = f"{field} "
        if not line.startswith(prefix):
            continue
        chunks = [line[len(prefix) :]]
        for continuation in lines[index + 1 :]:
            if not continuation.startswith('"'):
                break
            chunks.append(continuation)
        try:
            return "".join(ast.literal_eval(chunk) for chunk in chunks)
        except (SyntaxError, ValueError) as exc:
            raise H2PacketError(f"PO field {field} cannot be decoded") from exc
    return None


def _occurrences(path: Path) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for block in _blocks(path):
        msgid = _po_value(block, "msgid")
        if not msgid:
            continue
        references: set[str] = set()
        for line in block.splitlines():
            if line.startswith("#:"):
                references.update(item for item in line[2:].strip().split() if item)
        _require(msgid not in result, f"duplicate POT identity: {msgid!r}")
        _require(bool(references), f"POT identity has no occurrence: {msgid!r}")
        result[msgid] = sorted(references)
    return result


def _catalog_metadata(path: Path) -> dict[str, str]:
    raw = path.read_text(encoding="utf-8")
    header = raw.split("\n\n", 1)[0]
    metadata: dict[str, str] = {}
    for quoted in re.findall(r'^"(.*)"$', header, flags=re.MULTILINE):
        try:
            line = ast.literal_eval(f'"{quoted}"')
        except (SyntaxError, ValueError) as exc:
            raise H2PacketError(f"{path}: invalid catalog header") from exc
        line = line.rstrip("\n")
        if ": " in line:
            key, value = line.split(": ", 1)
            metadata[key] = value
    return metadata


def _catalog_entries(path: Path, *, language: str, source_ids: set[str]) -> dict[str, str]:
    parsed = parse_po(path)
    identities = [entry.msgid for entry in parsed]
    _require(len(identities) == len(set(identities)), f"{language} catalog contains duplicate identities")
    _require(set(identities) == source_ids, f"{language} catalog source set differs from POT")
    metadata = _catalog_metadata(path)
    _require(metadata.get("Language") == language, f"{language} catalog metadata differs")
    issues = validate_po(path, allow_empty=False)
    blocking = [issue for issue in issues if issue.severity == "blocking"]
    _require(not blocking, f"{language} catalog has {len(blocking)} blocking QA issue(s)")
    translations: dict[str, str] = {}
    for entry in parsed:
        _require(not entry.fuzzy, f"{language} catalog contains fuzzy translation: {entry.msgid!r}")
        translation = entry.msgstr.strip()
        _require(bool(translation), f"{language} catalog contains empty translation: {entry.msgid!r}")
        _require(translation.casefold() != entry.msgid.casefold(), f"{language} translation equals source: {entry.msgid!r}")
        _require(bool(LANGUAGE_SCRIPTS[language].search(translation)), f"{language} translation lacks expected script: {entry.msgid!r}")
        _require(not any(term.casefold() in translation.casefold() for term in FORBIDDEN_MARKETING), f"{language} translation contains prohibited product wording: {entry.msgid!r}")
        _require(not any(ord(character) < 32 and character not in "\n\t" for character in translation), f"{language} translation contains a control character: {entry.msgid!r}")
        translations[entry.msgid] = translation
    return translations


def build_packet(*, addon: Path = ADDON) -> tuple[list[dict[str, str]], dict[str, Any], bytes, bytes]:
    pot_path = addon / "i18n/a1_suite_armsoft_trace.pot"
    catalog_paths = {language: addon / f"i18n/{language}.po" for language in LANGUAGE_NAMES}
    version = _module_version(addon)
    source_entries = parse_po(pot_path)
    source_ids = [entry.msgid for entry in source_entries]
    _require(source_ids and len(source_ids) == len(set(source_ids)), "POT identities are empty or duplicated")
    occurrences = _occurrences(pot_path)
    _require(set(source_ids) == set(occurrences), "POT occurrences differ from source identities")
    items: list[dict[str, str]] = []
    catalogs: list[dict[str, Any]] = []
    for language, language_name in LANGUAGE_NAMES.items():
        path = catalog_paths[language]
        translations = _catalog_entries(path, language=language, source_ids=set(source_ids))
        for msgid in source_ids:
            translation = translations[msgid]
            identity = {
                "module": addon.name,
                "module_version": version,
                "language": language,
                "source": msgid,
                "candidate_translation": translation,
            }
            items.append(
                {
                    "item_id": sha256_bytes(canonical_bytes(identity)),
                    **identity,
                    "language_name": language_name,
                    "occurrences": "\n".join(occurrences[msgid]),
                    "source_sha256": sha256_bytes(msgid.encode("utf-8")),
                    "translation_sha256": sha256_bytes(translation.encode("utf-8")),
                    "review_status": "Pending H2",
                    "corrected_translation": "",
                    "reviewer_comment": "",
                }
            )
        catalogs.append(
            {
                "language": language,
                "entries": len(source_ids),
                "pot": pot_path.relative_to(ROOT).as_posix(),
                "pot_sha256": sha256_file(pot_path),
                "po": path.relative_to(ROOT).as_posix(),
                "po_sha256": sha256_file(path),
            }
        )
    items.sort(key=lambda item: (item["language"], item["source"], item["item_id"]))
    review_stream = io.StringIO(newline="")
    writer = csv.DictWriter(review_stream, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(items)
    review_bytes = review_stream.getvalue().encode("utf-8")
    item_set_sha256 = sha256_bytes(canonical_bytes(items))
    catalog_set_sha256 = sha256_bytes(canonical_bytes(catalogs))
    signoff_template = {
        "schema_version": 1,
        "gate": "H2",
        "scope": "a1_suite_armsoft_trace Armenian and Russian catalogs",
        "catalog_set_sha256": catalog_set_sha256,
        "item_set_sha256": item_set_sha256,
        "base_review_csv_sha256": sha256_bytes(review_bytes),
        "reviewed_csv_sha256": "",
        "armenian": {
            "reviewer": "",
            "qualification": "",
            "review_date": "",
            "decision": "",
            "evidence": "",
        },
        "russian": {
            "reviewer": "",
            "qualification": "",
            "review_date": "",
            "decision": "",
            "evidence": "",
        },
    }
    signoff_bytes = canonical_bytes(signoff_template)
    language_counts = {
        language: sum(item["language"] == language for item in items) for language in LANGUAGE_NAMES
    }
    manifest = {
        "schema_version": 1,
        "status": "PENDING_H2",
        "release_effect": "HOLD",
        "human_review_required": True,
        "module": addon.name,
        "module_version": version,
        "catalogs": catalogs,
        "catalog_set_sha256": catalog_set_sha256,
        "item_count": len(items),
        "language_counts": language_counts,
        "item_set_sha256": item_set_sha256,
        "review_csv": REVIEW_CSV_PATH.relative_to(ROOT).as_posix(),
        "review_csv_sha256": sha256_bytes(review_bytes),
        "signoff_template": SIGNOFF_TEMPLATE_PATH.relative_to(ROOT).as_posix(),
        "signoff_template_sha256": sha256_bytes(signoff_bytes),
        "automated_qa": {
            "status": "PASS_AUTOMATED_NOT_HUMAN",
            "pot_po_identity": True,
            "no_duplicate_identities": True,
            "no_empty_or_fuzzy": True,
            "placeholder_and_markup_integrity": True,
            "language_script_present": True,
            "no_source_identical_ui": True,
            "prohibited_product_wording_absent": True,
        },
    }
    return items, manifest, review_bytes, signoff_bytes


def expected_files() -> dict[Path, bytes]:
    _items, manifest, review_bytes, signoff_bytes = build_packet()
    return {
        MANIFEST_PATH: json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n",
        REVIEW_CSV_PATH: review_bytes,
        SIGNOFF_TEMPLATE_PATH: signoff_bytes,
    }


def write_packet() -> dict[str, Any]:
    files = expected_files()
    for path, payload in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    return build_packet()[1]


def check_packet() -> dict[str, Any]:
    files = expected_files()
    for path, expected in files.items():
        try:
            actual = path.read_bytes()
        except OSError as exc:
            raise H2PacketError(f"committed H2 artifact is missing: {path.relative_to(ROOT)}") from exc
        _require(actual == expected, f"committed H2 artifact drifted: {path.relative_to(ROOT)}")
    return build_packet()[1]


def _strict_json(path: Path, *, maximum: int = MAX_REVIEW_BYTES) -> dict[str, Any]:
    raw = path.read_bytes()
    _require(0 < len(raw) <= maximum, f"review evidence size is invalid: {path}")
    seen_duplicate = False

    def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        nonlocal seen_duplicate
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                seen_duplicate = True
            result[key] = value
        return result

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise H2PacketError(f"review signoff cannot be parsed: {path}") from exc
    _require(not seen_duplicate and isinstance(value, dict), "review signoff JSON shape is invalid")
    return value


def _review_rows(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    _require(0 < len(raw) <= MAX_REVIEW_BYTES, "reviewed H2 CSV size is invalid")
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        _require(tuple(reader.fieldnames or ()) == CSV_FIELDS, "reviewed H2 CSV columns drifted")
        rows = [{key: value or "" for key, value in row.items()} for row in reader]
    except (UnicodeError, csv.Error) as exc:
        raise H2PacketError("reviewed H2 CSV cannot be parsed") from exc
    return rows


def _review_date(value: Any, *, language: str) -> str:
    _require(isinstance(value, str), f"{language} review date is invalid")
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError as exc:
        raise H2PacketError(f"{language} review date must be YYYY-MM-DD") from exc
    _require(parsed <= dt.date.today(), f"{language} review date is in the future")
    return parsed.isoformat()


def validate_reviewed(reviewed_csv: Path, signoff_path: Path) -> dict[str, Any]:
    manifest = check_packet()
    expected_items, _manifest, _review_bytes, _signoff_bytes = build_packet()
    rows = _review_rows(reviewed_csv)
    _require(len(rows) == len(expected_items), "reviewed H2 row count drifted")
    expected_by_id = {item["item_id"]: item for item in expected_items}
    _require(len(expected_by_id) == len(expected_items), "current H2 item identities are duplicated")
    seen: set[str] = set()
    for row in rows:
        item_id = row["item_id"]
        expected = expected_by_id.get(item_id)
        _require(expected is not None, "reviewed H2 row is outside the current packet")
        _require(item_id not in seen, "reviewed H2 row is duplicated")
        seen.add(item_id)
        _require(
            all(row[field] == expected[field] for field in STATIC_CSV_FIELDS),
            f"reviewed H2 source data drifted: {item_id}",
        )
        _require(row["review_status"] == "Approved", f"H2 row is not approved: {item_id}")
        _require(not row["corrected_translation"].strip(), f"H2 correction requires catalog update: {item_id}")
    _require(seen == set(expected_by_id), "reviewed H2 coverage is incomplete")
    signoff = _strict_json(signoff_path)
    expected_keys = {
        "schema_version",
        "gate",
        "scope",
        "catalog_set_sha256",
        "item_set_sha256",
        "base_review_csv_sha256",
        "reviewed_csv_sha256",
        "armenian",
        "russian",
    }
    _require(set(signoff) == expected_keys, "H2 signoff fields drifted")
    _require(
        signoff["schema_version"] == 1
        and signoff["gate"] == "H2"
        and signoff["scope"] == "a1_suite_armsoft_trace Armenian and Russian catalogs"
        and signoff["catalog_set_sha256"] == manifest["catalog_set_sha256"]
        and signoff["item_set_sha256"] == manifest["item_set_sha256"]
        and signoff["base_review_csv_sha256"] == manifest["review_csv_sha256"]
        and signoff["reviewed_csv_sha256"] == sha256_file(reviewed_csv),
        "H2 signoff is not bound to the current reviewed packet",
    )
    reviewer_summary: dict[str, dict[str, str]] = {}
    for key, language in (("armenian", "Armenian"), ("russian", "Russian")):
        record = signoff[key]
        required = {"reviewer", "qualification", "review_date", "decision", "evidence"}
        _require(isinstance(record, dict) and set(record) == required, f"{language} signoff fields drifted")
        _require(
            all(isinstance(record[field], str) and record[field].strip() for field in required),
            f"{language} reviewer evidence is incomplete",
        )
        _require(record["decision"] == "APPROVE_H2", f"{language} H2 is not approved")
        reviewer_summary[key] = {
            "reviewer": record["reviewer"].strip(),
            "qualification": record["qualification"].strip(),
            "review_date": _review_date(record["review_date"], language=language),
            "decision": record["decision"],
            "evidence": record["evidence"].strip(),
        }
    return {
        "schema_version": 1,
        "gate": "ARMSOFT_TRACE_H2",
        "status": "PASS_H2_REVIEW",
        "scope": signoff["scope"],
        "module": manifest["module"],
        "module_version": manifest["module_version"],
        "catalog_set_sha256": manifest["catalog_set_sha256"],
        "item_set_sha256": manifest["item_set_sha256"],
        "reviewed_csv_sha256": sha256_file(reviewed_csv),
        "approved_items": len(rows),
        "language_counts": manifest["language_counts"],
        "automated_qa_status": manifest["automated_qa"]["status"],
        "human_reviewers": reviewer_summary,
        "production_translation_approved": True,
    }


def _write_owner_receipt(path: Path, receipt: dict[str, Any]) -> Path:
    candidate = path.expanduser().absolute()
    _require(candidate.is_absolute(), "H2 receipt path must be absolute")
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise H2PacketError("H2 receipt parent cannot be inspected") from exc
    _require(
        not candidate.exists()
        and not candidate.is_symlink()
        and stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.getuid()
        and not stat.S_IMODE(parent.st_mode) & 0o077,
        "H2 receipt requires a new file in an owner-only directory",
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(canonical_bytes(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise H2PacketError("H2 receipt cannot be written") from exc
    return candidate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="write the deterministic unsigned H2 packet")
    commands.add_parser("check", help="verify the committed packet against current catalogs")
    reviewed = commands.add_parser("validate-reviewed", help="validate a completed packet and emit owner-only evidence")
    reviewed.add_argument("--reviewed-csv", required=True, type=Path)
    reviewed.add_argument("--signoff", required=True, type=Path)
    reviewed.add_argument("--receipt", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "build":
            manifest = write_packet()
            print(f"[armsoft-h2] WROTE items={manifest['item_count']} status={manifest['status']}")
        elif arguments.command == "check":
            manifest = check_packet()
            print(f"[armsoft-h2] PASS items={manifest['item_count']} status={manifest['status']}")
        else:
            receipt = validate_reviewed(arguments.reviewed_csv, arguments.signoff)
            output = _write_owner_receipt(arguments.receipt, receipt)
            print(f"[armsoft-h2] PASS receipt_sha256={sha256_file(output)}")
        return 0
    except (H2PacketError, OSError, UnicodeError) as exc:
        print(f"[armsoft-h2] FAIL {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate the approved A1 Suite public identity and historical exceptions."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

POLICY_RELATIVE_PATH = Path("data/governance/product_identity.json")
POLICY_KEYS = {
    "excluded_directories",
    "historical_literal_paths",
    "literal_definition_paths",
    "product_name",
    "prohibited_public_labels",
    "public_attribution",
    "required_identity_paths",
    "scan_extensionless_files",
    "scan_extensions",
    "schema_version",
    "upstream_product",
}


class ProductIdentityError(ValueError):
    """Raised when an active product-identity surface is unsafe or ambiguous."""


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProductIdentityError("product identity policy contains a duplicate JSON key")
        result[key] = value
    return result


def _load_policy(root: Path) -> dict[str, Any]:
    path = root / POLICY_RELATIVE_PATH
    try:
        policy = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except ProductIdentityError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProductIdentityError("product identity policy cannot be loaded") from exc
    if not isinstance(policy, dict) or set(policy) != POLICY_KEYS:
        raise ProductIdentityError("product identity policy shape is invalid")
    scalar_fields = ("product_name", "public_attribution", "upstream_product")
    if (
        type(policy["schema_version"]) is not int
        or policy["schema_version"] != 1
        or any(not isinstance(policy[field], str) or not policy[field].strip() for field in scalar_fields)
    ):
        raise ProductIdentityError("product identity policy header is invalid")
    list_fields = (
        "excluded_directories",
        "literal_definition_paths",
        "prohibited_public_labels",
        "required_identity_paths",
        "scan_extensionless_files",
        "scan_extensions",
    )
    for field in list_fields:
        values = policy[field]
        if (
            not isinstance(values, list)
            or not values
            or any(not isinstance(value, str) or not value.strip() for value in values)
            or len(values) != len(set(values))
        ):
            raise ProductIdentityError(f"product identity policy field is invalid: {field}")
    if not isinstance(policy["historical_literal_paths"], dict):
        raise ProductIdentityError("historical product identity paths are invalid")
    prohibited = [value.casefold() for value in policy["prohibited_public_labels"]]
    if len(prohibited) != len(set(prohibited)) or any(
        label in policy["public_attribution"].casefold() for label in prohibited
    ):
        raise ProductIdentityError("canonical product identity conflicts with a prohibited label")
    return policy


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _relative_files(root: Path, policy: dict[str, Any]) -> list[Path]:
    excluded = set(policy["excluded_directories"])
    extensions = set(policy["scan_extensions"])
    extensionless = set(policy["scan_extensionless_files"])
    files: list[Path] = []
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if any(part in excluded for part in relative.parts) or not path.is_file():
            continue
        if path.suffix in extensions or relative.as_posix() in extensionless:
            files.append(path)
    return sorted(files, key=lambda value: value.relative_to(root).as_posix())


def validate(root: Path) -> dict[str, Any]:
    root = root.expanduser().resolve()
    policy = _load_policy(root)
    prohibited = tuple(policy["prohibited_public_labels"])
    prohibited_folded = tuple(label.casefold() for label in prohibited)
    historical = policy["historical_literal_paths"]
    definitions = set(policy["literal_definition_paths"])

    for relative, record in historical.items():
        if (
            not isinstance(relative, str)
            or not isinstance(record, dict)
            or set(record) != {"reason", "sha256"}
            or not isinstance(record["reason"], str)
            or not record["reason"].strip()
            or not isinstance(record["sha256"], str)
            or len(record["sha256"]) != 64
        ):
            raise ProductIdentityError(f"historical identity record is invalid: {relative}")
        path = root / relative
        if not path.is_file() or path.is_symlink() or _sha256(path) != record["sha256"]:
            raise ProductIdentityError(f"historical identity artifact changed: {relative}")
        text = path.read_text(encoding="utf-8")
        if not any(label in text.casefold() for label in prohibited_folded):
            raise ProductIdentityError(f"historical identity exception is no longer needed: {relative}")

    for relative in definitions:
        path = root / relative
        if not path.is_file() or path.is_symlink():
            raise ProductIdentityError(f"product identity literal definition is missing: {relative}")

    scanned = 0
    for path in _relative_files(root, policy):
        relative = path.relative_to(root).as_posix()
        if relative in historical or relative in definitions:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeError as exc:
            raise ProductIdentityError(f"product identity surface is not UTF-8: {relative}") from exc
        scanned += 1
        folded = text.casefold()
        hits = [label for label, candidate in zip(prohibited, prohibited_folded, strict=True) if candidate in folded]
        if hits:
            raise ProductIdentityError(
                f"prohibited public product label in {relative}: {', '.join(hits)}"
            )

    required = policy["required_identity_paths"]
    for relative in required:
        path = root / relative
        if not path.is_file() or path.is_symlink():
            raise ProductIdentityError(f"required product identity surface is missing: {relative}")
        if policy["public_attribution"] not in path.read_text(encoding="utf-8"):
            raise ProductIdentityError(f"approved product attribution is missing: {relative}")

    return {
        "historical_artifacts": len(historical),
        "product_name": policy["product_name"],
        "public_attribution": policy["public_attribution"],
        "required_surfaces": len(required),
        "scanned_files": scanned,
        "status": "PASS_PRODUCT_IDENTITY",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    arguments = parser.parse_args(argv)
    try:
        result = validate(arguments.root)
    except (OSError, ProductIdentityError) as exc:
        print(f"[A1] Product identity validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

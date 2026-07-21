#!/usr/bin/env python3
"""Build and validate value-free Armenian translation runtime evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("data/evidence/translation_runtime/translation_runtime_certification_v1.json")
DEFAULT_CODE_REPORT = Path("i18n/.runtime-code-report.json")
DEFAULT_ROUNDTRIP_REPORT = Path("i18n/.runtime/roundtrip.json")
TOOLCHAIN_FILES = (
    "scripts/exact_translation_graph.py",
    "scripts/install_translation_overlays.py",
    "scripts/verify_odoo_code_translations.py",
    "scripts/import_translation_overlays.sh",
    "scripts/validate_translation_roundtrip.py",
    "scripts/certify_translation_runtime.sh",
    "scripts/translation_runtime_evidence.py",
    "packaging/odoo/Dockerfile.translation-runtime",
    "packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml",
    "packaging/odoo_runtime_uat/docker-compose.translation-export.yml",
    "packaging/odoo_runtime_uat/docker-compose.translation-runtime.yml",
    "packaging/odoo_runtime_uat/odoo-runtime-translation.conf",
)
IMAGE_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]*:[a-z0-9._-]+@sha256:[0-9a-f]{64}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class TranslationRuntimeEvidenceError(RuntimeError):
    """Raised when translation runtime evidence is absent or inconsistent."""


def canonical_json(payload: object) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_object(path: Path, label: str) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationRuntimeEvidenceError(f"{label}_unreadable") from exc
    if not isinstance(payload, dict):
        raise TranslationRuntimeEvidenceError(f"{label}_invalid")
    return payload


def _path(root: Path, path: Path) -> Path:
    return path if path.is_absolute() else root / path


def _require_sha256(value: object, code: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise TranslationRuntimeEvidenceError(code)
    return value


def _require_nonnegative_int(value: object, code: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise TranslationRuntimeEvidenceError(code)
    return value


def release_images(root: Path) -> dict[str, str]:
    matrix = _load_object(root / "data/governance/odoo_install_matrix_v0.8.json", "install_matrix")
    runtime = matrix.get("optional_docker_runtime")
    if not isinstance(runtime, dict):
        raise TranslationRuntimeEvidenceError("install_matrix_runtime_invalid")
    images: dict[str, str] = {}
    for key, prefix in (("odoo_image", "odoo:19@"), ("postgres_image", "postgres:16.14@")):
        value = runtime.get(key)
        if not isinstance(value, str) or not IMAGE_RE.fullmatch(value) or not value.startswith(prefix):
            raise TranslationRuntimeEvidenceError(f"{key}_not_exactly_pinned")
        images["odoo" if key == "odoo_image" else "postgres"] = value
    return images


def check_runtime_images(root: Path, *, odoo_image: str, postgres_image: str) -> dict[str, str]:
    expected = release_images(root)
    observed = {"odoo": odoo_image, "postgres": postgres_image}
    if observed != expected:
        raise TranslationRuntimeEvidenceError("runtime_image_tuple_mismatch")
    return expected


def _translation_state(root: Path) -> dict[str, Any]:
    coverage_path = root / "i18n/coverage.json"
    inventory_path = root / "i18n/exact_pot/inventory.json"
    overlay_inventory_path = root / "i18n/overlays/inventory.json"
    h2_path = root / "data/review/translation_h2_completion.json"
    coverage = _load_object(coverage_path, "coverage")
    inventory = _load_object(inventory_path, "source_inventory")
    overlay_inventory = _load_object(overlay_inventory_path, "overlay_inventory")
    h2 = _load_object(h2_path, "h2_completion")
    totals = coverage.get("totals")
    if not isinstance(totals, dict):
        raise TranslationRuntimeEvidenceError("coverage_totals_invalid")

    graph_sha256 = _require_sha256(coverage.get("graph_sha256"), "coverage_graph_invalid")
    installed_modules_sha256 = _require_sha256(coverage.get("installed_modules_sha256"), "coverage_modules_invalid")
    modules = _require_nonnegative_int(totals.get("modules"), "coverage_module_count_invalid")
    terms = _require_nonnegative_int(totals.get("terms"), "coverage_term_count_invalid")
    translated = _require_nonnegative_int(totals.get("translated"), "coverage_translated_count_invalid")
    review_pending = _require_nonnegative_int(coverage.get("review_pending"), "coverage_review_pending_invalid")
    source_inventory_sha256 = sha256_file(inventory_path)
    if (
        modules == 0
        or terms == 0
        or terms != translated
        or coverage.get("production_ready") is not True
        or review_pending != 0
        or coverage.get("source_inventory_sha256") != source_inventory_sha256
        or inventory.get("graph_sha256") != graph_sha256
        or inventory.get("installed_modules_sha256") != installed_modules_sha256
        or overlay_inventory != coverage
    ):
        raise TranslationRuntimeEvidenceError("translation_graph_not_release_ready")
    if (
        h2.get("status") != "PASS_H2_COMPLETE"
        or h2.get("graph_sha256") != graph_sha256
        or h2.get("exact_graph_review_pending_occurrences") != 0
        or h2.get("production_translation_approved") is not True
    ):
        raise TranslationRuntimeEvidenceError("h2_completion_not_bound")

    return {
        "coverage_sha256": sha256_file(coverage_path),
        "graph_sha256": graph_sha256,
        "h2_completion_sha256": sha256_file(h2_path),
        "h2_total_approved_decisions": _require_nonnegative_int(
            h2.get("total_approved_decisions"), "h2_decisions_invalid"
        ),
        "h2_total_approved_occurrences": _require_nonnegative_int(
            h2.get("total_approved_occurrences"), "h2_occurrences_invalid"
        ),
        "installed_modules_sha256": installed_modules_sha256,
        "modules": modules,
        "overlay_inventory_sha256": sha256_file(overlay_inventory_path),
        "review_pending": review_pending,
        "source_inventory_sha256": source_inventory_sha256,
        "terms": terms,
        "translated": translated,
    }


def _toolchain(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for relative in TOOLCHAIN_FILES:
        path = root / relative
        try:
            result[relative] = sha256_file(path)
        except OSError as exc:
            raise TranslationRuntimeEvidenceError(f"toolchain_file_missing:{relative}") from exc
    return result


def _runtime_state(root: Path, *, code_report_path: Path, roundtrip_report_path: Path) -> dict[str, Any]:
    translation = _translation_state(root)
    code_path = _path(root, code_report_path)
    roundtrip_path = _path(root, roundtrip_report_path)
    code = _load_object(code_path, "code_report")
    roundtrip = _load_object(roundtrip_path, "roundtrip_report")
    expected_identity = (
        translation["graph_sha256"],
        translation["installed_modules_sha256"],
    )
    if (
        (code.get("graph_sha256"), code.get("installed_modules_sha256")) != expected_identity
        or (roundtrip.get("graph_sha256"), roundtrip.get("installed_modules_sha256")) != expected_identity
        or code.get("ok") is not True
        or code.get("issues") != []
        or roundtrip.get("ok") is not True
        or roundtrip.get("issues") != []
    ):
        raise TranslationRuntimeEvidenceError("runtime_report_not_bound_or_clean")
    python_entries = _require_nonnegative_int(code.get("python_entries"), "runtime_python_count_invalid")
    javascript_entries = _require_nonnegative_int(code.get("javascript_entries"), "runtime_javascript_count_invalid")
    modules = _require_nonnegative_int(roundtrip.get("modules"), "roundtrip_modules_invalid")
    expected_entries = _require_nonnegative_int(roundtrip.get("expected_entries"), "roundtrip_expected_count_invalid")
    compared_entries = _require_nonnegative_int(roundtrip.get("compared_entries"), "roundtrip_compared_count_invalid")
    normalized_entries = _require_nonnegative_int(
        roundtrip.get("source_equal_normalized_entries"), "roundtrip_normalized_count_invalid"
    )
    ownership_normalized_entries = _require_nonnegative_int(
        roundtrip.get("ownership_normalized_entries"),
        "roundtrip_ownership_normalized_count_invalid",
    )
    if (
        modules != translation["modules"]
        or expected_entries != translation["translated"]
        or compared_entries != translation["translated"]
        or normalized_entries > compared_entries
        or ownership_normalized_entries > compared_entries
    ):
        raise TranslationRuntimeEvidenceError("roundtrip_totals_mismatch")
    return {
        "code_report_sha256": sha256_file(code_path),
        "javascript_entries": javascript_entries,
        "python_entries": python_entries,
        "roundtrip_compared_entries": compared_entries,
        "roundtrip_expected_entries": expected_entries,
        "roundtrip_report_sha256": sha256_file(roundtrip_path),
        "ownership_normalized_entries": ownership_normalized_entries,
        "source_equal_normalized_entries": normalized_entries,
    }


def build_manifest(
    root: Path,
    *,
    code_report_path: Path = DEFAULT_CODE_REPORT,
    roundtrip_report_path: Path = DEFAULT_ROUNDTRIP_REPORT,
    odoo_image: str | None = None,
    postgres_image: str | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    images = release_images(root)
    check_runtime_images(
        root,
        odoo_image=odoo_image or images["odoo"],
        postgres_image=postgres_image or images["postgres"],
    )
    translation = _translation_state(root)
    runtime = _runtime_state(
        root,
        code_report_path=code_report_path,
        roundtrip_report_path=roundtrip_report_path,
    )
    return {
        "assertions": {
            "database_import_pass": True,
            "exact_graph_installed": True,
            "h2_complete": True,
            "python_javascript_lookup_pass": True,
            "roundtrip_pass": True,
            "runtime_images_exactly_pinned": True,
        },
        "does_not_replace_linguistic_review": True,
        "gate": "TRANSLATION_RUNTIME",
        "images": images,
        "install_matrix_sha256": sha256_file(root / "data/governance/odoo_install_matrix_v0.8.json"),
        "release_effect": "CERTIFIES_EXACT_GRAPH_RUNTIME_DELIVERY",
        "runtime": runtime,
        "schema_version": 1,
        "scope": "exact_graph_runtime_delivery_only",
        "status": "PASS_EXACT_GRAPH_RUNTIME",
        "toolchain_sha256": _toolchain(root),
        "translation": translation,
        "value_free": True,
    }


def validate_manifest(
    root: Path,
    manifest_path: Path = DEFAULT_OUTPUT,
    *,
    code_report_path: Path = DEFAULT_CODE_REPORT,
    roundtrip_report_path: Path = DEFAULT_ROUNDTRIP_REPORT,
    require_runtime_inputs: bool = False,
) -> dict[str, Any]:
    root = root.resolve()
    path = _path(root, manifest_path)
    manifest = _load_object(path, "runtime_evidence")
    images = release_images(root)
    expected_static = {
        "assertions": {
            "database_import_pass": True,
            "exact_graph_installed": True,
            "h2_complete": True,
            "python_javascript_lookup_pass": True,
            "roundtrip_pass": True,
            "runtime_images_exactly_pinned": True,
        },
        "does_not_replace_linguistic_review": True,
        "gate": "TRANSLATION_RUNTIME",
        "images": images,
        "install_matrix_sha256": sha256_file(root / "data/governance/odoo_install_matrix_v0.8.json"),
        "release_effect": "CERTIFIES_EXACT_GRAPH_RUNTIME_DELIVERY",
        "schema_version": 1,
        "scope": "exact_graph_runtime_delivery_only",
        "status": "PASS_EXACT_GRAPH_RUNTIME",
        "toolchain_sha256": _toolchain(root),
        "translation": _translation_state(root),
        "value_free": True,
    }
    for key, value in expected_static.items():
        if manifest.get(key) != value:
            raise TranslationRuntimeEvidenceError(f"runtime_evidence_static_drift:{key}")
    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        raise TranslationRuntimeEvidenceError("runtime_evidence_payload_invalid")
    for key in ("code_report_sha256", "roundtrip_report_sha256"):
        _require_sha256(runtime.get(key), f"runtime_evidence_{key}_invalid")
    for key in (
        "javascript_entries",
        "python_entries",
        "roundtrip_compared_entries",
        "roundtrip_expected_entries",
        "ownership_normalized_entries",
        "source_equal_normalized_entries",
    ):
        _require_nonnegative_int(runtime.get(key), f"runtime_evidence_{key}_invalid")
    if (
        runtime["roundtrip_expected_entries"] != expected_static["translation"]["translated"]
        or runtime["roundtrip_compared_entries"] != expected_static["translation"]["translated"]
        or runtime["ownership_normalized_entries"] > runtime["roundtrip_compared_entries"]
        or runtime["source_equal_normalized_entries"] > runtime["roundtrip_compared_entries"]
    ):
        raise TranslationRuntimeEvidenceError("runtime_evidence_totals_mismatch")

    code_path = _path(root, code_report_path)
    roundtrip_path = _path(root, roundtrip_report_path)
    present = (code_path.is_file(), roundtrip_path.is_file())
    if require_runtime_inputs and present != (True, True):
        raise TranslationRuntimeEvidenceError("runtime_input_reports_required")
    if present[0] != present[1]:
        raise TranslationRuntimeEvidenceError("runtime_input_reports_incomplete")
    if present == (True, True):
        expected = build_manifest(
            root,
            code_report_path=code_report_path,
            roundtrip_report_path=roundtrip_report_path,
            odoo_image=images["odoo"],
            postgres_image=images["postgres"],
        )
        if manifest != expected:
            raise TranslationRuntimeEvidenceError("runtime_evidence_report_drift")
    return manifest


def write_manifest(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(payload))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "validate", "check-images"):
        command = subparsers.add_parser(name)
        command.add_argument("--root", type=Path, default=ROOT)
        if name in {"build", "check-images"}:
            command.add_argument("--odoo-image", required=True)
            command.add_argument("--postgres-image", required=True)
        if name in {"build", "validate"}:
            command.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
            command.add_argument("--code-report", type=Path, default=DEFAULT_CODE_REPORT)
            command.add_argument("--roundtrip-report", type=Path, default=DEFAULT_ROUNDTRIP_REPORT)
        if name == "validate":
            command.add_argument("--require-runtime-inputs", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "check-images":
            check_runtime_images(
                root,
                odoo_image=args.odoo_image,
                postgres_image=args.postgres_image,
            )
            print("[translation-runtime-evidence] PASS exact runtime image tuple")
            return 0
        if args.command == "build":
            payload = build_manifest(
                root,
                code_report_path=args.code_report,
                roundtrip_report_path=args.roundtrip_report,
                odoo_image=args.odoo_image,
                postgres_image=args.postgres_image,
            )
            write_manifest(_path(root, args.output), payload)
        payload = validate_manifest(
            root,
            args.output,
            code_report_path=args.code_report,
            roundtrip_report_path=args.roundtrip_report,
            require_runtime_inputs=(args.command == "build" or args.require_runtime_inputs),
        )
    except (OSError, TranslationRuntimeEvidenceError) as exc:
        print(f"[translation-runtime-evidence] FAIL {exc}", file=sys.stderr)
        return 2
    print(
        "[translation-runtime-evidence] PASS "
        f"graph={payload['translation']['graph_sha256']} "
        f"modules={payload['translation']['modules']} "
        f"entries={payload['translation']['translated']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

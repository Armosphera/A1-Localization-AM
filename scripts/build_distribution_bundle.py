#!/usr/bin/env python3
"""Build a deterministic, fail-closed A1 Suite source distribution bundle."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from a1_release_tuple import A1ReleaseTupleError, source_status_lines, validate_tuple
from release_files import UnsafeReleasePath, iter_release_files, portable_source_mode, sha256_bytes, should_exclude
from release_time import release_epoch

PRODUCT = "A1 Suite, built on Odoo Community 19"
POLICY_PATH = Path("data/governance/distribution_bundle_policy.json")
H2_STATE_PATTERN = re.compile(r"Production readiness is \*\*(PASS|HOLD)\*\*: ([0-9]+) candidate")
ALREADY_COMPRESSED_SUFFIXES = {
    ".7z",
    ".gz",
    ".jpeg",
    ".jpg",
    ".pdf",
    ".png",
    ".tar.xz",
    ".webp",
    ".whl",
    ".woff",
    ".woff2",
    ".xz",
    ".zip",
}


class DistributionBuildError(ValueError):
    """Raised when a source distribution cannot be built safely."""


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _command(root: Path, arguments: list[str]) -> tuple[bool, str]:
    result = subprocess.run(
        arguments,
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    return result.returncode == 0, output[-4000:]


def _stable_check_output(name: str, output: str) -> str:
    """Remove diagnostics that depend on files outside the release selection."""
    if name != "product_identity":
        return output
    try:
        value = json.loads(output)
    except json.JSONDecodeError:
        return output
    if not isinstance(value, dict) or value.get("status") != "PASS_PRODUCT_IDENTITY":
        return output
    value.pop("scanned_files", None)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _git_value(root: Path, *arguments: str) -> str:
    ok, output = _command(root, ["git", *arguments])
    return output.strip() if ok else "UNKNOWN"


def _policy(root: Path) -> dict[str, Any]:
    try:
        policy = json.loads((root / POLICY_PATH).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DistributionBuildError("distribution bundle policy cannot be loaded") from exc
    if (
        not isinstance(policy, dict)
        or policy.get("schema_version") != 1
        or policy.get("product") != PRODUCT
        or policy.get("artifact_kind") != "source-distribution"
    ):
        raise DistributionBuildError("distribution bundle policy header is invalid")
    return policy


def _version(root: Path, explicit: str | None) -> str:
    value = explicit or (root / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?", value):
        raise DistributionBuildError(f"invalid release version: {value}")
    return value


def _required_sources(root: Path, policy: dict[str, Any]) -> list[dict[str, str]]:
    holds: list[dict[str, str]] = []
    for relative in policy["required_source_paths"]:
        path = root / relative
        if not path.exists() or path.is_symlink():
            holds.append({"code": "required_source_missing", "detail": relative})
    return holds


def _h2_pending(path: Path) -> int:
    match = H2_STATE_PATTERN.search(path.read_text(encoding="utf-8"))
    if not match:
        raise DistributionBuildError("Armenian H2 evidence has no canonical readiness state")
    state, raw_count = match.groups()
    count = int(raw_count)
    if (state == "PASS") is not (count == 0):
        raise DistributionBuildError("Armenian H2 readiness state and pending count disagree")
    return count


def _production_holds(root: Path, policy: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    holds = _required_sources(root, policy)
    try:
        dirty_lines = source_status_lines(root)
    except A1ReleaseTupleError:
        dirty_lines = None
    dirty_count = len(dirty_lines) if dirty_lines is not None else None
    if dirty_count is None or dirty_count:
        holds.append(
            {
                "code": "working_tree_not_clean",
                "detail": f"dirty_paths={dirty_count}" if dirty_count is not None else "Git status unavailable",
            }
        )

    checks: dict[str, dict[str, Any]] = {}
    for name, command in (
        ("product_identity", [sys.executable, "scripts/validate_product_identity.py", "--root", "."]),
        ("onprem_deployment", [sys.executable, "scripts/validate_onprem_deployment.py", "validate"]),
        ("production_source_pins", [sys.executable, "scripts/validate_source_pins.py", "--root", ".", "--production"]),
    ):
        passed, output = _command(root, command)
        checks[name] = {"passed": passed, "output": _stable_check_output(name, output)}
        if not passed:
            holds.append({"code": f"{name}_failed", "detail": output or "validator failed"})

    evidence = policy["production_evidence"]
    h2_path = root / evidence["armenian_h2_report"]
    if not h2_path.is_file():
        holds.append({"code": "armenian_h2_evidence_missing", "detail": evidence["armenian_h2_report"]})
        h2_pending: int | None = None
    else:
        try:
            h2_pending = _h2_pending(h2_path)
        except (DistributionBuildError, OSError, UnicodeError) as exc:
            h2_pending = None
            holds.append({"code": "armenian_h2_evidence_unreadable", "detail": evidence["armenian_h2_report"]})
            h2_error = str(exc)
        else:
            h2_error = None
        if h2_pending:
            holds.append({"code": "armenian_h2_pending", "detail": f"pending_decisions={h2_pending}"})

    tuple_relative = evidence["signed_release_tuple"]
    tuple_path = root / tuple_relative
    tuple_context: dict[str, Any] = {"path": tuple_relative, "valid": False}
    if not tuple_path.is_file() or tuple_path.is_symlink():
        holds.append({"code": "signed_release_tuple_missing", "detail": tuple_relative})
    else:
        try:
            signed_tuple = validate_tuple(root=root, tuple_path=tuple_path)
        except (A1ReleaseTupleError, OSError) as exc:
            holds.append({"code": "signed_release_tuple_invalid", "detail": str(exc)})
            tuple_context["error"] = str(exc)
        else:
            body = signed_tuple["body"]
            tuple_context.update(
                {
                    "git_worktree_clean": body["git_worktree_clean"],
                    "production_release_approved": body["production_release_approved"],
                    "promotion_ready": body["promotion_ready"],
                    "required_holds": body["required_holds"],
                    "source_file_count": body["source_file_count"],
                    "source_manifest_sha256": body["source_manifest_sha256"],
                    "source_revision": body["source_revision"],
                    "status": body["status"],
                    "valid": True,
                }
            )
            if not body["production_release_approved"] or not body["promotion_ready"]:
                holds.append(
                    {
                        "code": "signed_release_tuple_candidate_only",
                        "detail": f"status={body['status']}",
                    }
                )
            holds.extend(
                {"code": "signed_release_tuple_required_hold", "detail": item}
                for item in body["required_holds"]
            )

    source_lock_relative = evidence["odoo_source_lock"]
    source_lock_path = root / source_lock_relative
    if not source_lock_path.is_file() or source_lock_path.is_symlink():
        holds.append({"code": "odoo_corresponding_source_lock_missing", "detail": source_lock_relative})

    context = {
        "armenian_h2_pending": h2_pending,
        "armenian_h2_error": h2_error if h2_path.is_file() else None,
        "checks": checks,
        "dirty_path_count": dirty_count,
        "source_status_scope": "signed_source_identity",
        "signed_release_tuple": tuple_context,
    }
    return sorted(holds, key=lambda item: (item["code"], item["detail"])), context


def _manifest_license(path: Path) -> tuple[str, str, str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        data = ast.literal_eval(tree.body[0].value)
    except (OSError, SyntaxError, TypeError, ValueError, IndexError, AttributeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return (
        str(data.get("name") or path.parent.name),
        str(data.get("version") or "NOASSERTION"),
        str(data.get("license") or "NOASSERTION"),
    )


def _license_inventory(root: Path, sbom: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    components: list[dict[str, Any]] = []
    for component in sbom.get("components", []):
        properties = {item["name"]: item["value"] for item in component.get("properties", [])}
        source_path = properties.get("a1:source_path", "")
        source_in_bundle = source_path.startswith(("addons_a1/", "addons_oca/", "vendor/source/"))
        license_value = component.get("licenses", [{"license": {"id": "NOASSERTION"}}])[0]
        license_value = license_value.get("license", {}).get("id") or license_value.get("expression", "NOASSERTION")
        components.append(
            {
                "license": license_value,
                "name": component.get("name", "NOASSERTION"),
                "source_in_bundle": source_in_bundle,
                "source_path": source_path,
                "version": component.get("version", "NOASSERTION"),
            }
        )
    for manifest in sorted((root / "addons_a1").glob("*/__manifest__.py")):
        name, version, license_id = _manifest_license(manifest)
        if not any(item["source_path"] == manifest.relative_to(root).as_posix() for item in components):
            components.append(
                {
                    "license": license_id,
                    "name": name,
                    "source_in_bundle": True,
                    "source_path": manifest.relative_to(root).as_posix(),
                    "version": version,
                }
            )
    components.sort(key=lambda item: (item["name"].casefold(), item["version"], item["source_path"]))
    return {
        "schema_version": 1,
        "product": PRODUCT,
        "components": components,
        "upstream_odoo": policy["upstream_odoo"],
    }


def _corresponding_source_notice(version: str, production_ready: bool, holds: list[dict[str, str]]) -> bytes:
    hold_lines = "\n".join(f"- `{item['code']}`: {item['detail']}" for item in holds) or "- None"
    state = "production release" if production_ready else "candidate only"
    return (
        f"# A1 Suite Corresponding Source Notice\n\n"
        f"Product: {PRODUCT}\n\nVersion: `{version}`\n\nStatus: **{state}**\n\n"
        "The `source/` directory in this archive contains the A1 modules, build and install scripts, "
        "materialized OCA modules, exact OCA lock, and vendored Python source archives selected for this build. "
        "Private customer data, credentials, local agent state, generated runtime databases, and caches are excluded.\n\n"
        "Odoo Community 19 is LGPLv3 software. Its exact runtime image is locked in "
        "`source/data/governance/odoo_install_matrix_v0.8.json`; production delivery also requires the separately "
        "verified Odoo source lock named in the manifest. OCA AGPL components and their source are included under "
        "`source/addons_oca/`. License obligations remain component-specific.\n\n"
        "Official Odoo license information: https://www.odoo.com/documentation/19.0/legal/licenses.html\n\n"
        "GNU AGPLv3 text: https://www.gnu.org/licenses/agpl-3.0.html.en\n\n"
        "## Production Holds\n\n"
        f"{hold_lines}\n"
    ).encode()


def _generate_sbom(root: Path, version: str, temp_dir: Path) -> dict[str, Any]:
    output = temp_dir / "sbom.json"
    passed, details = _command(
        root,
        [sys.executable, "scripts/generate_cyclonedx_sbom.py", "--root", ".", "--out", str(output), "--version", version],
    )
    if not passed or not output.is_file():
        raise DistributionBuildError(f"SBOM generation failed: {details}")
    try:
        return json.loads(output.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DistributionBuildError("generated SBOM is invalid JSON") from exc


def _safe_zip_info(
    name: str, epoch: int, mode: int, compress_type: int = zipfile.ZIP_DEFLATED
) -> zipfile.ZipInfo:
    timestamp = datetime.fromtimestamp(max(epoch, 315532800), tz=timezone.utc)
    info = zipfile.ZipInfo(name, timestamp.timetuple()[:6])
    info.create_system = 3
    info.external_attr = mode << 16
    info.compress_type = compress_type
    return info


def _compression_for(path: PurePosixPath) -> int:
    name = path.name.lower()
    return zipfile.ZIP_STORED if any(name.endswith(suffix) for suffix in ALREADY_COMPRESSED_SUFFIXES) else zipfile.ZIP_DEFLATED


def _artifact_revision(root: Path, gate_context: dict[str, Any]) -> str:
    """Bind generated metadata to the validated signed-source revision."""
    tuple_context = gate_context.get("signed_release_tuple", {})
    if isinstance(tuple_context, dict) and tuple_context.get("valid") is True:
        revision = str(tuple_context.get("source_revision", ""))
        if re.fullmatch(r"[0-9a-f]{40}", revision):
            return revision
    return _git_value(root, "rev-parse", "HEAD")


def _artifact_epoch(root: Path, revision: str, explicit: int | None) -> int:
    if explicit is not None or os.environ.get("SOURCE_DATE_EPOCH") is not None:
        return explicit if explicit is not None else release_epoch(root)
    if re.fullmatch(r"[0-9a-f]{40}", revision):
        raw_epoch = _git_value(root, "show", "-s", "--format=%ct", revision)
        if raw_epoch.isdigit():
            return int(raw_epoch)
    return release_epoch(root)


def build_bundle(
    root: Path,
    output: Path,
    *,
    version: str | None = None,
    candidate: bool = False,
    epoch: int | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    output = output.resolve()
    try:
        output_relative = output.relative_to(root)
    except ValueError:
        output_relative = None
    if output_relative is not None and not should_exclude(output_relative):
        raise DistributionBuildError("bundle output inside the source tree must be under an excluded directory")
    policy = _policy(root)
    selected_version = _version(root, version)
    top = policy["archive_top_format"].format(version=selected_version)
    holds, gate_context = _production_holds(root, policy)
    artifact_revision = _artifact_revision(root, gate_context)
    build_epoch = _artifact_epoch(root, artifact_revision, epoch)
    generated_at = datetime.fromtimestamp(max(build_epoch, 315532800), tz=timezone.utc).replace(microsecond=0)

    payloads: dict[PurePosixPath, tuple[bytes, int]] = {}
    for source, relative in iter_release_files(root):
        payloads[PurePosixPath("source") / relative] = (source.read_bytes(), portable_source_mode(source))

    with tempfile.TemporaryDirectory(prefix="a1-distribution-") as temp:
        sbom = _generate_sbom(root, selected_version, Path(temp))
    metadata = sbom.get("metadata")
    if isinstance(metadata, dict):
        metadata["timestamp"] = generated_at.isoformat().replace("+00:00", "Z")
    inventory = _license_inventory(root, sbom, policy)
    noassertion_count = sum(item["license"] == "NOASSERTION" for item in inventory["components"])
    gate_context["license_noassertion_count"] = noassertion_count
    if noassertion_count:
        holds.append(
            {
                "code": "dependency_license_inventory_incomplete",
                "detail": f"noassertion_components={noassertion_count}",
            }
        )
    holds.sort(key=lambda item: (item["code"], item["detail"]))
    production_ready = not candidate and not holds
    if holds and not candidate:
        summary = ", ".join(item["code"] for item in holds)
        raise DistributionBuildError(f"production bundle gates failed: {summary}; use --candidate for a marked preview")
    payloads[PurePosixPath("distribution/SBOM.cdx.json")] = (_json_bytes(sbom), 0o644)
    payloads[PurePosixPath("distribution/LICENSE_INVENTORY.json")] = (_json_bytes(inventory), 0o644)
    payloads[PurePosixPath("distribution/CORRESPONDING_SOURCE_NOTICE.md")] = (
        _corresponding_source_notice(selected_version, production_ready, holds),
        0o644,
    )

    payload_records = [
        {
            "path": path.as_posix(),
            "sha256": sha256_bytes(content),
            "size": len(content),
            "mode": f"{mode:04o}",
        }
        for path, (content, mode) in sorted(payloads.items(), key=lambda item: item[0].as_posix())
    ]
    manifest = {
        "schema_version": 1,
        "artifact_kind": policy["artifact_kind"],
        "archive_top": top,
        "bundle_complete": True,
        "candidate_build": candidate,
        "generated_at": generated_at.isoformat().replace("+00:00", "Z"),
        "git_commit": artifact_revision,
        "holds": holds,
        "payload_count": len(payload_records),
        "payloads": payload_records,
        "product": PRODUCT,
        "production_release_ready": production_ready,
        "release_status": "production" if production_ready else "candidate",
        "source_selection_policy": POLICY_PATH.as_posix(),
        "upstream_odoo": policy["upstream_odoo"],
        "validation_context": gate_context,
        "version": selected_version,
    }
    manifest_path = PurePosixPath("distribution/DISTRIBUTION_MANIFEST.json")
    manifest_bytes = _json_bytes(manifest)
    checksummed = {**payloads, manifest_path: (manifest_bytes, 0o644)}
    checksums = "".join(
        f"{sha256_bytes(content)}  {path.as_posix()}\n"
        for path, (content, _mode) in sorted(checksummed.items(), key=lambda item: item[0].as_posix())
    ).encode()

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.tmp")
    if temporary.exists():
        temporary.unlink()
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr(
                _safe_zip_info(
                    f"{top}/", build_epoch, stat.S_IFDIR | 0o755, zipfile.ZIP_STORED
                ),
                b"",
            )
            for path, (content, mode) in sorted(checksummed.items(), key=lambda item: item[0].as_posix()):
                archive.writestr(
                    _safe_zip_info(
                        f"{top}/{path.as_posix()}",
                        build_epoch,
                        stat.S_IFREG | mode,
                        _compression_for(path),
                    ),
                    content,
                )
            checksum_path = PurePosixPath("distribution/CHECKSUMS.sha256")
            archive.writestr(
                _safe_zip_info(f"{top}/{checksum_path.as_posix()}", build_epoch, stat.S_IFREG | 0o644),
                checksums,
            )
        temporary.replace(output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {
        "archive": str(output),
        "bundle_sha256": _sha256_file(output),
        "holds": holds,
        "payload_count": len(payload_records),
        "production_release_ready": production_ready,
        "version": selected_version,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version")
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="Allow open production gates and mark the archive as candidate-only.",
    )
    arguments = parser.parse_args(argv)
    try:
        result = build_bundle(
            arguments.root,
            arguments.output,
            version=arguments.version,
            candidate=arguments.candidate,
        )
    except (DistributionBuildError, OSError, UnsafeReleasePath) as exc:
        print(f"[A1] Distribution build failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

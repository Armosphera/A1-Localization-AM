#!/usr/bin/env python3
"""Materialize untouched OCA modules from exact, independently verified pins."""

from __future__ import annotations

import argparse
import ast
from collections import OrderedDict
import hashlib
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PINS = ROOT / "addons_oca" / "pins.yml"
DEFAULT_TARGET = ROOT / "addons_oca"
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}\Z")
MODULE_PATTERN = re.compile(r"[a-z][a-z0-9_]+\Z")
OCA_URL_PATTERN = re.compile(r"https://github\.com/OCA/[A-Za-z0-9_.-]+\.git\Z")
APPROVED_RUNTIME_LICENSES = {"AGPL-3", "LGPL-3", "MIT"}


class OcaSourceError(RuntimeError):
    """Raised when an OCA source pin or materialized module is not exact."""


def run(command: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        command,
        cwd=cwd or ROOT,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if completed.returncode:
        raise OcaSourceError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stdout.strip()}"
        )
    return completed.stdout.strip()


def load_document(path: Path = DEFAULT_PINS) -> dict:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise OcaSourceError(f"unsupported OCA pin schema in {path}")
    policy = document.get("policy")
    expected_policy = {
        "source_mode": "vendored",
        "exact_commits_required": True,
        "default_profile_allows_prerelease": False,
        "accounting_lockdown_proof_required": True,
    }
    if not isinstance(policy, dict) or any(
        policy.get(key) != value for key, value in expected_policy.items()
    ):
        raise OcaSourceError("OCA source-lock policy is incomplete or unsafe")
    return document


def load_pins(path: Path = DEFAULT_PINS) -> list[dict]:
    document = load_document(path)
    pins = document.get("certified_modules")
    if not isinstance(pins, list) or not pins:
        raise OcaSourceError("certified_modules must be a non-empty list")
    validated = []
    seen_modules = set()
    for pin in pins:
        validated_pin = validate_pin(pin)
        module = validated_pin["module"]
        if module in seen_modules:
            raise OcaSourceError(f"duplicate OCA module pin: {module}")
        seen_modules.add(module)
        validated.append(validated_pin)
    return validated


def _validate_relative_artifact_path(value: object, field: str) -> str:
    path = Path(str(value))
    if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != "vendor":
        raise OcaSourceError(f"{field} must be a repository-relative vendor path")
    return path.as_posix()


def load_runtime_dependencies(path: Path = DEFAULT_PINS) -> list[dict]:
    dependencies = load_document(path).get("runtime_dependencies")
    if not isinstance(dependencies, list) or not dependencies:
        raise OcaSourceError("runtime_dependencies must be a non-empty list")
    required = {
        "name",
        "import_name",
        "version",
        "required_by",
        "distribution_mode",
        "wheel",
        "wheel_sha256",
        "source",
        "source_archive",
        "source_archive_sha256",
        "license",
        "license_file",
        "license_sha256",
    }
    validated = []
    seen = set()
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            raise OcaSourceError("each runtime dependency must be a mapping")
        missing = sorted(required.difference(dependency))
        if missing:
            raise OcaSourceError(f"runtime dependency is missing fields: {missing}")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", str(dependency["name"])):
            raise OcaSourceError("invalid runtime dependency name")
        if dependency["name"] in seen:
            raise OcaSourceError(f"duplicate runtime dependency: {dependency['name']}")
        seen.add(dependency["name"])
        if not MODULE_PATTERN.fullmatch(str(dependency["import_name"])):
            raise OcaSourceError("invalid runtime dependency import name")
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", str(dependency["version"])):
            raise OcaSourceError("invalid runtime dependency version")
        required_by = dependency["required_by"]
        if not isinstance(required_by, list) or not required_by or not all(
            MODULE_PATTERN.fullmatch(str(module)) for module in required_by
        ):
            raise OcaSourceError("runtime dependency required_by must list OCA modules")
        if dependency["distribution_mode"] != "vendored-wheel":
            raise OcaSourceError("runtime dependency must use vendored-wheel mode")
        for field in ("wheel", "source_archive", "license_file"):
            dependency[field] = _validate_relative_artifact_path(dependency[field], field)
        for field in ("wheel_sha256", "source_archive_sha256", "license_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", str(dependency[field])):
                raise OcaSourceError(f"invalid runtime dependency {field}")
        if not str(dependency["source"]).startswith("https://pypi.org/project/"):
            raise OcaSourceError("runtime dependency source must be an approved PyPI URL")
        if dependency["license"] not in APPROVED_RUNTIME_LICENSES:
            raise OcaSourceError(
                "vendored OCA runtime dependency uses an unreviewed license: "
                f"{dependency['license']}"
            )
        validated.append(dependency)
    return validated


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_runtime_dependency(dependency: dict, root: Path = ROOT) -> None:
    artifacts = (
        ("wheel", "wheel_sha256"),
        ("source_archive", "source_archive_sha256"),
        ("license_file", "license_sha256"),
    )
    for path_field, hash_field in artifacts:
        path = root / dependency[path_field]
        if not path.is_file():
            raise OcaSourceError(f"missing vendored runtime artifact: {dependency[path_field]}")
        actual = file_sha256(path)
        if actual != dependency[hash_field]:
            raise OcaSourceError(
                f"runtime artifact hash mismatch for {dependency[path_field]}: {actual}"
            )

    wheel = root / dependency["wheel"]
    with zipfile.ZipFile(wheel) as archive:
        bad_file = archive.testzip()
        if bad_file:
            raise OcaSourceError(f"corrupt vendored wheel member: {bad_file}")
        names = archive.namelist()
        import_path = dependency["import_name"].replace(".", "/") + "/__init__.py"
        if import_path not in names:
            raise OcaSourceError(f"vendored wheel lacks import package: {import_path}")
        metadata_names = [name for name in names if name.endswith(".dist-info/METADATA")]
        if len(metadata_names) != 1:
            raise OcaSourceError("vendored wheel must contain exactly one METADATA file")
        metadata = archive.read(metadata_names[0]).decode("utf-8", errors="strict")
        if f"Version: {dependency['version']}\n" not in metadata:
            raise OcaSourceError("vendored wheel metadata version does not match the lock")

    with tarfile.open(root / dependency["source_archive"], "r:gz") as archive:
        members = archive.getmembers()
        if not members:
            raise OcaSourceError("vendored source archive is empty")
        if any(
            Path(member.name).is_absolute() or ".." in Path(member.name).parts
            for member in members
        ):
            raise OcaSourceError("vendored source archive contains an unsafe path")


def validate_pin(pin: object) -> dict:
    if not isinstance(pin, dict):
        raise OcaSourceError("each certified module pin must be a mapping")
    required = {
        "repo",
        "url",
        "branch",
        "commit",
        "module",
        "tree_sha",
        "content_sha256",
        "manifest_version",
        "license",
        "maturity",
        "pack",
        "distribution_tier",
        "corresponding_source_required",
        "certified_at",
    }
    missing = sorted(required.difference(pin))
    if missing:
        raise OcaSourceError(f"OCA pin is missing fields: {missing}")
    if not OCA_URL_PATTERN.fullmatch(str(pin["url"])):
        raise OcaSourceError(f"OCA pin URL is not an approved HTTPS URL: {pin['url']}")
    if pin["repo"] + ".git" not in pin["url"]:
        raise OcaSourceError("OCA repo label and URL do not match")
    if pin["branch"] != "19.0":
        raise OcaSourceError(f"unsupported OCA branch: {pin['branch']}")
    for field in ("commit", "tree_sha"):
        if not COMMIT_PATTERN.fullmatch(str(pin[field])):
            raise OcaSourceError(f"invalid {field}: {pin[field]}")
    if not re.fullmatch(r"[0-9a-f]{64}", str(pin["content_sha256"])):
        raise OcaSourceError("invalid OCA content SHA-256")
    if not MODULE_PATTERN.fullmatch(str(pin["module"])):
        raise OcaSourceError(f"invalid OCA module name: {pin['module']}")
    if not str(pin["manifest_version"]).startswith("19.0."):
        raise OcaSourceError("OCA manifest version is not for Odoo 19")
    if pin["license"] not in {"AGPL-3", "LGPL-3"}:
        raise OcaSourceError(f"unsupported OCA license: {pin['license']}")
    if pin["maturity"] not in {"Alpha", "Beta", "Mature", "Production/Stable"}:
        raise OcaSourceError(f"unsupported OCA maturity: {pin['maturity']}")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", str(pin["pack"])):
        raise OcaSourceError(f"invalid OCA capability pack: {pin['pack']}")
    if pin["distribution_tier"] not in {"default", "optional", "held"}:
        raise OcaSourceError(
            f"unsupported OCA distribution tier: {pin['distribution_tier']}"
        )
    hold_reason = pin.get("hold_reason")
    if pin["distribution_tier"] == "held":
        if not isinstance(hold_reason, str) or not hold_reason.strip():
            raise OcaSourceError(
                f"held OCA module requires an exact reason: {pin['module']}"
            )
    elif hold_reason is not None:
        raise OcaSourceError(
            f"non-held OCA module cannot carry a hold reason: {pin['module']}"
        )
    if (
        pin["distribution_tier"] == "default"
        and pin["maturity"] in {"Alpha", "Beta"}
    ):
        raise OcaSourceError(
            f"prerelease OCA module cannot enter the default tier: {pin['module']}"
        )
    source_required = pin["corresponding_source_required"]
    if not isinstance(source_required, bool):
        raise OcaSourceError("corresponding_source_required must be boolean")
    if source_required != (pin["license"] == "AGPL-3"):
        raise OcaSourceError(
            "corresponding_source_required must match the module license"
        )
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", str(pin["certified_at"])):
        raise OcaSourceError(f"invalid OCA certification date: {pin['certified_at']}")
    return pin


def directory_digest(directory: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    count = 0
    paths = sorted(
        (
            path
            for path in directory.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.relative_to(directory).parts
        ),
        key=lambda path: path.relative_to(directory).as_posix(),
    )
    for path in paths:
        if path.is_symlink():
            raise OcaSourceError(f"symlinks are not accepted in OCA sources: {path}")
        relative = path.relative_to(directory).as_posix()
        executable = "x" if path.stat().st_mode & stat.S_IXUSR else "-"
        content = path.read_bytes()
        for value in (relative, executable, str(len(content))):
            digest.update(value.encode("utf-8"))
            digest.update(b"\0")
        digest.update(content)
        count += 1
    return count, digest.hexdigest()


def read_manifest(module_directory: Path) -> dict:
    manifest_path = module_directory / "__manifest__.py"
    try:
        manifest = ast.literal_eval(manifest_path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError) as exc:
        raise OcaSourceError(f"cannot parse {manifest_path}: {exc}") from exc
    if not isinstance(manifest, dict):
        raise OcaSourceError(f"manifest is not a mapping: {manifest_path}")
    return manifest


def verify_directory(pin: dict, directory: Path) -> None:
    if not directory.is_dir():
        raise OcaSourceError(f"missing pinned OCA module: {directory}")
    file_count, actual_digest = directory_digest(directory)
    if actual_digest != pin["content_sha256"]:
        raise OcaSourceError(
            f"OCA content mismatch for {pin['module']}: expected "
            f"{pin['content_sha256']}, got {actual_digest} ({file_count} files)"
        )
    manifest = read_manifest(directory)
    if manifest.get("version") != pin["manifest_version"]:
        raise OcaSourceError(
            f"manifest version mismatch for {pin['module']}: {manifest.get('version')}"
        )
    if manifest.get("license") != pin["license"]:
        raise OcaSourceError(
            f"manifest license mismatch for {pin['module']}: {manifest.get('license')}"
        )
    if manifest.get("installable", True) is not True:
        raise OcaSourceError(f"pinned OCA module is not installable: {pin['module']}")


def fetch_pin(pin: dict, target_root: Path, *, replace: bool) -> None:
    fetch_group([pin], target_root, replace=replace)


def group_pins(pins: list[dict]) -> list[list[dict]]:
    """Keep source order while fetching one repository commit only once."""
    grouped: OrderedDict[tuple[str, str], list[dict]] = OrderedDict()
    for pin in pins:
        grouped.setdefault((pin["url"], pin["commit"]), []).append(pin)
    return list(grouped.values())


def fetch_group(pins: list[dict], target_root: Path, *, replace: bool) -> None:
    if not pins:
        return
    source_pairs = {(pin["url"], pin["commit"]) for pin in pins}
    if len(source_pairs) != 1:
        raise OcaSourceError("a fetch group must share one repository commit")

    pending = []
    for pin in pins:
        target = target_root / pin["module"]
        if target.exists() and not replace:
            verify_directory(pin, target)
            print(f"[oca] PASS existing {pin['module']} {pin['commit']}")
        else:
            pending.append(pin)
    if not pending:
        return

    source_url, source_commit = next(iter(source_pairs))

    with tempfile.TemporaryDirectory(prefix="a1-oca-") as temporary:
        temporary_path = Path(temporary)
        repository = temporary_path / "repository"
        archive = temporary_path / "module.tar"
        extracted = temporary_path / "extracted"
        repository.mkdir()
        extracted.mkdir()
        run(["git", "init", "--quiet"], cwd=repository)
        run(["git", "remote", "add", "origin", source_url], cwd=repository)
        run(
            ["git", "fetch", "--quiet", "--depth=1", "origin", source_commit],
            cwd=repository,
        )
        commit = run(["git", "rev-parse", "FETCH_HEAD"], cwd=repository)
        if commit != source_commit:
            raise OcaSourceError(f"fetched unexpected commit: {commit}")
        for pin in pending:
            tree = run(
                ["git", "rev-parse", f"FETCH_HEAD:{pin['module']}"], cwd=repository
            )
            if tree != pin["tree_sha"]:
                raise OcaSourceError(
                    f"tree mismatch for {pin['module']}: expected "
                    f"{pin['tree_sha']}, got {tree}"
                )
        run(
            [
                "git",
                "archive",
                "--format=tar",
                f"--output={archive}",
                "FETCH_HEAD",
                *(pin["module"] for pin in pending),
            ],
            cwd=repository,
        )
        with tarfile.open(archive, "r") as source_archive:
            source_archive.extractall(extracted, filter="data")
        for pin in pending:
            verify_directory(pin, extracted / pin["module"])
        target_root.mkdir(parents=True, exist_ok=True)
        for pin in pending:
            target = target_root / pin["module"]
            if target.exists():
                shutil.rmtree(target)
            shutil.move(str(extracted / pin["module"]), str(target))
    for pin in pending:
        target = target_root / pin["module"]
        verify_directory(pin, target)
        print(f"[oca] PASS fetched {pin['module']} {pin['commit']}")


def select_pins(pins: list[dict], requested_modules: list[str]) -> list[dict]:
    if not requested_modules:
        return pins
    selected = [pin for pin in pins if pin["module"] in requested_modules]
    missing = sorted(set(requested_modules).difference(pin["module"] for pin in selected))
    if missing:
        raise OcaSourceError(f"requested modules are not pinned: {missing}")
    return selected


def select_runtime_dependencies(
    dependencies: list[dict], selected_modules: list[str]
) -> list[dict]:
    selected = set(selected_modules)
    return [
        dependency
        for dependency in dependencies
        if selected.intersection(dependency["required_by"])
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins", type=Path, default=DEFAULT_PINS)
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--module", action="append", default=[])
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="validate pin policy and records without fetching or checking source directories",
    )
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if sum((args.check, args.validate_only, args.replace)) > 1:
        parser.error("--check, --validate-only, and --replace are mutually exclusive")
    try:
        pins = select_pins(load_pins(args.pins), args.module)
        runtime_dependencies = select_runtime_dependencies(
            load_runtime_dependencies(args.pins),
            [pin["module"] for pin in pins],
        )
        if args.validate_only:
            print(
                f"[oca] PASS validated exact pin policy ({len(pins)} module(s), "
                f"{len(runtime_dependencies)} runtime dependency lock(s))"
            )
            return 0
        for pin in pins:
            target = args.target / pin["module"]
            if args.check:
                verify_directory(pin, target)
                print(f"[oca] PASS verified {pin['module']} {pin['commit']}")
        if not args.check:
            for group in group_pins(pins):
                fetch_group(group, args.target, replace=args.replace)
        lock_root = args.pins.resolve().parent.parent
        for dependency in runtime_dependencies:
            verify_runtime_dependency(dependency, lock_root)
            print(
                f"[oca] PASS verified runtime {dependency['name']} "
                f"{dependency['version']}"
            )
    except (OcaSourceError, OSError, yaml.YAMLError) as exc:
        print(f"[oca] FAIL {exc}")
        return 1
    print(f"[oca] source lock satisfied ({len(pins)} module(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

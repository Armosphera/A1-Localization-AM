#!/usr/bin/env python3
"""Validate, approve, and render the native-Linux A1 voice profile."""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_voice_stt"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_voice_stt.contract import (  # noqa: E402
    canonical_json,
    identity_payload,
    load_approval,
    load_lock,
    parse_json_object,
    parse_utc,
    platform_name,
    profile_map,
    sha256_file,
    write_private_json,
)
from a1_voice_stt.errors import VoiceSTTError  # noqa: E402

MAX_HELP_BYTES = 256 * 1024
LAUNCHER_PACKAGE_FILES = (
    "__init__.py",
    "__main__.py",
    "cli.py",
    "contract.py",
    "errors.py",
    "runner.py",
)


def _absolute_regular(path: Path, *, executable: bool = False) -> Path:
    if not path.is_absolute():
        raise VoiceSTTError("artifact_path_not_absolute")
    try:
        metadata = path.lstat()
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise VoiceSTTError("artifact_unreadable") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode) or stat.S_IMODE(metadata.st_mode) & 0o022:
        raise VoiceSTTError("artifact_permissions_invalid")
    if executable and not metadata.st_mode & stat.S_IXUSR:
        raise VoiceSTTError("artifact_not_executable")
    return resolved


def _absolute_deployment_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise VoiceSTTError("deployment_path_invalid")
    return path


def _inspect_binary(path: Path) -> None:
    try:
        result = subprocess.run(
            [str(path), "--help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
            check=False,
            env={"HOME": "/tmp", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise VoiceSTTError("binary_help_failed") from exc
    output = result.stdout + result.stderr
    if len(output) > MAX_HELP_BYTES:
        raise VoiceSTTError("binary_help_oversize")
    required = (
        b"supported audio formats: flac, mp3, ogg, wav",
        b"--output-json-full",
        b"--language",
        b"--no-fallback",
        b"--suppress-nst",
    )
    if result.returncode != 0 or any(item not in output for item in required):
        raise VoiceSTTError("binary_contract_mismatch")


def _inspect_production_launcher(path: Path) -> Path:
    launcher = _absolute_regular(path, executable=True)
    service_root = launcher.parents[1]
    package_root = service_root / "a1_voice_stt"
    for directory in (service_root, launcher.parent, package_root):
        try:
            metadata = directory.lstat()
        except OSError as exc:
            raise VoiceSTTError("production_launcher_tree_invalid") from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != 0
            or stat.S_IMODE(metadata.st_mode) & 0o022
        ):
            raise VoiceSTTError("production_launcher_tree_invalid")
    for filename in LAUNCHER_PACKAGE_FILES:
        artifact = _absolute_regular(package_root / filename)
        if artifact.stat().st_uid != 0:
            raise VoiceSTTError("production_launcher_tree_invalid")
    if launcher.stat().st_uid != 0:
        raise VoiceSTTError("production_launcher_ownership_invalid")
    try:
        completed = subprocess.run(
            [str(launcher), "--help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
            check=False,
            env={"HOME": "/", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise VoiceSTTError("production_launcher_help_failed") from exc
    if completed.returncode != 0 or len(completed.stdout) + len(completed.stderr) > MAX_HELP_BYTES:
        raise VoiceSTTError("production_launcher_help_failed")
    if b"--language-hint" not in completed.stdout:
        raise VoiceSTTError("production_launcher_contract_mismatch")
    return launcher


def _model_identities(lock: dict[str, Any], primary_model: Path, fallback_model: Path) -> dict[str, Any]:
    profiles = profile_map(lock)
    paths = {
        lock["provider_chain"][0]: _absolute_regular(primary_model),
        lock["provider_chain"][1]: _absolute_regular(fallback_model),
    }
    model_payload: dict[str, Any] = {}
    for profile_id, path in paths.items():
        identity = identity_payload(path)
        profile = profiles[profile_id]
        if (identity["sha256"], identity["size"]) != (profile["runtime_sha256"], profile["runtime_size"]):
            raise VoiceSTTError("model_digest_mismatch")
        model_payload[profile_id] = identity
    return model_payload


def _verify_primary_source(lock: dict[str, Any], source_dir: Path) -> int:
    if not source_dir.is_absolute() or source_dir.is_symlink():
        raise VoiceSTTError("model_source_directory_invalid")
    try:
        source_dir = source_dir.resolve(strict=True)
    except OSError as exc:
        raise VoiceSTTError("model_source_directory_invalid") from exc
    try:
        metadata = source_dir.lstat()
    except OSError as exc:
        raise VoiceSTTError("model_source_directory_invalid") from exc
    if not source_dir.is_dir() or stat.S_IMODE(metadata.st_mode) & 0o022:
        raise VoiceSTTError("model_source_directory_invalid")
    source_files = lock["model_profiles"][0]["source"]["files"]
    for expected in source_files:
        artifact = _absolute_regular(source_dir / expected["path"])
        identity = identity_payload(artifact)
        if (identity["sha256"], identity["size"]) != (expected["sha256"], expected["size"]):
            raise VoiceSTTError("model_source_digest_mismatch")
    return len(source_files)


def _approval_payload(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any], str]:
    lock, lock_sha256 = load_lock(args.lock, args.lock_checksum)
    current_platform = platform_name()
    binary = _absolute_regular(args.binary, executable=True)
    _inspect_binary(binary)
    model_payload = _model_identities(lock, args.primary_model, args.fallback_model)

    roots: list[str] = []
    for media_root in args.media_root:
        if not media_root.is_absolute() or media_root.is_symlink():
            raise VoiceSTTError("media_root_invalid")
        try:
            resolved = media_root.resolve(strict=True)
        except OSError as exc:
            raise VoiceSTTError("media_root_invalid") from exc
        if not resolved.is_dir():
            raise VoiceSTTError("media_root_invalid")
        roots.append(str(resolved))
    if not roots or len(set(roots)) != len(roots):
        raise VoiceSTTError("media_root_invalid")

    now = datetime.now(timezone.utc)
    expires = parse_utc(args.expires_at, code="approval_expiry_invalid") if args.expires_at else now + timedelta(days=30)
    if expires <= now or expires > now + timedelta(days=31):
        raise VoiceSTTError("approval_expiry_invalid")
    if args.scope == "customer-production":
        if lock["customer_production_enabled"] is not True:
            raise VoiceSTTError("production_not_certified")
        matches = [item for item in lock["architecture_certifications"] if item["platform"] == current_platform]
        binary_identity = identity_payload(binary)
        if len(matches) != 1 or (matches[0]["binary_sha256"], matches[0]["binary_size"]) != (
            binary_identity["sha256"],
            binary_identity["size"],
        ):
            raise VoiceSTTError("production_binary_not_certified")
    audit_log = str(args.audit_log) if args.audit_log else None
    payload = {
        "approved": True,
        "audit_log": audit_log,
        "binary": identity_payload(binary),
        "created_at": now.isoformat().replace("+00:00", "Z"),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "lock_sha256": lock_sha256,
        "media_roots": roots,
        "models": model_payload,
        "platform": current_platform,
        "purpose": "a1-voice-stt-linux",
        "schema_version": 1,
        "scope": args.scope,
    }
    return payload, lock, lock_sha256


def command_validate(args: argparse.Namespace) -> int:
    lock, lock_sha256 = load_lock(args.lock, args.lock_checksum)
    template = _absolute_regular(args.template)
    if sha256_file(template) != lock["openclaw_contract"]["template_sha256"]:
        raise VoiceSTTError("openclaw_template_checksum_mismatch")
    print(
        json.dumps(
            {
                "customer_production_enabled": lock["customer_production_enabled"],
                "lock_sha256": lock_sha256,
                "provider_chain": lock["provider_chain"],
                "release_status": lock["release_status"],
                "status": "PASS_LOCK",
            },
            sort_keys=True,
        )
    )
    return 0


def command_verify_supply(args: argparse.Namespace) -> int:
    lock, lock_sha256 = load_lock(args.lock, args.lock_checksum)
    source_file_count = _verify_primary_source(lock, args.primary_source_dir)
    models = _model_identities(lock, args.primary_model, args.fallback_model)
    print(
        json.dumps(
            {
                "lock_sha256": lock_sha256,
                "model_sha256": {profile_id: identity["sha256"] for profile_id, identity in models.items()},
                "primary_source_files": source_file_count,
                "status": "PASS_SUPPLY",
            },
            sort_keys=True,
        )
    )
    return 0


def command_verify_runtime(args: argparse.Namespace) -> int:
    lock, lock_sha256 = load_lock(args.lock, args.lock_checksum)
    platform = platform_name()
    binary = _absolute_regular(args.binary, executable=True)
    _inspect_binary(binary)
    models = _model_identities(lock, args.primary_model, args.fallback_model)
    binary_identity = identity_payload(binary)
    certifications = [item for item in lock["architecture_certifications"] if item["platform"] == platform]
    certified = len(certifications) == 1 and (
        certifications[0]["binary_sha256"],
        certifications[0]["binary_size"],
    ) == (binary_identity["sha256"], binary_identity["size"])
    print(
        json.dumps(
            {
                "binary_sha256": binary_identity["sha256"],
                "certified_in_lock": certified,
                "lock_sha256": lock_sha256,
                "model_sha256": {profile_id: identity["sha256"] for profile_id, identity in models.items()},
                "platform": platform,
                "status": "PASS_RUNTIME_CANDIDATE",
            },
            sort_keys=True,
        )
    )
    return 0


def command_approve(args: argparse.Namespace) -> int:
    if not args.output.is_absolute():
        raise VoiceSTTError("approval_output_not_absolute")
    payload, lock, lock_sha256 = _approval_payload(args)
    write_private_json(args.output, payload)
    try:
        load_approval(
            args.output,
            lock=lock,
            lock_sha256=lock_sha256,
            required_scope=args.scope,
        )
    except VoiceSTTError:
        try:
            args.output.unlink()
        except OSError as cleanup_exc:
            raise VoiceSTTError("approval_cleanup_failed") from cleanup_exc
        raise
    print(json.dumps({"output": str(args.output), "scope": args.scope, "status": "PASS_APPROVAL"}, sort_keys=True))
    return 0


def command_render(args: argparse.Namespace) -> int:
    try:
        template_path = _absolute_regular(args.template)
        template = parse_json_object(template_path.read_bytes(), code="openclaw_template_invalid")
    except (OSError, VoiceSTTError) as exc:
        raise VoiceSTTError("openclaw_template_invalid") from exc
    try:
        media = template["tools"]["media"]
        audio = media["audio"]
        models = audio["models"]
    except (KeyError, TypeError) as exc:
        raise VoiceSTTError("openclaw_template_invalid") from exc
    if media.get("concurrency") != 1 or not isinstance(models, list) or len(models) != 1:
        raise VoiceSTTError("openclaw_template_invalid")
    launcher = _absolute_deployment_path(args.launcher)
    lock_path = _absolute_deployment_path(args.lock)
    checksum_path = _absolute_deployment_path(args.lock_checksum)
    approval_path = _absolute_deployment_path(args.approval)
    if not args.output.is_absolute():
        raise VoiceSTTError("openclaw_output_not_absolute")
    if args.enable:
        lock, lock_sha256 = load_lock(lock_path, checksum_path)
        if lock["customer_production_enabled"] is not True:
            raise VoiceSTTError("production_not_certified")
        launcher = _inspect_production_launcher(launcher)
        load_approval(
            approval_path,
            lock=lock,
            lock_sha256=lock_sha256,
            required_scope="customer-production",
        )
    model = models[0]
    model["command"] = str(launcher)
    model["args"] = [
        "--lock",
        str(lock_path),
        "--lock-checksum",
        str(checksum_path),
        "--approval",
        str(approval_path),
        "--language-hint",
        "auto",
        "{{MediaPath}}",
    ]
    audio["enabled"] = args.enable
    output = canonical_json(template)
    if args.output.exists() or args.output.is_symlink():
        raise VoiceSTTError("openclaw_output_exists")
    try:
        descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(output)
    except OSError as exc:
        raise VoiceSTTError("openclaw_output_failed") from exc
    print(json.dumps({"enabled": args.enable, "output": str(args.output), "status": "PASS_RENDER"}, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.set_defaults(function=None)
    subparsers = parser.add_subparsers(dest="command")

    validate = subparsers.add_parser("validate")
    validate.add_argument("--lock", type=Path, default=ROOT / "packaging/voice_stt_linux/lock.json")
    validate.add_argument("--lock-checksum", type=Path, default=ROOT / "packaging/voice_stt_linux/lock.sha256")
    validate.add_argument("--template", type=Path, default=ROOT / "packaging/voice_stt_linux/openclaw.audio.template.json")
    validate.set_defaults(function=command_validate)

    supply = subparsers.add_parser("verify-supply")
    supply.add_argument("--lock", type=Path, default=ROOT / "packaging/voice_stt_linux/lock.json")
    supply.add_argument("--lock-checksum", type=Path, default=ROOT / "packaging/voice_stt_linux/lock.sha256")
    supply.add_argument("--primary-source-dir", type=Path, required=True)
    supply.add_argument("--primary-model", type=Path, required=True)
    supply.add_argument("--fallback-model", type=Path, required=True)
    supply.set_defaults(function=command_verify_supply)

    runtime = subparsers.add_parser("verify-runtime")
    runtime.add_argument("--lock", type=Path, default=ROOT / "packaging/voice_stt_linux/lock.json")
    runtime.add_argument("--lock-checksum", type=Path, default=ROOT / "packaging/voice_stt_linux/lock.sha256")
    runtime.add_argument("--binary", type=Path, required=True)
    runtime.add_argument("--primary-model", type=Path, required=True)
    runtime.add_argument("--fallback-model", type=Path, required=True)
    runtime.set_defaults(function=command_verify_runtime)

    approve = subparsers.add_parser("approve")
    approve.add_argument("--lock", type=Path, required=True)
    approve.add_argument("--lock-checksum", type=Path, required=True)
    approve.add_argument("--binary", type=Path, required=True)
    approve.add_argument("--primary-model", type=Path, required=True)
    approve.add_argument("--fallback-model", type=Path, required=True)
    approve.add_argument("--media-root", type=Path, action="append", required=True)
    approve.add_argument("--audit-log", type=Path)
    approve.add_argument("--expires-at")
    approve.add_argument("--scope", choices=("local-evaluation", "customer-production"), required=True)
    approve.add_argument("--output", type=Path, required=True)
    approve.set_defaults(function=command_approve)

    render = subparsers.add_parser("render-openclaw")
    render.add_argument("--template", type=Path, default=ROOT / "packaging/voice_stt_linux/openclaw.audio.template.json")
    render.add_argument("--launcher", type=Path, required=True)
    render.add_argument("--lock", type=Path, required=True)
    render.add_argument("--lock-checksum", type=Path, required=True)
    render.add_argument("--approval", type=Path, required=True)
    render.add_argument("--output", type=Path, required=True)
    render.add_argument("--enable", action="store_true")
    render.set_defaults(function=command_render)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.function is None:
        return 2
    try:
        return args.function(args)
    except VoiceSTTError as exc:
        print(f"a1_voice_stt:{exc.code}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

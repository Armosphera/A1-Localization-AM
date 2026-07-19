#!/usr/bin/env python3
"""Issue and validate signed Armsoft online/hybrid acquisition activation."""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))
sys.path.insert(0, str(ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantApiProfile,
    ImmutableApiInbox,
    OnlineAcquisitionSchedule,
    OnlineActivationEvidencePaths,
    OnlineConnectorBinding,
    OnlineMirrorMappingContract,
    OnlineReleaseBinding,
    OnlineSyncStateRepository,
    ResolvedSourceSelection,
    generate_online_activation_keypair,
    issue_online_activation_receipt,
    load_online_activation_receipt,
    load_source_selection,
    online_activation_readiness,
    online_activation_receipt_sha256,
    prepare_online_activation_body,
    write_online_activation_receipt,
)
from a1_armsoft_mirror.canonical import canonical_json  # noqa: E402
from a1_armsoft_mirror.errors import ArmsoftMirrorError, ContractError  # noqa: E402
from a1_armsoft_mirror.linux_certification import connector_tree_sha256  # noqa: E402
from a1_armsoft_mirror.online_activation import (  # noqa: E402
    BASE_GATE_FILES,
    GATE_ATTESTATIONS,
    HYBRID_GATE_FILE,
)

from scripts.a1_release_tuple import A1ReleaseTupleError, validate_tuple  # noqa: E402

SAFE_ACTOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
DEFAULT_RELEASE_TUPLE = ROOT / "release/a1-suite-release-tuple.json"
DEFAULT_RELEASE_PUBLIC_KEY = ROOT / "release/a1-suite-release-public.pem"
DEFAULT_LINUX_LOCK = ROOT / "packaging/armsoft_linux_cert/lock.json"


@dataclass(frozen=True)
class RuntimeContext:
    contract: AccountantApiContract
    profile: AccountantApiProfile
    selection: ResolvedSourceSelection
    selection_sha256: str
    schedule: OnlineAcquisitionSchedule
    repository: OnlineSyncStateRepository
    inbox: ImmutableApiInbox
    inbox_public_key: Path
    mapping: OnlineMirrorMappingContract


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def _owner_bytes(path: Path, *, label: str) -> bytes:
    if not path.is_absolute():
        raise ContractError(f"{label} must use an absolute path")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= 64 * 1024
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        payload = os.read(descriptor, 64 * 1024 + 1)
        after = os.fstat(descriptor)
        if (
            len(payload) > 64 * 1024
            or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        ):
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _context(arguments: argparse.Namespace) -> RuntimeContext:
    contract = AccountantApiContract.load()
    profile = AccountantApiProfile.load(arguments.profile, contract=contract)
    selection_bytes = _owner_bytes(arguments.selection, label="Armsoft online source selection")
    selection = load_source_selection(arguments.selection, adapter_profile_path=arguments.profile)
    selection_sha256 = hashlib.sha256(selection_bytes).hexdigest()
    schedule = OnlineAcquisitionSchedule.load(
        arguments.schedule,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
    )
    return RuntimeContext(
        contract=contract,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        repository=OnlineSyncStateRepository(arguments.state, create=False),
        inbox=ImmutableApiInbox(arguments.inbox),
        inbox_public_key=arguments.inbox_public_key,
        mapping=OnlineMirrorMappingContract.load(online_contract=contract),
    )


def _release_binding(arguments: argparse.Namespace) -> OnlineReleaseBinding:
    value = validate_tuple(
        root=arguments.distribution_root,
        tuple_path=arguments.release_tuple,
        public_key_path=arguments.release_public_key,
        extracted_source=arguments.extracted_source,
    )
    body = value["body"]
    return OnlineReleaseBinding(
        tuple_sha256=hashlib.sha256(arguments.release_tuple.read_bytes()).hexdigest(),
        version=body["version"],
        source_manifest_sha256=body["source_manifest_sha256"],
        source_revision=body["source_revision"],
    )


def _connector_binding(context: RuntimeContext, arguments: argparse.Namespace) -> OnlineConnectorBinding:
    version = (CONNECTOR_ROOT / "VERSION").read_text(encoding="ascii").strip()
    return OnlineConnectorBinding(
        version=version,
        tree_sha256=connector_tree_sha256(CONNECTOR_ROOT),
        linux_lock_sha256=hashlib.sha256(arguments.linux_lock.read_bytes()).hexdigest(),
        online_contract_sha256=context.contract.digest,
        mapping_contract_sha256=context.mapping.digest,
    )


def _add_context(command: argparse.ArgumentParser) -> None:
    command.add_argument("--profile", type=Path, required=True)
    command.add_argument("--selection", type=Path, required=True)
    command.add_argument("--schedule", type=Path, required=True)
    command.add_argument("--state", type=Path, required=True)
    command.add_argument("--inbox", type=Path, required=True)
    command.add_argument("--inbox-public-key", type=Path, required=True)


def _add_release(command: argparse.ArgumentParser) -> None:
    command.add_argument("--distribution-root", type=Path, default=ROOT)
    command.add_argument("--release-tuple", type=Path, default=DEFAULT_RELEASE_TUPLE)
    command.add_argument("--release-public-key", type=Path, default=DEFAULT_RELEASE_PUBLIC_KEY)
    command.add_argument("--linux-lock", type=Path, default=DEFAULT_LINUX_LOCK)
    command.add_argument("--extracted-source", action="store_true")


def _write_new(path: Path, payload: bytes, *, mode: int) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, mode)


def _initialize_evidence_templates(
    context: RuntimeContext,
    *,
    output_dir: Path,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> int:
    if issued_at.tzinfo is None or issued_at.utcoffset() is None:
        raise ContractError("template issued_at requires a timezone")
    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise ContractError("template expires_at requires a timezone")
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    if not issued < expires <= issued + dt.timedelta(days=366):
        raise ContractError("template evidence validity window is invalid")
    target = output_dir.expanduser()
    if not target.is_absolute() or target.exists() or target.is_symlink():
        raise ContractError("template evidence directory must be a new absolute path")
    parent = os.lstat(target.parent)
    if (
        not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise ContractError("template evidence parent must be owner-only")
    os.mkdir(target, mode=0o700)
    os.chmod(target, 0o700)
    files = dict(BASE_GATE_FILES)
    if context.selection.mode == "hybrid":
        files.update(HYBRID_GATE_FILE)
    created: list[Path] = []
    try:
        for field, (filename, gate) in files.items():
            value = {
                "attestations": {name: False for name in sorted(GATE_ATTESTATIONS[gate])},
                "expires_at": expires.isoformat().replace("+00:00", "Z"),
                "gate": gate,
                "issued_at": issued.isoformat().replace("+00:00", "Z"),
                "mapping_contract_sha256": context.mapping.digest,
                "mode": context.selection.mode,
                "online_contract_sha256": context.contract.digest,
                "profile_generation": context.profile.profile_generation,
                "profile_id": context.profile.profile_id,
                "profile_sha256": context.profile.digest,
                "schedule_sha256": context.schedule.digest,
                "schema_version": 1,
                "selection_sha256": context.selection_sha256,
                "source_build": context.profile.source_build,
                "source_edition": context.profile.source_edition,
                "source_evidence_sha256": f"REPLACE_WITH_DISTINCT_SHA256_FOR_{field.upper()}",
                "source_product": context.profile.source_product,
                "source_version": context.profile.source_version,
                "status": "PENDING",
            }
            created.append(target / filename)
            _write_new(created[-1], (canonical_json(value) + "\n").encode(), mode=0o600)
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            target.rmdir()
        raise
    return len(files)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen", help="generate an owner-only Ed25519 activation keypair")
    keygen.add_argument("--private-key", type=Path, required=True)
    keygen.add_argument("--public-key", type=Path, required=True)
    readiness = commands.add_parser("readiness", help="report acquisition and production blockers")
    _add_context(readiness)
    readiness.add_argument("--require-production", action="store_true")
    templates = commands.add_parser("init-evidence", help="create bound fail-closed evidence templates")
    _add_context(templates)
    templates.add_argument("--output-dir", type=Path, required=True)
    templates.add_argument("--issued-at", type=_timestamp, required=True)
    templates.add_argument("--expires-at", type=_timestamp, required=True)
    issue = commands.add_parser("issue", help="issue a non-publishing acquisition activation receipt")
    _add_context(issue)
    _add_release(issue)
    issue.add_argument("--evidence-dir", type=Path, required=True)
    issue.add_argument("--private-key", type=Path, required=True)
    issue.add_argument("--output", type=Path, required=True)
    issue.add_argument("--actor", required=True)
    issue.add_argument("--issued-at", type=_timestamp, required=True)
    issue.add_argument("--expires-at", type=_timestamp, required=True)
    issue.add_argument("--approve-online-acquisition", action="store_true")
    validate = commands.add_parser("validate", help="validate the signed receipt and current exact state")
    _add_context(validate)
    _add_release(validate)
    validate.add_argument("--evidence-dir", type=Path, required=True)
    validate.add_argument("--receipt", type=Path, required=True)
    validate.add_argument("--public-key", type=Path, required=True)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "keygen":
            _private, public = generate_online_activation_keypair(
                arguments.private_key,
                arguments.public_key,
            )
            print(
                "[armsoft-online-activation] PASS keypair "
                f"public_file_sha256={hashlib.sha256(public.read_bytes()).hexdigest()}"
            )
            return 0
        context = _context(arguments)
        readiness = online_activation_readiness(
            profile=context.profile,
            selection=context.selection,
            schedule=context.schedule,
            repository=context.repository,
            inbox=context.inbox,
            inbox_public_key_path=context.inbox_public_key,
            mapping=context.mapping,
        )
        if arguments.command == "readiness":
            print(canonical_json({key: value for key, value in readiness.items() if key != "acquisition_baseline"}))
            if arguments.require_production and readiness["production_ready"] is not True:
                return 2
            return 0 if readiness["acquisition_ready"] else 2
        if arguments.command == "init-evidence":
            count = _initialize_evidence_templates(
                context,
                output_dir=arguments.output_dir,
                issued_at=arguments.issued_at,
                expires_at=arguments.expires_at,
            )
            print(
                "[armsoft-online-activation] PENDING "
                f"templates={count} directory={arguments.output_dir}"
            )
            return 0
        if arguments.command == "issue" and arguments.approve_online_acquisition is not True:
            print("[armsoft-online-activation] FAIL --approve-online-acquisition is required")
            return 2
        if arguments.command == "issue" and not SAFE_ACTOR.fullmatch(arguments.actor):
            print("[armsoft-online-activation] FAIL --actor is outside the safe identity contract")
            return 2
        release = _release_binding(arguments)
        connector = _connector_binding(context, arguments)
        evidence = OnlineActivationEvidencePaths.from_directory(
            arguments.evidence_dir,
            mode=context.selection.mode,
        )
        if arguments.command == "validate":
            receipt = load_online_activation_receipt(
                arguments.receipt,
                public_key_path=arguments.public_key,
                profile=context.profile,
                selection=context.selection,
                selection_sha256=context.selection_sha256,
                schedule=context.schedule,
                repository=context.repository,
                inbox=context.inbox,
                inbox_public_key_path=context.inbox_public_key,
                evidence=evidence,
                release=release,
                connector=connector,
                mapping=context.mapping,
            )
            print("[armsoft-online-activation] PASS " + canonical_json(receipt.value_free_summary()))
            return 0
        body = prepare_online_activation_body(
            profile=context.profile,
            selection=context.selection,
            selection_sha256=context.selection_sha256,
            schedule=context.schedule,
            repository=context.repository,
            inbox=context.inbox,
            inbox_public_key_path=context.inbox_public_key,
            evidence=evidence,
            release=release,
            connector=connector,
            issued_at=arguments.issued_at,
            expires_at=arguments.expires_at,
            mapping=context.mapping,
        )
        receipt = issue_online_activation_receipt(body, private_key_path=arguments.private_key)
        output = write_online_activation_receipt(arguments.output, receipt)
        print(
            "[armsoft-online-activation] PASS "
            f"receipt_sha256={online_activation_receipt_sha256(output)} "
            f"actor_sha256={hashlib.sha256(arguments.actor.encode()).hexdigest()}"
        )
        return 0
    except (ArmsoftMirrorError, A1ReleaseTupleError, OSError, ValueError) as exc:
        print(f"[armsoft-online-activation] FAIL {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

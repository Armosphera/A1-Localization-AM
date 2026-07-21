#!/usr/bin/env python3
"""Create, verify, and restore an auditable A1 Suite backup set."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

PRODUCT = "A1 Suite, built on Odoo Community 19"
SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}\Z")
KIND_RE = re.compile(r"[a-z][a-z0-9_]{0,62}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
MANIFEST_NAME = "manifest.json"
CHECKSUMS_NAME = "CHECKSUMS.sha256"
REQUIRED_KINDS = {"postgresql_dump", "odoo_filestore", "release_artifact"}


class BackupRestoreError(ValueError):
    """Raised when backup or restore evidence is unsafe or inconsistent."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise BackupRestoreError(message)


def canonical_json(value: Any) -> bytes:
    try:
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    except (TypeError, ValueError) as exc:
        raise BackupRestoreError("backup value is not canonically serializable") from exc


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_text(value: str, *, field: str, maximum: int = 256) -> str:
    _require(isinstance(value, str) and value.strip() == value and 0 < len(value) <= maximum, f"invalid {field}")
    _require(not any(ord(character) < 32 or ord(character) == 127 for character in value), f"invalid {field}")
    return value


def _safe_filename(value: str, *, field: str) -> str:
    _safe_text(value, field=field)
    _require(value not in {".", ".."} and Path(value).name == value and "/" not in value and "\\" not in value,
             f"invalid {field}")
    return value


def safe_database_name(value: str, *, field: str = "database") -> str:
    _require(isinstance(value, str) and IDENTIFIER_RE.fullmatch(value) is not None, f"invalid {field} name")
    return value


def _canonical_timestamp(value: str | None = None) -> str:
    if value is None:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BackupRestoreError("timestamp is not valid ISO-8601") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, "timestamp must include a timezone")
    normalized = parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    _require(value == normalized, "timestamp must be canonical UTC")
    return normalized


def _owned_regular(path: Path, *, label: str, maximum: int | None = None) -> os.stat_result:
    candidate = path.expanduser().absolute()
    _require(candidate.is_file() and not candidate.is_symlink(), f"{label} is missing or symbolic")
    info = candidate.stat()
    _require(stat.S_ISREG(info.st_mode), f"{label} is not a regular file")
    if maximum is not None:
        _require(info.st_size <= maximum, f"{label} exceeds its size limit")
    return info


def _private_directory(path: Path, *, create: bool = False) -> Path:
    candidate = path.expanduser().absolute()
    if create:
        candidate.mkdir(parents=True, mode=0o700, exist_ok=True)
    _require(candidate.is_dir(), f"directory is missing: {candidate}")
    resolved = candidate.resolve(strict=True)
    _require(resolved.is_dir() and not resolved.is_symlink(), f"directory cannot be resolved safely: {candidate}")
    return resolved


def _write_private(path: Path, payload: bytes) -> None:
    _require(not path.exists() and not path.is_symlink(), f"refusing to overwrite {path}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _copy_private(source: Path, target: Path) -> None:
    _owned_regular(source, label="backup component")
    _require(not target.exists() and not target.is_symlink(), f"refusing to overwrite {target}")
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with source.open("rb") as input_stream:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
        descriptor = os.open(target, flags, 0o600)
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as output_stream:
                shutil.copyfileobj(input_stream, output_stream, length=1024 * 1024)
                output_stream.flush()
                os.fsync(output_stream.fileno())
        finally:
            os.close(descriptor)


def _normalized_member_name(value: str) -> PurePosixPath | None:
    _require(isinstance(value, str), "archive path is not text")
    _require("\\" not in value and not value.startswith("/"), "filestore archive contains an unsafe path")
    while value.startswith("./"):
        value = value[2:]
    if value in {"", "."}:
        return None
    relative = PurePosixPath(value)
    _require(not relative.is_absolute() and all(part not in {"", ".", ".."} for part in relative.parts),
             "filestore archive contains an unsafe path")
    return relative


def inspect_filestore_archive(path: Path) -> dict[str, Any]:
    _owned_regular(path, label="filestore archive")
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        with tarfile.open(path, mode="r:") as archive:
            for member in archive:
                relative = _normalized_member_name(member.name)
                if relative is None:
                    _require(member.isdir(), "filestore archive root member must be a directory")
                    continue
                normalized = relative.as_posix()
                _require(normalized not in seen, f"duplicate filestore archive member: {normalized}")
                seen.add(normalized)
                _require(member.isdir() or member.isreg(), f"unsupported filestore archive member: {normalized}")
                _require(member.mode & 0o7000 == 0, f"unsafe filestore archive mode: {normalized}")
                if member.isreg():
                    _require(member.size >= 0, f"invalid filestore archive size: {normalized}")
                    files.append({"path": normalized, "size": member.size})
    except (OSError, tarfile.TarError) as exc:
        raise BackupRestoreError("filestore archive cannot be inspected") from exc
    return {"file_count": len(files), "files": files}


def create_filestore_archive(source: Path, output: Path) -> dict[str, Any]:
    source = _private_directory(source)
    _require(not output.exists() and not output.is_symlink(), f"refusing to overwrite {output}")
    output.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    try:
        with tarfile.open(output, mode="x:", format=tarfile.PAX_FORMAT) as archive:
            for path in sorted(source.rglob("*"), key=lambda item: item.relative_to(source).as_posix()):
                relative = PurePosixPath(path.relative_to(source).as_posix())
                before = path.lstat()
                _require(not stat.S_ISLNK(before.st_mode), f"filestore contains a symbolic link: {relative}")
                _require(stat.S_ISDIR(before.st_mode) or stat.S_ISREG(before.st_mode),
                         f"filestore contains an unsupported path: {relative}")
                info = tarfile.TarInfo(relative.as_posix())
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mtime = 0
                info.mode = stat.S_IMODE(before.st_mode) & 0o777
                if stat.S_ISDIR(before.st_mode):
                    info.type = tarfile.DIRTYPE
                    info.size = 0
                    archive.addfile(info)
                    continue
                info.type = tarfile.REGTYPE
                info.size = before.st_size
                with path.open("rb") as stream:
                    archive.addfile(info, stream)
                after = path.lstat()
                _require(
                    (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
                    == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
                    f"filestore changed while archiving: {relative}",
                )
        output.chmod(0o600)
        return inspect_filestore_archive(output)
    except Exception:
        output.unlink(missing_ok=True)
        raise


def extract_filestore_archive(archive_path: Path, target: Path) -> dict[str, Any]:
    inspection = inspect_filestore_archive(archive_path)
    _require(not target.exists() and not target.is_symlink(), f"restore target already exists: {target}")
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    staging = target.with_name(f".{target.name}.restore-{os.getpid()}")
    _require(not staging.exists() and not staging.is_symlink(), f"restore staging path already exists: {staging}")
    staging.mkdir(mode=0o700)
    try:
        with tarfile.open(archive_path, mode="r:") as archive:
            for member in archive:
                relative = _normalized_member_name(member.name)
                if relative is None:
                    continue
                destination = staging.joinpath(*relative.parts)
                if member.isdir():
                    destination.mkdir(parents=True, mode=0o700, exist_ok=True)
                    destination.chmod(0o700)
                    continue
                destination.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                source = archive.extractfile(member)
                _require(source is not None, f"filestore member cannot be read: {relative}")
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
                descriptor = os.open(destination, flags, 0o600)
                try:
                    with source, os.fdopen(descriptor, "wb", closefd=False) as output_stream:
                        shutil.copyfileobj(source, output_stream, length=1024 * 1024)
                        output_stream.flush()
                        os.fsync(output_stream.fileno())
                finally:
                    os.close(descriptor)
        staging.replace(target)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return inspection


def _component_record(path: Path, *, kind: str, relative: PurePosixPath, **extra: Any) -> dict[str, Any]:
    info = _owned_regular(path, label=f"{kind} component")
    record = {
        "kind": kind,
        "mode": f"{stat.S_IMODE(info.st_mode):04o}",
        "path": relative.as_posix(),
        "sha256": sha256_file(path),
        "size": info.st_size,
    }
    record.update(extra)
    return record


def seal_backup(
    *,
    database_dump: Path,
    filestore_archive: Path,
    release_artifact: Path,
    output_dir: Path,
    source_database: str,
    site: str,
    operator: str,
    generated_at: str | None = None,
    additional_components: list[tuple[str, Path]] | None = None,
) -> dict[str, Any]:
    source_database = safe_database_name(source_database, field="source database")
    site = _safe_text(site, field="site")
    operator = _safe_text(operator, field="operator")
    release_name = _safe_filename(release_artifact.name, field="release artifact filename")
    filestore = inspect_filestore_archive(filestore_archive)
    output_candidate = output_dir.expanduser().absolute()
    output_name = _safe_filename(output_candidate.name, field="backup output directory name")
    parent = _private_directory(output_candidate.parent, create=True)
    output_dir = parent / output_name
    _require(not output_dir.exists() and not output_dir.is_symlink(), f"backup output already exists: {output_dir}")
    staging = parent / f".{output_dir.name}.tmp-{os.getpid()}"
    _require(not staging.exists() and not staging.is_symlink(), f"backup staging path already exists: {staging}")
    staging.mkdir(mode=0o700)
    try:
        targets: list[tuple[str, Path, PurePosixPath, dict[str, Any]]] = [
            ("postgresql_dump", database_dump, PurePosixPath("database.dump"), {"format": "postgresql_custom"}),
            (
                "odoo_filestore",
                filestore_archive,
                PurePosixPath("filestore.tar"),
                {"file_count": filestore["file_count"], "format": "pax_tar"},
            ),
            (
                "release_artifact",
                release_artifact,
                PurePosixPath("release") / PurePosixPath(release_name),
                {"original_name": release_name},
            ),
        ]
        reserved = REQUIRED_KINDS.copy()
        for index, (kind, source) in enumerate(additional_components or []):
            _require(KIND_RE.fullmatch(kind) is not None and kind not in reserved, f"invalid component kind: {kind}")
            reserved.add(kind)
            component_name = _safe_filename(source.name, field="component filename")
            targets.append(
                (
                    kind,
                    source,
                    PurePosixPath("components") / f"{index:03d}-{component_name}",
                    {"original_name": component_name},
                )
            )

        components: list[dict[str, Any]] = []
        for kind, source, relative, extra in targets:
            target = staging.joinpath(*relative.parts)
            _copy_private(source, target)
            components.append(_component_record(target, kind=kind, relative=relative, **extra))
        components.sort(key=lambda item: (item["kind"], item["path"]))
        manifest = {
            "components": components,
            "generated_at": _canonical_timestamp(generated_at),
            "operator": operator,
            "product": PRODUCT,
            "quiesced_source_confirmed": True,
            "restore_contract": {
                "database_owner_preserved": False,
                "isolated_target_required": True,
                "source_database_overwrite_forbidden": True,
            },
            "schema_version": SCHEMA_VERSION,
            "site": site,
            "source_database": source_database,
            "status": "COMPLETE",
        }
        _write_private(staging / MANIFEST_NAME, canonical_json(manifest))
        checksum_lines = "".join(f"{item['sha256']}  {item['path']}\n" for item in components).encode()
        _write_private(staging / CHECKSUMS_NAME, checksum_lines)
        staging.replace(output_dir)
        return verify_backup(output_dir)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _strict_manifest(path: Path) -> dict[str, Any]:
    _owned_regular(path, label="backup manifest", maximum=MAX_MANIFEST_BYTES)
    payload = path.read_bytes()

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            _require(key not in result, f"backup manifest contains duplicate key: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(payload, object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BackupRestoreError("backup manifest is not valid JSON") from exc
    _require(isinstance(value, dict) and payload == canonical_json(value), "backup manifest is not canonical JSON")
    return value


def verify_backup(backup_dir: Path) -> dict[str, Any]:
    backup_dir = _private_directory(backup_dir)
    manifest_path = backup_dir / MANIFEST_NAME
    checksums_path = backup_dir / CHECKSUMS_NAME
    manifest = _strict_manifest(manifest_path)
    expected_manifest_keys = {
        "components",
        "generated_at",
        "operator",
        "product",
        "quiesced_source_confirmed",
        "restore_contract",
        "schema_version",
        "site",
        "source_database",
        "status",
    }
    _require(set(manifest) == expected_manifest_keys, "backup manifest fields drifted")
    _require(
        manifest["schema_version"] == SCHEMA_VERSION
        and manifest["product"] == PRODUCT
        and manifest["status"] == "COMPLETE"
        and manifest["quiesced_source_confirmed"] is True,
        "backup manifest header is invalid",
    )
    safe_database_name(manifest["source_database"], field="source database")
    _safe_text(manifest["site"], field="site")
    _safe_text(manifest["operator"], field="operator")
    _canonical_timestamp(manifest["generated_at"])
    _require(
        manifest["restore_contract"]
        == {
            "database_owner_preserved": False,
            "isolated_target_required": True,
            "source_database_overwrite_forbidden": True,
        },
        "backup restore contract drifted",
    )
    components = manifest["components"]
    _require(isinstance(components, list) and components, "backup manifest has no components")
    kinds: set[str] = set()
    paths: set[str] = set()
    expected_files = {MANIFEST_NAME, CHECKSUMS_NAME}
    checksum_lines = []
    filestore_record: dict[str, Any] | None = None
    for component in components:
        _require(isinstance(component, dict), "backup component is not an object")
        required = {"kind", "mode", "path", "sha256", "size"}
        _require(required.issubset(component), "backup component fields are incomplete")
        kind = component["kind"]
        _require(isinstance(kind, str) and KIND_RE.fullmatch(kind) is not None and kind not in kinds,
                 f"invalid or duplicate backup component kind: {kind}")
        kinds.add(kind)
        if kind == "postgresql_dump":
            _require(set(component) == required | {"format"} and component["format"] == "postgresql_custom",
                     "PostgreSQL backup component contract drifted")
        elif kind == "odoo_filestore":
            _require(
                set(component) == required | {"file_count", "format"}
                and component["format"] == "pax_tar"
                and isinstance(component["file_count"], int)
                and component["file_count"] >= 0,
                "filestore backup component contract drifted",
            )
        else:
            _require(
                set(component) == required | {"original_name"}
                and component["original_name"] == _safe_filename(component["original_name"], field="component name"),
                f"backup component contract drifted: {kind}",
            )
        relative = _normalized_member_name(component["path"])
        _require(relative is not None and relative.as_posix() == component["path"], "backup component path is invalid")
        _require(component["path"] not in paths, "backup component path is duplicated")
        paths.add(component["path"])
        expected_files.add(component["path"])
        path = backup_dir.joinpath(*relative.parts)
        info = _owned_regular(path, label=f"{kind} component")
        _require(
            isinstance(component["size"], int)
            and component["size"] == info.st_size
            and isinstance(component["sha256"], str)
            and SHA256_RE.fullmatch(component["sha256"]) is not None
            and component["sha256"] == sha256_file(path)
            and component["mode"] == f"{stat.S_IMODE(info.st_mode):04o}"
            and stat.S_IMODE(info.st_mode) & 0o077 == 0,
            f"backup component integrity failed: {kind}",
        )
        checksum_lines.append(f"{component['sha256']}  {component['path']}\n")
        if kind == "odoo_filestore":
            filestore_record = component
    _require(REQUIRED_KINDS.issubset(kinds), "backup set lacks required components")
    _owned_regular(checksums_path, label="backup checksum manifest")
    _require(checksums_path.read_text(encoding="utf-8") == "".join(checksum_lines), "backup checksums drifted")
    _require(stat.S_IMODE(manifest_path.stat().st_mode) & 0o077 == 0, "backup manifest permissions are too broad")
    _require(stat.S_IMODE(checksums_path.stat().st_mode) & 0o077 == 0, "backup checksums permissions are too broad")

    actual_files: set[str] = set()
    for path in backup_dir.rglob("*"):
        relative = path.relative_to(backup_dir).as_posix()
        mode = path.lstat().st_mode
        _require(not stat.S_ISLNK(mode), f"backup set contains a symbolic link: {relative}")
        _require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), f"backup set contains an unsupported path: {relative}")
        if stat.S_ISREG(mode):
            actual_files.add(relative)
    _require(actual_files == expected_files, "backup set contains missing or unlisted files")
    _require(filestore_record is not None, "backup set lacks filestore evidence")
    filestore = inspect_filestore_archive(backup_dir / filestore_record["path"])
    _require(
        filestore_record.get("format") == "pax_tar"
        and filestore_record.get("file_count") == filestore["file_count"],
        "filestore backup metadata differs",
    )
    return {
        "backup_dir": str(backup_dir),
        "component_count": len(components),
        "filestore_file_count": filestore["file_count"],
        "manifest": manifest,
        "manifest_sha256": sha256_file(manifest_path),
        "status": "PASS_BACKUP_VERIFICATION",
    }


def component_path(backup_dir: Path, manifest: dict[str, Any], kind: str) -> Path:
    component = next((item for item in manifest["components"] if item["kind"] == kind), None)
    _require(component is not None, f"backup component is missing: {kind}")
    relative = _normalized_member_name(component["path"])
    _require(relative is not None, f"backup component path is invalid: {kind}")
    return _private_directory(backup_dir).joinpath(*relative.parts)


def _resolve_binary(value: str, *, label: str) -> str:
    path = shutil.which(value) if "/" not in value else value
    _require(path is not None and Path(path).is_file() and os.access(path, os.X_OK), f"{label} is unavailable")
    return str(path)


def _postgres_command(binary: str, *, host: str, port: int, user: str, database: str | None = None) -> list[str]:
    command = [binary, "--host", host, "--port", str(port), "--username", user]
    if database is not None:
        command.extend(["--dbname", database])
    return command


def _postgres_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["LC_ALL"] = "C"
    password_file = environment.get("PGPASSFILE")
    if password_file:
        info = _owned_regular(Path(password_file), label="PGPASSFILE", maximum=1024 * 1024)
        _require(stat.S_IMODE(info.st_mode) == 0o600, "PGPASSFILE must use mode 0600")
    return environment


def _run_external(command: list[str], *, label: str, stdin: Path | None = None) -> None:
    input_stream = stdin.open("rb") if stdin is not None else None
    try:
        result = subprocess.run(
            command,
            stdin=input_stream,
            capture_output=True,
            check=False,
            timeout=4 * 60 * 60,
            env=_postgres_environment(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BackupRestoreError(f"{label} could not run") from exc
    finally:
        if input_stream is not None:
            input_stream.close()
    if result.returncode:
        detail = result.stderr.decode(errors="replace")[-2000:].strip()
        raise BackupRestoreError(f"{label} failed with exit code {result.returncode}: {detail}")


def create_backup(arguments: argparse.Namespace) -> dict[str, Any]:
    _require(arguments.acknowledge_quiesced is True, "--acknowledge-quiesced is required")
    database = safe_database_name(arguments.database)
    source_filestore = _private_directory(arguments.filestore_root) / database
    _require(source_filestore.is_dir() and not source_filestore.is_symlink(), "database filestore is missing or symbolic")
    pg_dump = _resolve_binary(arguments.pg_dump, label="pg_dump")
    with tempfile.TemporaryDirectory(prefix="a1-backup-acquisition-") as temporary:
        temporary_path = Path(temporary)
        dump = temporary_path / "database.dump"
        archive = temporary_path / "filestore.tar"
        command = _postgres_command(
            pg_dump,
            host=arguments.pg_host,
            port=arguments.pg_port,
            user=arguments.pg_user,
            database=database,
        )
        command.extend(["--format=custom", "--no-owner", "--no-privileges", "--file", str(dump)])
        _run_external(command, label="PostgreSQL backup")
        dump.chmod(0o600)
        create_filestore_archive(source_filestore, archive)
        return seal_backup(
            database_dump=dump,
            filestore_archive=archive,
            release_artifact=arguments.release_artifact,
            output_dir=arguments.output_dir,
            source_database=database,
            site=arguments.site,
            operator=arguments.operator,
            generated_at=arguments.generated_at,
            additional_components=arguments.component,
        )


def restore_backup(arguments: argparse.Namespace) -> dict[str, Any]:
    _require(arguments.acknowledge_isolated_target is True, "--acknowledge-isolated-target is required")
    verified = verify_backup(arguments.backup_dir)
    manifest = verified["manifest"]
    source_database = safe_database_name(manifest["source_database"], field="source database")
    target_database = safe_database_name(arguments.target_database, field="target database")
    _require(target_database != source_database, "restore target must differ from the source database")
    filestore_root = _private_directory(arguments.target_filestore_root, create=True)
    target_filestore = filestore_root / target_database
    _require(not target_filestore.exists() and not target_filestore.is_symlink(), "target filestore already exists")
    receipt = arguments.receipt.expanduser().absolute()
    _safe_filename(receipt.name, field="restore receipt filename")
    _require(not receipt.exists() and not receipt.is_symlink(), "restore receipt already exists")
    createdb = _resolve_binary(arguments.createdb, label="createdb")
    pg_restore = _resolve_binary(arguments.pg_restore, label="pg_restore")
    create_command = _postgres_command(
        createdb,
        host=arguments.pg_host,
        port=arguments.pg_port,
        user=arguments.pg_user,
    )
    create_command.extend(["--template=template0", "--encoding=UTF8", target_database])
    _run_external(create_command, label="isolated target database creation")
    dump = component_path(arguments.backup_dir, manifest, "postgresql_dump")
    restore_command = _postgres_command(
        pg_restore,
        host=arguments.pg_host,
        port=arguments.pg_port,
        user=arguments.pg_user,
        database=target_database,
    )
    restore_command.extend(["--exit-on-error", "--no-owner", "--no-privileges", str(dump)])
    _run_external(restore_command, label="PostgreSQL restore")
    filestore = component_path(arguments.backup_dir, manifest, "odoo_filestore")
    extracted = extract_filestore_archive(filestore, target_filestore)
    additional = [item for item in manifest["components"] if item["kind"] not in REQUIRED_KINDS]
    restored_components: list[dict[str, Any]] = []
    if additional:
        _require(arguments.target_component_root is not None, "--target-component-root is required for this backup")
        component_candidate = arguments.target_component_root.expanduser().absolute()
        component_name = _safe_filename(component_candidate.name, field="target component directory name")
        component_parent = _private_directory(component_candidate.parent, create=True)
        component_root = component_parent / component_name
        _require(
            not component_root.exists() and not component_root.is_symlink(),
            "target component directory already exists",
        )
        component_root.mkdir(mode=0o700)
        try:
            for item in additional:
                kind = item["kind"]
                source = component_path(arguments.backup_dir, manifest, kind)
                target = component_root / f"{kind}--{item['original_name']}"
                _copy_private(source, target)
                restored_components.append(
                    {
                        "kind": kind,
                        "path": target.name,
                        "sha256": sha256_file(target),
                        "status": "RESTORED_NOT_ACTIVATED",
                    }
                )
        except Exception:
            shutil.rmtree(component_root, ignore_errors=True)
            raise
    payload = {
        "backup_manifest_sha256": verified["manifest_sha256"],
        "database_restore": "PASS",
        "filestore_file_count": extracted["file_count"],
        "filestore_restore": "PASS",
        "generated_at": _canonical_timestamp(),
        "product": PRODUCT,
        "restored_components": restored_components,
        "schema_version": SCHEMA_VERSION,
        "source_database": source_database,
        "status": "PASS_ISOLATED_RESTORE",
        "target_database": target_database,
    }
    receipt_parent = _private_directory(receipt.parent, create=True)
    receipt = receipt_parent / receipt.name
    _write_private(receipt, canonical_json(payload))
    return payload


def _component_argument(value: str) -> tuple[str, Path]:
    kind, separator, raw_path = value.partition("=")
    if not separator:
        raise argparse.ArgumentTypeError("component must use KIND=PATH")
    if KIND_RE.fullmatch(kind) is None or kind in REQUIRED_KINDS:
        raise argparse.ArgumentTypeError("component kind is invalid or reserved")
    return kind, Path(raw_path).expanduser().absolute()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("--database", required=True)
    backup.add_argument("--filestore-root", type=Path, required=True)
    backup.add_argument("--release-artifact", type=Path, required=True)
    backup.add_argument("--output-dir", type=Path, required=True)
    backup.add_argument("--site", required=True)
    backup.add_argument("--operator", required=True)
    backup.add_argument("--generated-at")
    backup.add_argument("--component", type=_component_argument, action="append", default=[])
    backup.add_argument("--pg-host", default=os.environ.get("PGHOST", "localhost"))
    backup.add_argument("--pg-port", type=int, default=int(os.environ.get("PGPORT", "5432")))
    backup.add_argument("--pg-user", default=os.environ.get("PGUSER", "odoo"))
    backup.add_argument("--pg-dump", default=os.environ.get("A1_PG_DUMP", "pg_dump"))
    backup.add_argument("--acknowledge-quiesced", action="store_true")

    verify = commands.add_parser("verify")
    verify.add_argument("--backup-dir", type=Path, required=True)

    restore = commands.add_parser("restore")
    restore.add_argument("--backup-dir", type=Path, required=True)
    restore.add_argument("--target-database", required=True)
    restore.add_argument("--target-filestore-root", type=Path, required=True)
    restore.add_argument("--target-component-root", type=Path)
    restore.add_argument("--receipt", type=Path, required=True)
    restore.add_argument("--pg-host", default=os.environ.get("PGHOST", "localhost"))
    restore.add_argument("--pg-port", type=int, default=int(os.environ.get("PGPORT", "5432")))
    restore.add_argument("--pg-user", default=os.environ.get("PGUSER", "odoo"))
    restore.add_argument("--createdb", default=os.environ.get("A1_CREATEDB", "createdb"))
    restore.add_argument("--pg-restore", default=os.environ.get("A1_PG_RESTORE", "pg_restore"))
    restore.add_argument("--acknowledge-isolated-target", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    try:
        if arguments.command == "backup":
            result = create_backup(arguments)
        elif arguments.command == "restore":
            result = restore_backup(arguments)
        else:
            result = verify_backup(arguments.backup_dir)
    except (BackupRestoreError, OSError) as exc:
        print(f"[a1-backup] FAIL {exc}", file=os.sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

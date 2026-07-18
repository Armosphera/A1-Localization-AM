from __future__ import annotations

import hashlib
import io
import json
import stat
import tarfile
from argparse import Namespace
from pathlib import Path

import pytest

from scripts.backup_restore import (
    BackupRestoreError,
    canonical_json,
    create_filestore_archive,
    extract_filestore_archive,
    inspect_filestore_archive,
    main,
    restore_backup,
    seal_backup,
    sha256_file,
    verify_backup,
)

ROOT = Path(__file__).resolve().parents[1]


def _backup_fixture(tmp_path: Path) -> tuple[Path, Path]:
    filestore = tmp_path / "filestore"
    (filestore / "ab").mkdir(parents=True)
    (filestore / "ab" / "attachment").write_bytes(b"immutable attachment\n")
    (filestore / "empty").mkdir()
    archive = tmp_path / "filestore.tar"
    create_filestore_archive(filestore, archive)
    dump = tmp_path / "database.dump"
    dump.write_bytes(b"PGDMP\x01\x0f synthetic contract fixture")
    dump.chmod(0o600)
    release = tmp_path / "release.zip"
    release.write_bytes(b"exact release artifact")
    release.chmod(0o600)
    output = tmp_path / "backup-set"
    seal_backup(
        database_dump=dump,
        filestore_archive=archive,
        release_artifact=release,
        output_dir=output,
        source_database="a1_source",
        site="test-site",
        operator="test-operator",
        generated_at="2026-07-18T00:00:00Z",
    )
    return output, filestore


def test_filestore_archive_is_deterministic_and_round_trips(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "nested").mkdir(parents=True)
    (source / "nested" / "one.bin").write_bytes(b"one")
    (source / "two.bin").write_bytes(b"two")
    first = tmp_path / "first.tar"
    second = tmp_path / "second.tar"

    first_result = create_filestore_archive(source, first)
    second_result = create_filestore_archive(source, second)

    assert first_result == second_result
    assert first_result["file_count"] == 2
    assert sha256_file(first) == sha256_file(second)
    restored = tmp_path / "restored"
    assert extract_filestore_archive(first, restored)["file_count"] == 2
    assert (restored / "nested" / "one.bin").read_bytes() == b"one"
    assert (restored / "two.bin").read_bytes() == b"two"


def test_backup_set_is_canonical_private_complete_and_verifiable(tmp_path: Path) -> None:
    output, _source = _backup_fixture(tmp_path)

    result = verify_backup(output)

    manifest_path = output / "manifest.json"
    manifest = result["manifest"]
    assert result["status"] == "PASS_BACKUP_VERIFICATION"
    assert result["component_count"] == 3
    assert result["filestore_file_count"] == 1
    assert manifest_path.read_bytes() == canonical_json(manifest)
    assert {item["kind"] for item in manifest["components"]} == {
        "postgresql_dump",
        "odoo_filestore",
        "release_artifact",
    }
    for path in output.rglob("*"):
        if path.is_file():
            assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def test_backup_verification_rejects_tampering_and_unlisted_files(tmp_path: Path) -> None:
    output, _source = _backup_fixture(tmp_path)
    dump = output / "database.dump"
    dump.write_bytes(dump.read_bytes() + b"tampered")
    with pytest.raises(BackupRestoreError, match="component integrity failed"):
        verify_backup(output)

    output, _source = _backup_fixture(tmp_path / "second")
    extra = output / "unlisted.txt"
    extra.write_text("not in manifest", encoding="utf-8")
    extra.chmod(0o600)
    with pytest.raises(BackupRestoreError, match="missing or unlisted"):
        verify_backup(output)


def test_filestore_archive_rejects_traversal_and_links(tmp_path: Path) -> None:
    traversal = tmp_path / "traversal.tar"
    with tarfile.open(traversal, mode="w") as archive:
        info = tarfile.TarInfo("../escape")
        payload = b"escape"
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    with pytest.raises(BackupRestoreError, match="unsafe path"):
        inspect_filestore_archive(traversal)

    linked = tmp_path / "linked.tar"
    with tarfile.open(linked, mode="w") as archive:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        archive.addfile(info)
    with pytest.raises(BackupRestoreError, match="unsupported"):
        inspect_filestore_archive(linked)


def test_filestore_source_rejects_symbolic_links(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    outside = tmp_path / "outside"
    outside.write_text("outside", encoding="utf-8")
    (source / "link").symlink_to(outside)

    with pytest.raises(BackupRestoreError, match="symbolic link"):
        create_filestore_archive(source, tmp_path / "archive.tar")


def test_restore_refuses_the_source_database_before_external_commands(tmp_path: Path, capsys) -> None:
    output, _source = _backup_fixture(tmp_path)
    receipt = tmp_path / "receipt.json"

    assert (
        main(
            [
                "restore",
                "--backup-dir",
                str(output),
                "--target-database",
                "a1_source",
                "--target-filestore-root",
                str(tmp_path / "restore-root"),
                "--receipt",
                str(receipt),
                "--acknowledge-isolated-target",
            ]
        )
        == 1
    )
    assert "target must differ" in capsys.readouterr().err
    assert not receipt.exists()


def test_deployed_site_docker_restore_refuses_source_database_before_docker(tmp_path: Path, capsys) -> None:
    from scripts.run_odoo_install_harness import run_site_restore

    output, _source = _backup_fixture(tmp_path)
    assert (
        run_site_restore(
            "docker-must-not-run",
            tmp_path / "compose.yml",
            ROOT,
            backup_dir=output,
            evidence_output=tmp_path / "site-evidence.json",
            target_database="a1_source",
        )
        == 1
    )
    assert "target must differ" in capsys.readouterr().err


def test_backup_manifest_hash_binds_the_exact_component_inventory(tmp_path: Path) -> None:
    output, _source = _backup_fixture(tmp_path)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    expected = "".join(f"{item['sha256']}  {item['path']}\n" for item in manifest["components"])

    assert (output / "CHECKSUMS.sha256").read_text(encoding="utf-8") == expected
    assert hashlib.sha256(canonical_json(manifest)).hexdigest() == sha256_file(output / "manifest.json")


def test_operator_wrappers_are_real_and_fail_closed() -> None:
    backup = (ROOT / "scripts/backup.sh").read_text(encoding="utf-8")
    restore = (ROOT / "scripts/restore_test.sh").read_text(encoding="utf-8")

    assert "placeholder" not in backup.lower()
    assert "placeholder" not in restore.lower()
    assert "A1_BACKUP_QUIESCED" in backup
    assert "A1_BACKUP_STORAGE_ENCRYPTED" in backup
    assert "A1_CONFIGURATION_SNAPSHOT" in backup
    assert "A1_RESTORE_ISOLATED_TARGET" in restore
    assert "A1_RESTORE_TARGET_COMPONENT_ROOT" in restore
    assert "backup_restore.py" in backup
    assert "backup_restore.py" in restore


def test_restore_preserves_optional_components_without_activating_them(tmp_path: Path, monkeypatch) -> None:
    output, source_filestore = _backup_fixture(tmp_path)
    snapshot = tmp_path / "site-configuration.tar"
    snapshot.write_bytes(b"secret-free deployed configuration")
    snapshot.chmod(0o600)
    rebuilt = tmp_path / "backup-with-components"
    manifest = verify_backup(output)["manifest"]
    seal_backup(
        database_dump=output / "database.dump",
        filestore_archive=output / "filestore.tar",
        release_artifact=output / "release" / "release.zip",
        output_dir=rebuilt,
        source_database=manifest["source_database"],
        site=manifest["site"],
        operator=manifest["operator"],
        generated_at=manifest["generated_at"],
        additional_components=[("site_configuration", snapshot)],
    )
    monkeypatch.setattr("scripts.backup_restore._resolve_binary", lambda _value, *, label: f"/{label}")
    monkeypatch.setattr("scripts.backup_restore._run_external", lambda *args, **kwargs: None)
    receipt = tmp_path / "receipts" / "restore.json"
    result = restore_backup(
        Namespace(
            acknowledge_isolated_target=True,
            backup_dir=rebuilt,
            createdb="createdb",
            pg_host="localhost",
            pg_port=5432,
            pg_restore="pg_restore",
            pg_user="odoo",
            receipt=receipt,
            target_component_root=tmp_path / "restored-components",
            target_database="a1_target",
            target_filestore_root=tmp_path / "restored-filestore",
        )
    )

    assert (tmp_path / "restored-filestore" / "a1_target" / "ab" / "attachment").read_bytes() == (
        source_filestore / "ab" / "attachment"
    ).read_bytes()
    restored = tmp_path / "restored-components" / "site_configuration--site-configuration.tar"
    assert restored.read_bytes() == snapshot.read_bytes()
    assert result["restored_components"] == [
        {
            "kind": "site_configuration",
            "path": restored.name,
            "sha256": sha256_file(snapshot),
            "status": "RESTORED_NOT_ACTIVATED",
        }
    ]
    assert json.loads(receipt.read_text(encoding="utf-8"))["status"] == "PASS_ISOLATED_RESTORE"

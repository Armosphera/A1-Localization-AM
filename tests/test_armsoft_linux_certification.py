from __future__ import annotations

import copy
import hashlib
import json
import shutil
import stat
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
CERT_ROOT = ROOT / "packaging/armsoft_linux_cert"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_armsoft_mirror.canonical import canonical_json, digest  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.linux_certification import (  # noqa: E402
    connector_tree_manifest,
    connector_tree_sha256,
    load_linux_certification_lock,
    parse_canonical_linux_json,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)
from a1_armsoft_mirror.version import LINUX_CERTIFICATION_VERSION, __version__  # noqa: E402

from scripts.run_armsoft_linux_certification import (  # noqa: E402
    EXPECTED_ENTRYPOINT,
    prepare_minimal_build_context,
    validate_base_image_index,
    validate_container_inspection,
    validate_harness_files,
)


def locked() -> tuple[dict, str]:
    return load_linux_certification_lock(CERT_ROOT / "lock.json", CERT_ROOT / "lock.sha256")


def runtime_receipt(lock: dict, architecture: str, certified_at: str) -> dict:
    return {
        "architecture": architecture,
        "certified_at": certified_at,
        "connector_tree_sha256": connector_tree_sha256(CONNECTOR_ROOT),
        "connector_version": lock["connector_version"],
        "cffi_version": lock["python_packages"]["cffi"],
        "contract_sha256": lock["contract_sha256"],
        "cryptography_version": lock["python_packages"]["cryptography"],
        "customer_profile_bound": False,
        "ed25519_self_test": True,
        "effective_gid": 10001,
        "effective_uid": 10001,
        "expected_odbc_driver": lock["expected_odbc_driver"],
        "libodbc_loaded": True,
        "network_operation_attempted": False,
        "odbc_driver_names": ["FreeTDS"],
        "platform": "linux",
        "pointer_bits": 64,
        "private_data_emitted": False,
        "production_customer_certified": False,
        "pyodbc_version": lock["python_packages"]["pyodbc"],
        "pycparser_version": lock["python_packages"]["pycparser"],
        "python_implementation": "CPython",
        "python_version": lock["python_version"],
        "schema_version": 1,
        "source_connection_attempted": False,
        "status": "PASS_NATIVE_LINUX_RUNTIME",
        "tdsodbc_package_version": lock["linux_packages"]["tdsodbc"],
        "unixodbc_package_version": lock["linux_packages"]["unixodbc"],
    }


def matrix_receipt(lock: dict, lock_sha256: str) -> dict:
    tree_sha256 = connector_tree_sha256(CONNECTOR_ROOT)
    platforms = []
    for index, (platform_name, timestamp) in enumerate(
        (("linux/amd64", "2026-07-16T10:00:00Z"), ("linux/arm64", "2026-07-16T10:01:00Z")),
        start=1,
    ):
        runtime = runtime_receipt(lock, platform_name.split("/", 1)[1], timestamp)
        platforms.append(
            {
                "base_manifest_sha256": lock["platform_manifests"][platform_name],
                "built_image_id": f"sha256:{index:064x}",
                "container_controls": copy.deepcopy(lock["runtime_controls"]),
                "platform": platform_name,
                "runtime_receipt": runtime,
                "runtime_receipt_sha256": digest(runtime),
            }
        )
    return {
        "base_image": lock["base_image"],
        "base_image_index_sha256": lock["base_image_index_sha256"],
        "certification_version": lock["certification_version"],
        "certified_at": "2026-07-16T10:02:00Z",
        "connector_tree_sha256": tree_sha256,
        "live_sql_connection_tested": False,
        "lock_sha256": lock_sha256,
        "microsoft_odbc_driver_certified": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_customer_certified": False,
        "schema_version": 1,
        "source_connection_attempted": False,
        "status": "PASS_NATIVE_LINUX_MATRIX",
    }


def test_lock_checksum_identity_and_runtime_controls_are_exact():
    lock, lock_sha256 = locked()
    assert lock_sha256 == hashlib.sha256((CERT_ROOT / "lock.json").read_bytes()).hexdigest()
    assert (CONNECTOR_ROOT / "VERSION").read_text(encoding="ascii").strip() == __version__
    assert lock["connector_version"] == __version__
    assert lock["certification_version"] == LINUX_CERTIFICATION_VERSION
    assert lock["expected_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["platform_variants"] == {"linux/amd64": "", "linux/arm64": "v8"}
    validate_harness_files(lock=lock)
    assert lock["runtime_controls"] == {
        "cap_drop": "ALL",
        "memory_bytes": 268435456,
        "nano_cpus": 1000000000,
        "network_mode": "none",
        "no_new_privileges": True,
        "pids_limit": 64,
        "read_only_rootfs": True,
        "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=16777216",
        "user": "10001:10001",
    }


def test_lock_rejects_boolean_schema_and_malformed_nested_shape(tmp_path):
    lock, _ = locked()
    for mutation in (
        lambda value: value.__setitem__("schema_version", True),
        lambda value: value.__setitem__("runtime_controls", []),
    ):
        candidate = copy.deepcopy(lock)
        mutation(candidate)
        lock_path = tmp_path / f"lock-{len(list(tmp_path.iterdir()))}.json"
        lock_path.write_text(json.dumps(candidate, sort_keys=True) + "\n", encoding="utf-8")
        digest_path = tmp_path / f"{lock_path.stem}.sha256"
        digest_path.write_text(f"{hashlib.sha256(lock_path.read_bytes()).hexdigest()}  {lock_path.name}\n", encoding="ascii")
        with pytest.raises(ContractError):
            load_linux_certification_lock(lock_path, digest_path)


def test_connector_manifest_is_stable_and_detects_changes_and_symlinks(tmp_path):
    first = connector_tree_sha256(CONNECTOR_ROOT)
    assert first == connector_tree_sha256(CONNECTOR_ROOT)
    copied = tmp_path / "connector"
    shutil.copytree(CONNECTOR_ROOT, copied)
    (copied / "VERSION").write_text("0.1.1\n", encoding="ascii")
    assert connector_tree_sha256(copied) != first
    symlink = tmp_path / "connector-link"
    symlink.symlink_to(CONNECTOR_ROOT, target_is_directory=True)
    with pytest.raises(ContractError, match="symbolic link"):
        connector_tree_sha256(symlink)


def test_minimal_context_contains_no_unrelated_or_private_files(tmp_path):
    context = tmp_path / "context"
    prepare_minimal_build_context(context)
    actual = {path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()}
    expected = {
        f"connectors/a1_armsoft_mirror/{item['path']}" for item in connector_tree_manifest(CONNECTOR_ROOT)
    }
    expected.update(
        {
            "packaging/armsoft_linux_cert/Dockerfile",
            "packaging/armsoft_linux_cert/lock.json",
            "packaging/armsoft_linux_cert/lock.sha256",
            "packaging/armsoft_linux_cert/requirements.lock",
        }
    )
    assert actual == expected
    assert not any("private" in item.casefold() or "secret" in item.casefold() for item in actual)


def test_canonical_parser_rejects_duplicates_noncanonical_and_oversize():
    parsed = parse_canonical_linux_json('{"a":1}\n', label="test receipt")
    assert parsed == {"a": 1}
    for value in ('{"a":1,"a":2}\n', '{ "a": 1 }\n', b"x" * (128 * 1024 + 1)):
        with pytest.raises(ContractError):
            parse_canonical_linux_json(value, label="test receipt")


def test_runtime_and_matrix_receipts_validate_and_write_owner_only(tmp_path):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    for platform in receipt["platforms"]:
        validate_linux_runtime_receipt(platform["runtime_receipt"], lock=lock)
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    private = tmp_path / "evidence"
    private.mkdir(mode=0o700)
    private.chmod(0o700)
    output = write_linux_matrix_receipt(
        private / "matrix.json",
        receipt,
        lock=lock,
        lock_sha256=lock_sha256,
    )
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert output.read_text(encoding="utf-8") == canonical_json(receipt) + "\n"


@pytest.mark.parametrize(
    ("mutator", "message"),
    [
        (lambda receipt: receipt["platforms"].pop(), "coverage"),
        (lambda receipt: receipt["platforms"][0]["container_controls"].update(network_mode="bridge"), "bound"),
        (lambda receipt: receipt["platforms"][0]["runtime_receipt"].update(effective_uid=0), "identity"),
        (lambda receipt: receipt["platforms"][0]["runtime_receipt"].update(source_connection_attempted=True), "boundary"),
        (lambda receipt: receipt.update(production_customer_certified=True), "overclaims"),
        (
            lambda receipt: receipt["platforms"][1].update(
                built_image_id=receipt["platforms"][0]["built_image_id"]
            ),
            "distinct",
        ),
        (lambda receipt: receipt["platforms"][0].update(runtime_receipt_sha256="0" * 64), "bound"),
    ],
)
def test_matrix_rejects_weakened_or_unbound_evidence(mutator, message):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    mutator(receipt)
    with pytest.raises(ContractError, match=message):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


def test_writer_rejects_symlink_parent(tmp_path):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    real.chmod(0o700)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(ContractError, match="owner-only"):
        write_linux_matrix_receipt(link / "matrix.json", receipt, lock=lock, lock_sha256=lock_sha256)


def test_base_index_requires_exact_locked_platform_manifests():
    lock, _ = locked()
    payload = {
        "manifests": [
            {
                "digest": f"sha256:{lock['platform_manifests'][platform_name]}",
                "platform": {
                    "architecture": platform_name.split("/", 1)[1],
                    "os": "linux",
                    **({"variant": "v8"} if platform_name == "linux/arm64" else {}),
                },
            }
            for platform_name in lock["expected_platforms"]
        ]
    }
    validate_base_image_index(json.dumps(payload), lock=lock)
    payload["manifests"][0]["digest"] = "sha256:" + "0" * 64
    with pytest.raises(ContractError, match="differ"):
        validate_base_image_index(json.dumps(payload), lock=lock)


def test_container_inspection_enforces_nonroot_no_network_and_bounded_runtime():
    lock, lock_sha256 = locked()
    tree_sha256 = connector_tree_sha256(CONNECTOR_ROOT)
    image_id = "sha256:" + "a" * 64
    image = {
        "Architecture": "amd64",
        "Config": {
            "Labels": {
                "org.a1-suite.armsoft.certification-lock-sha256": lock_sha256,
                "org.a1-suite.armsoft.connector-tree-sha256": tree_sha256,
                "org.a1-suite.armsoft.value-free": "true",
            },
            "User": "10001:10001",
        },
        "Id": image_id,
        "Os": "linux",
    }
    host = {
        "Binds": None,
        "CapDrop": ["ALL"],
        "Memory": 268435456,
        "Mounts": None,
        "NanoCpus": 1000000000,
        "NetworkMode": "none",
        "PidsLimit": 64,
        "PortBindings": {},
        "Privileged": False,
        "ReadonlyRootfs": True,
        "RestartPolicy": {"Name": "no"},
        "SecurityOpt": ["no-new-privileges"],
        "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=16777216"},
    }
    container = {
        "Config": {
            "Entrypoint": EXPECTED_ENTRYPOINT,
            "Env": ["HOME=/tmp", "PYTHONUNBUFFERED=1"],
            "User": "10001:10001",
        },
        "HostConfig": host,
        "Image": image_id,
        "Mounts": [],
        "NetworkSettings": {"Ports": {}},
        "State": {"ExitCode": 0},
    }
    assert (
        validate_container_inspection(
            container,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
            tree_sha256=tree_sha256,
        )
        == image_id
    )
    weakened = copy.deepcopy(container)
    weakened["HostConfig"]["NetworkMode"] = "bridge"
    with pytest.raises(ContractError, match="controls"):
        validate_container_inspection(
            weakened,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
            tree_sha256=tree_sha256,
        )


def test_dockerfile_and_context_policy_are_pinned_and_value_free():
    dockerfile = (CERT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    ignore = (CERT_ROOT / "Dockerfile.dockerignore").read_text(encoding="utf-8")
    assert "python:3.12.11-slim-bookworm@sha256:" in dockerfile
    assert '"tdsodbc=${TDSODBC_VERSION}"' in dockerfile
    assert '"unixodbc=${UNIXODBC_VERSION}"' in dockerfile
    assert "--require-hashes" in dockerfile
    assert "requirements.lock" in dockerfile
    assert "USER 10001:10001" in dockerfile
    assert "CERTIFICATION_LOCK_SHA256" in dockerfile
    assert "CONNECTOR_TREE_SHA256" in dockerfile
    assert "microsoft" not in dockerfile.casefold()
    assert ignore.splitlines()[0] == "**"
    assert "private" not in ignore.casefold()
    requirements = (CERT_ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert requirements.count("--hash=sha256:") == 7
    for package in ("cffi==2.1.0", "cryptography==49.0.0", "pycparser==3.0", "pyodbc==5.3.0"):
        assert package in requirements

"""Native-Linux packaging and evidence tests for the A1 voice media plane."""

from __future__ import annotations

import copy
import hashlib
import json
import stat
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_voice_receptionist"
CERT_ROOT = ROOT / "packaging/voice_receptionist_linux"

from a1_voice_receptionist.canonical import canonical_bytes, digest  # noqa: E402
from a1_voice_receptionist.errors import ContractError  # noqa: E402
from a1_voice_receptionist.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    parse_canonical_linux_json,
    service_tree_manifest,
    service_tree_sha256,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)

from scripts.run_voice_receptionist_linux_certification import (  # noqa: E402
    EXPECTED_ENTRYPOINT,
    prepare_minimal_build_context,
    validate_container_inspection,
    validate_registry_image_index,
    validate_support_files,
)


def locked() -> tuple[dict, str]:
    return load_linux_certification_lock(
        CERT_ROOT / "lock.json",
        CERT_ROOT / "lock.sha256",
        service_root=SERVICE_ROOT.resolve(),
    )


def runtime_receipt(lock: dict, architecture: str, certified_at: str) -> dict:
    return {
        "architecture": architecture,
        "certified_at": certified_at,
        "control_plane_self_test": True,
        "effective_gid": 10001,
        "effective_uid": 10001,
        "four_language_self_test": True,
        "media_frame_self_test": True,
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "package_versions": copy.deepcopy(lock["package_versions"]),
        "platform": "linux",
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_credentials_present": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "python_implementation": "CPython",
        "python_version": lock["python_version"],
        "schema_version": 1,
        "selection_sha256": lock["selection_sha256"],
        "service_tree_sha256": lock["service_tree_sha256"],
        "service_version": lock["service_version"],
        "status": "PASS_MODEL_OFF_VOICE_MEDIA_NATIVE_LINUX_RUNTIME",
    }


def matrix_receipt(lock: dict, lock_sha256: str) -> dict:
    platforms = []
    for index, (platform_name, timestamp) in enumerate(
        (("linux/amd64", "2026-07-19T01:00:00Z"), ("linux/arm64", "2026-07-19T01:01:00Z")),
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
        "build_registry_accessed": True,
        "certification_version": lock["certification_version"],
        "certified_at": "2026-07-19T01:02:00Z",
        "livekit_server_registry_metadata_verified": True,
        "lock_sha256": lock_sha256,
        "model_operation_attempted": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "runtime_network_operation_attempted": False,
        "schema_version": 1,
        "selection_sha256": lock["selection_sha256"],
        "service_tree_sha256": lock["service_tree_sha256"],
        "status": "PASS_MODEL_OFF_VOICE_MEDIA_NATIVE_LINUX_MATRIX",
    }


def test_lock_binds_service_harness_dependencies_selection_and_platforms() -> None:
    lock, lock_sha256 = locked()

    assert lock_sha256 == hashlib.sha256((CERT_ROOT / "lock.json").read_bytes()).hexdigest()
    assert lock["expected_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["service_tree_sha256"] == service_tree_sha256(SERVICE_ROOT.resolve())
    assert lock["requirements_sha256"] == hashlib.sha256((CERT_ROOT / "requirements.lock").read_bytes()).hexdigest()
    assert lock["selection_sha256"] == hashlib.sha256((CERT_ROOT / "selection.json").read_bytes()).hexdigest()
    assert lock["provider_tuple_signed"] is False
    assert lock["production_enabled"] is False
    validate_support_files(lock=lock)


def test_public_development_binding_matches_private_receipt_hash_without_exposing_it() -> None:
    lock, lock_sha256 = locked()
    payload = yaml.safe_load((ROOT / "release/voice_receptionist_development.yml").read_text(encoding="utf-8"))
    certification = payload["linux_certification"]

    assert payload["release_boundary"]["production_approved"] is False
    assert certification["lock_sha256"] == lock_sha256
    assert certification["service_tree_sha256"] == lock["service_tree_sha256"]
    assert certification["platforms"] == lock["expected_platforms"]
    assert certification["matrix_receipt_sha256"] == (
        "408e897de90faccb68c8c6479767ffbd55ff348741ad7e64a5d23bfcc6a0adda"
    )
    assert certification["production_enabled"] is False
    assert certification["provider_tuple_signed"] is False
    assert "private/" not in (ROOT / "release/voice_receptionist_development.yml").read_text(encoding="utf-8")


def test_service_manifest_is_minimal_and_launcher_mode_is_bound() -> None:
    manifest = service_tree_manifest(SERVICE_ROOT.resolve())
    paths = {item["path"] for item in manifest}

    assert "bin/a1-voice-receptionist" in paths
    assert "a1_voice_receptionist/linux_certification.py" in paths
    assert "a1_voice_receptionist/media_adapter.py" in paths
    assert "README.md" not in paths
    assert not any("private" in path.casefold() or "secret" in path.casefold() for path in paths)
    assert next(item for item in manifest if item["path"] == "bin/a1-voice-receptionist")["mode"] == "0755"


def test_minimal_context_contains_only_runtime_and_certification_files(tmp_path: Path) -> None:
    context = tmp_path / "context"
    prepare_minimal_build_context(context)
    actual = {path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()}
    expected = {f"services/a1_voice_receptionist/{item['path']}" for item in service_tree_manifest(SERVICE_ROOT.resolve())}
    expected.update(
        {
            f"packaging/voice_receptionist_linux/{filename}"
            for filename in (
                "Dockerfile",
                "Dockerfile.dockerignore",
                "lock.json",
                "lock.sha256",
                "requirements.lock",
                "selection.json",
                "selection.sha256",
            )
        }
    )

    assert actual == expected


def test_requirements_and_dockerfile_are_hash_locked_and_provider_free() -> None:
    requirements = (CERT_ROOT / "requirements.lock").read_text(encoding="utf-8")
    dockerfile = (CERT_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "pipecat-ai==1.5.0" in requirements
    assert "livekit==1.1.13" in requirements
    assert "livekit-api==1.2.0" in requirements
    assert "--require-hashes" in dockerfile
    assert "USER 10001:10001" in dockerfile
    assert "EXPOSE" not in dockerfile
    assert not any(name in dockerfile for name in ("OPENAI_API_KEY", "LIVEKIT_API_KEY", "AZURE_SPEECH_KEY"))


def test_runtime_and_matrix_receipts_validate_and_write_owner_only(tmp_path: Path) -> None:
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    for platform in receipt["platforms"]:
        validate_linux_runtime_receipt(platform["runtime_receipt"], lock=lock)
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    evidence.chmod(0o700)

    output = write_linux_matrix_receipt(evidence / "matrix.json", receipt, lock=lock, lock_sha256=lock_sha256)

    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert parse_canonical_linux_json(output.read_bytes(), label="test receipt") == receipt


@pytest.mark.parametrize(
    "field",
    [
        "model_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "runtime_network_operation_attempted",
    ],
)
def test_matrix_rejects_runtime_or_release_overclaims(field: str) -> None:
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    receipt[field] = True

    with pytest.raises(ContractError, match="overclaim"):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("effective_uid", 0),
        ("provider_credentials_present", True),
        ("network_operation_attempted", True),
        ("control_plane_self_test", False),
    ],
)
def test_runtime_rejects_root_provider_network_or_failed_self_test(field: str, value: object) -> None:
    lock, _ = locked()
    receipt = runtime_receipt(lock, "amd64", "2026-07-19T01:00:00Z")
    receipt[field] = value

    with pytest.raises(ContractError):
        validate_linux_runtime_receipt(receipt, lock=lock)


def test_matrix_rejects_duplicate_images_weakened_controls_and_stale_runtime() -> None:
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    receipt["platforms"][1]["built_image_id"] = receipt["platforms"][0]["built_image_id"]
    with pytest.raises(ContractError, match="images_not_distinct"):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)

    receipt = matrix_receipt(lock, lock_sha256)
    receipt["platforms"][0]["container_controls"]["network_mode"] = "bridge"
    with pytest.raises(ContractError, match="runtime_unbound"):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)

    receipt = matrix_receipt(lock, lock_sha256)
    runtime = receipt["platforms"][0]["runtime_receipt"]
    runtime["certified_at"] = "2026-07-18T00:00:00Z"
    receipt["platforms"][0]["runtime_receipt_sha256"] = digest(runtime)
    with pytest.raises(ContractError, match="runtime_unbound"):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


def _image_index(platforms: list[str], manifests: dict[str, str], variants: dict[str, str]) -> str:
    return json.dumps(
        {
            "manifests": [
                {
                    "digest": f"sha256:{manifests[name]}",
                    "platform": {
                        "architecture": name.split("/", 1)[1],
                        "os": "linux",
                        **({"variant": variants[name]} if variants[name] else {}),
                    },
                }
                for name in platforms
            ]
        }
    )


def test_registry_indexes_require_exact_base_and_livekit_manifests() -> None:
    lock, _ = locked()
    validate_registry_image_index(
        _image_index(lock["expected_platforms"], lock["platform_manifests"], lock["platform_variants"]),
        expected_platforms=lock["expected_platforms"],
        platform_manifests=lock["platform_manifests"],
        platform_variants=lock["platform_variants"],
        label="base",
    )
    livekit = lock["artifacts"]["livekit_server"]
    payload = _image_index(lock["expected_platforms"], livekit["platform_manifests"], livekit["platform_variants"])
    validate_registry_image_index(
        payload,
        expected_platforms=lock["expected_platforms"],
        platform_manifests=livekit["platform_manifests"],
        platform_variants=livekit["platform_variants"],
        label="LiveKit Server",
    )
    tampered = json.loads(payload)
    tampered["manifests"][0]["digest"] = "sha256:" + "0" * 64
    with pytest.raises(ContractError, match="differ"):
        validate_registry_image_index(
            json.dumps(tampered),
            expected_platforms=lock["expected_platforms"],
            platform_manifests=livekit["platform_manifests"],
            platform_variants=livekit["platform_variants"],
            label="LiveKit Server",
        )


def _container_inspection(lock: dict, lock_sha256: str) -> tuple[dict, dict]:
    image_id = "sha256:" + "a" * 64
    image = {
        "Architecture": "amd64",
        "Config": {
            "Labels": {
                "org.a1-suite.voice-receptionist.certification-lock-sha256": lock_sha256,
                "org.a1-suite.voice-receptionist.requirements-sha256": lock["requirements_sha256"],
                "org.a1-suite.voice-receptionist.selection-sha256": lock["selection_sha256"],
                "org.a1-suite.voice-receptionist.service-tree-sha256": lock["service_tree_sha256"],
                "org.a1-suite.voice-receptionist.value-free": "true",
            },
            "User": "10001:10001",
        },
        "Id": image_id,
        "Os": "linux",
    }
    container = {
        "Config": {"Entrypoint": EXPECTED_ENTRYPOINT, "Env": ["LANG=C.UTF-8"], "User": "10001:10001"},
        "HostConfig": {
            "Binds": None,
            "CapDrop": ["ALL"],
            "Memory": 1073741824,
            "Mounts": None,
            "NanoCpus": 1500000000,
            "NetworkMode": "none",
            "PidsLimit": 128,
            "PortBindings": None,
            "Privileged": False,
            "ReadonlyRootfs": True,
            "RestartPolicy": {"Name": "no"},
            "SecurityOpt": ["no-new-privileges:true"],
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=67108864"},
        },
        "Image": image_id,
        "Mounts": [],
        "NetworkSettings": {"Ports": {}},
        "State": {"ExitCode": 0},
    }
    return container, image


def test_container_inspection_rejects_provider_env_and_weakened_network() -> None:
    lock, lock_sha256 = locked()
    container, image = _container_inspection(lock, lock_sha256)
    assert validate_container_inspection(
        container,
        image,
        platform_name="linux/amd64",
        lock=lock,
        lock_sha256=lock_sha256,
    ) == image["Id"]

    candidate = copy.deepcopy(container)
    candidate["Config"]["Env"].append("LIVEKIT_API_KEY=forbidden")
    with pytest.raises(ContractError, match="provider configuration"):
        validate_container_inspection(
            candidate,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
        )

    candidate = copy.deepcopy(container)
    candidate["HostConfig"]["NetworkMode"] = "bridge"
    with pytest.raises(ContractError, match="controls differ"):
        validate_container_inspection(
            candidate,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
        )


def test_canonical_receipt_parser_rejects_duplicate_keys_and_noncanonical_json() -> None:
    with pytest.raises(ContractError, match="json_duplicate_key"):
        parse_canonical_linux_json(b'{"status":"a","status":"b"}\n', label="duplicate")
    with pytest.raises(ContractError, match="not_canonical"):
        parse_canonical_linux_json(json.dumps({"status": "a"}).encode(), label="spacing")
    assert parse_canonical_linux_json(canonical_bytes({"status": "a"}), label="canonical") == {"status": "a"}

"""Value-free native-Linux certification for the WhatsApp bridge runtime."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import importlib.metadata
import json
import os
import platform
import re
import stat
import tempfile
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from a1_agent import A1Agent

from . import __version__
from .activation import (
    PRODUCT,
    PRODUCTION_EVIDENCE,
    ComponentReleaseBinding,
    EvidenceContext,
    ReleaseBinding,
    canonical_file,
    canonical_json,
    generate_keypair,
    issue_activation,
    load_activation,
)
from .registry import load_registry
from .store import InboxStore
from .webhook import parse_webhook, verify_signature
from .worker import BridgeWorker

MAX_JSON_BYTES = 256 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
BASE_IMAGE = (
    "python:3.12.11-slim-bookworm@sha256:"
    "519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7"
)
PLATFORM_MANIFESTS = {
    "linux/amd64": "c00fc7b44d844b6da22861ec24af43968a5200eac4ec607b4725d585165d6b49",
    "linux/arm64": "9bb659dc6d5218917236f3711e866a5634bb4c2f208de9d4533aa4863f57c1d3",
}
PLATFORM_VARIANTS = {"linux/amd64": "", "linux/arm64": "v8"}
RUNTIME_CONTROLS = {
    "cap_drop": "ALL",
    "memory_bytes": 268435456,
    "nano_cpus": 1000000000,
    "network_mode": "none",
    "no_new_privileges": True,
    "pids_limit": 64,
    "read_only_rootfs": True,
    "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=33554432",
    "user": "10001:10001",
}
RUNTIME_KEYS = frozenset(
    {
        "activation_signature_self_test",
        "agent_tree_sha256",
        "agent_version",
        "architecture",
        "bridge_tree_sha256",
        "bridge_version",
        "certified_at",
        "credential_used",
        "customer_activation_present",
        "customer_data_used",
        "dependency_licenses",
        "dependency_versions",
        "effective_gid",
        "effective_uid",
        "hmac_webhook_self_test",
        "model_off_worker_self_test",
        "model_operation_attempted",
        "network_operation_attempted",
        "platform",
        "private_data_emitted",
        "production_enabled",
        "provider_enabled",
        "provider_operation_attempted",
        "python_implementation",
        "python_version",
        "runtime_tree_sha256",
        "schema_version",
        "sqlite_retention_self_test",
        "status",
    }
)
MATRIX_KEYS = frozenset(
    {
        "base_image",
        "base_image_index_sha256",
        "build_network_used_for_pinned_inputs",
        "certification_version",
        "certified_at",
        "credential_used",
        "customer_data_used",
        "lock_sha256",
        "model_operation_attempted",
        "network_operation_attempted",
        "platforms",
        "private_data_emitted",
        "production_enabled",
        "provider_enabled",
        "provider_operation_attempted",
        "runtime_tree_sha256",
        "schema_version",
        "status",
    }
)
PLATFORM_KEYS = frozenset(
    {
        "base_manifest_sha256",
        "built_image_id",
        "container_controls",
        "platform",
        "runtime_receipt",
        "runtime_receipt_sha256",
    }
)


class LinuxCertificationError(RuntimeError):
    """The exact WhatsApp Linux runtime or its evidence is invalid."""


def digest(value: Any) -> str:
    payload = value if isinstance(value, bytes) else canonical_json(value)
    return hashlib.sha256(payload).hexdigest()


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise LinuxCertificationError("WhatsApp Linux JSON contains a duplicate key")
        result[key] = value
    return result


def parse_canonical_linux_json(raw: str | bytes, *, label: str) -> dict[str, Any]:
    payload = raw.encode("utf-8") if isinstance(raw, str) else raw
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_JSON_BYTES:
        raise LinuxCertificationError(f"WhatsApp Linux {label} size is invalid")
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=_strict_object)
    except LinuxCertificationError:
        raise
    except (UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise LinuxCertificationError(f"WhatsApp Linux {label} is invalid JSON") from exc
    if not isinstance(value, dict) or canonical_json(value) != payload:
        raise LinuxCertificationError(f"WhatsApp Linux {label} is not canonical JSON")
    return value


def _canonical_timestamp(value: object, *, label: str) -> dt.datetime:
    if not isinstance(value, str):
        raise LinuxCertificationError(f"WhatsApp Linux {label} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LinuxCertificationError(f"WhatsApp Linux {label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise LinuxCertificationError(f"WhatsApp Linux {label} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise LinuxCertificationError(f"WhatsApp Linux {label} is not canonical UTC")
    return normalized


def _runtime_paths(root: Path, *, launcher: str, package: str) -> list[Path]:
    return [
        root / "VERSION",
        root / f"bin/{launcher}",
        *sorted((root / package).rglob("*.py")),
    ]


def service_tree_manifest(root: Path, *, launcher: str, package: str) -> list[dict[str, Any]]:
    try:
        root_info = os.lstat(root)
    except OSError as exc:
        raise LinuxCertificationError("WhatsApp Linux service root cannot be inspected") from exc
    if not root.is_absolute() or stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
        raise LinuxCertificationError("WhatsApp Linux service root is unsafe")
    paths = _runtime_paths(root, launcher=launcher, package=package)
    if len(paths) < 6 or len(paths) != len(set(paths)):
        raise LinuxCertificationError("WhatsApp Linux service tree is incomplete")
    manifest: list[dict[str, Any]] = []
    for path in paths:
        try:
            info = os.lstat(path)
            payload = path.read_bytes()
        except OSError as exc:
            raise LinuxCertificationError(f"WhatsApp Linux runtime file is unavailable: {path.name}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or len(payload) > 2 * 1024 * 1024:
            raise LinuxCertificationError(f"WhatsApp Linux runtime file is unsafe: {path.name}")
        relative = path.relative_to(root).as_posix()
        mode = stat.S_IMODE(info.st_mode)
        if relative == f"bin/{launcher}":
            if mode != 0o755:
                raise LinuxCertificationError("WhatsApp Linux launcher mode is invalid")
        elif mode & 0o022:
            raise LinuxCertificationError(f"WhatsApp Linux runtime file is writable outside its owner: {relative}")
        manifest.append(
            {
                "mode": f"{mode:04o}",
                "path": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }
        )
    return sorted(manifest, key=lambda item: item["path"])


def runtime_tree_manifest(bridge_root: Path, agent_root: Path) -> dict[str, list[dict[str, Any]]]:
    return {
        "agent": service_tree_manifest(agent_root, launcher="a1-agent", package="a1_agent"),
        "bridge": service_tree_manifest(
            bridge_root,
            launcher="a1-whatsapp-bridge",
            package="a1_whatsapp_bridge",
        ),
    }


def runtime_tree_sha256(bridge_root: Path, agent_root: Path) -> str:
    return digest(runtime_tree_manifest(bridge_root, agent_root))


def _read_version(root: Path, *, label: str) -> str:
    try:
        value = (root / "VERSION").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as exc:
        raise LinuxCertificationError(f"{label} version cannot be read") from exc
    if not value:
        raise LinuxCertificationError(f"{label} version is empty")
    return value


def load_linux_certification_lock(
    lock_path: Path,
    digest_path: Path,
    *,
    bridge_root: Path,
    agent_root: Path,
    requirements_path: Path,
) -> tuple[dict[str, Any], str]:
    try:
        raw = lock_path.read_bytes()
        expected, filename = digest_path.read_text(encoding="ascii").strip().split("  ", 1)
        payload = json.loads(raw, object_pairs_hook=_strict_object)
    except LinuxCertificationError:
        raise
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise LinuxCertificationError("WhatsApp Linux certification lock cannot be loaded") from exc
    actual = hashlib.sha256(raw).hexdigest()
    if filename != lock_path.name or expected != actual or SHA256_RE.fullmatch(expected) is None:
        raise LinuxCertificationError("WhatsApp Linux certification lock checksum differs")
    expected_keys = {
        "agent_tree_sha256",
        "agent_version",
        "base_image",
        "base_image_index_sha256",
        "bridge_tree_sha256",
        "bridge_version",
        "certification_version",
        "dependency_lock_sha256",
        "dependency_licenses",
        "dependency_versions",
        "deployment",
        "expected_platforms",
        "harness",
        "nonroot_user",
        "platform_manifests",
        "platform_variants",
        "production_enabled",
        "provider_enabled",
        "python_version",
        "runtime_controls",
        "runtime_tree_sha256",
        "schema_version",
    }
    if not isinstance(payload, dict) or set(payload) != expected_keys:
        raise LinuxCertificationError("WhatsApp Linux certification lock shape is invalid")
    nested = (
        "dependency_versions",
        "dependency_licenses",
        "deployment",
        "harness",
        "platform_manifests",
        "platform_variants",
        "runtime_controls",
    )
    if any(not isinstance(payload[field], dict) for field in nested):
        raise LinuxCertificationError("WhatsApp Linux certification lock nested shape is invalid")
    if payload["dependency_versions"] != {
        "cffi": "2.1.0",
        "cryptography": "49.0.0",
        "pycparser": "3.0",
    }:
        raise LinuxCertificationError("WhatsApp Linux dependency versions are invalid")
    if payload["dependency_licenses"] != {
        "cffi": {"license_expression": "MIT-0", "license_files": ["LICENSE"]},
        "cryptography": {
            "license_expression": "Apache-2.0 OR BSD-3-Clause",
            "license_files": ["LICENSE", "LICENSE.APACHE", "LICENSE.BSD"],
        },
        "pycparser": {"license_expression": "BSD-3-Clause", "license_files": ["LICENSE"]},
    }:
        raise LinuxCertificationError("WhatsApp Linux dependency licenses are invalid")
    if set(payload["harness"]) != {
        "dockerfile_sha256",
        "dockerignore_sha256",
        "requirements_input_sha256",
        "requirements_sha256",
        "runner_sha256",
    }:
        raise LinuxCertificationError("WhatsApp Linux harness identity is invalid")
    if set(payload["deployment"]) != {
        "environment_sha256",
        "nginx_sha256",
        "registration_unit_sha256",
        "webhook_unit_sha256",
        "worker_timer_sha256",
        "worker_unit_sha256",
    }:
        raise LinuxCertificationError("WhatsApp Linux deployment identity is invalid")
    if any(
        not isinstance(value, str) or SHA256_RE.fullmatch(value) is None
        for group in (payload["harness"], payload["deployment"])
        for value in group.values()
    ):
        raise LinuxCertificationError("WhatsApp Linux support-file digest is invalid")
    bridge_manifest = runtime_tree_manifest(bridge_root, agent_root)
    try:
        dependency_lock_sha256 = hashlib.sha256(requirements_path.read_bytes()).hexdigest()
    except OSError as exc:
        raise LinuxCertificationError("WhatsApp Linux dependency lock is unavailable") from exc
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != 1
        or payload["certification_version"] != "0.1.0"
        or payload["bridge_version"] != _read_version(bridge_root, label="WhatsApp bridge")
        or payload["agent_version"] != _read_version(agent_root, label="A1 Agent")
        or payload["python_version"] != "3.12.11"
        or payload["base_image"] != BASE_IMAGE
        or payload["base_image_index_sha256"] != BASE_IMAGE.rsplit(":", 1)[1]
        or payload["expected_platforms"] != ["linux/amd64", "linux/arm64"]
        or payload["platform_variants"] != PLATFORM_VARIANTS
        or payload["platform_manifests"] != PLATFORM_MANIFESTS
        or payload["nonroot_user"] != "10001:10001"
        or payload["runtime_controls"] != RUNTIME_CONTROLS
        or payload["provider_enabled"] is not False
        or payload["production_enabled"] is not False
        or payload["dependency_lock_sha256"] != dependency_lock_sha256
        or payload["harness"]["requirements_sha256"] != dependency_lock_sha256
        or payload["agent_tree_sha256"] != digest(bridge_manifest["agent"])
        or payload["bridge_tree_sha256"] != digest(bridge_manifest["bridge"])
        or payload["runtime_tree_sha256"] != digest(bridge_manifest)
    ):
        raise LinuxCertificationError("WhatsApp Linux certification lock identity is invalid")
    return payload, actual


def _write_private(path: Path, payload: bytes, *, mode: int = 0o600) -> Path:
    path.write_bytes(payload)
    path.chmod(mode)
    return path


class _StaticGateway:
    def call(self, capability: str, payload: dict[str, Any], **context: Any) -> tuple[str, dict[str, Any]]:
        if capability != "copilot.status" or payload or context != {
            "actor_id": 7,
            "channel": "whatsapp",
            "company_id": 3,
            "role": "owner",
        }:
            raise LinuxCertificationError("WhatsApp Linux A1 Agent context drifted")
        return (
            "linux-certification-request",
            {
                "citations": [],
                "data": {"ready": True},
                "display_text": "A1 Copilot-ը պատրաստ է։",
                "model_used": False,
            },
        )


class _NoNetworkSender:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def send_text(self, recipient: str, text: str) -> SimpleNamespace:
        self.calls.append((recipient, text))
        return SimpleNamespace(provider_message_id="wamid.linux-certification-outbound")


def _self_test() -> dict[str, bool]:
    if any(
        name.startswith(("A1_WHATSAPP_", "META_", "WHATSAPP_")) and value
        for name, value in os.environ.items()
    ):
        raise LinuxCertificationError("WhatsApp Linux runtime received provider or customer configuration")
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    epoch = int(now.timestamp())
    sender_id = "37400000001"
    phone_id = "22222222222"
    waba_id = "11111111111"
    inbound_text = "վիճակ"
    outbound_text = "A1 Copilot-ը պատրաստ է։"
    contract_sha256 = "a" * 64
    app_secret = b"synthetic-linux-app-secret"
    with tempfile.TemporaryDirectory(prefix="a1-wa-linux-", dir="/tmp") as temporary:
        root = Path(temporary)
        root.chmod(0o700)
        registry_payload = {
            "business_account_id": waba_id,
            "channel": "whatsapp",
            "identities": [
                {
                    "actor_id": 7,
                    "company_id": 3,
                    "enabled": True,
                    "locale": "hy_AM",
                    "role": "owner",
                    "wa_id": sender_id,
                }
            ],
            "phone_number_id": phone_id,
            "retention_days": 1,
            "schema_version": 1,
        }
        registry_path = _write_private(root / "registry.json", canonical_file(registry_payload))
        registry = load_registry(registry_path)
        release = ReleaseBinding(
            tuple_sha256="b" * 64,
            version="1.0.0-linux-certification",
            source_revision="c" * 40,
            source_manifest_sha256="d" * 64,
        )
        component = ComponentReleaseBinding(
            bundle_sha256="e" * 64,
            component_version=__version__,
            source_revision="f" * 40,
            source_manifest_sha256="1" * 64,
            signed_tuple_sha256="2" * 64,
        )
        gateway_socket = "/run/a1-suite-copilot/copilot.sock"
        evidence_dir = root / "evidence"
        evidence_dir.mkdir(mode=0o700)
        context = EvidenceContext(
            scope="production",
            customer_profile_id="synthetic-linux-certification",
            business_account_id=waba_id,
            phone_number_id=phone_id,
            identity_registry_sha256=registry.sha256,
            contract_sha256=contract_sha256,
            release_tuple_sha256=release.tuple_sha256,
            component_bundle_sha256=component.bundle_sha256,
            retention_days=registry.retention_days,
            peer_uid=10001,
            gateway_socket=gateway_socket,
        )
        for gate, (filename, status) in PRODUCTION_EVIDENCE.items():
            gate_body = {
                "schema_version": 1,
                "gate": gate,
                "status": status,
                "scope": context.scope,
                "product": PRODUCT,
                "customer_profile_id": context.customer_profile_id,
                "business_account_id": context.business_account_id,
                "phone_number_id": context.phone_number_id,
                "identity_registry_sha256": context.identity_registry_sha256,
                "contract_sha256": context.contract_sha256,
                "release_tuple_sha256": context.release_tuple_sha256,
                "component_bundle_sha256": context.component_bundle_sha256,
                "retention_days": context.retention_days,
                "peer_uid": context.peer_uid,
                "gateway_socket": context.gateway_socket,
                "source_artifact_sha256": hashlib.sha256(f"linux:{gate}".encode()).hexdigest(),
                "issued_at": (now - dt.timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
                "expires_at": (now + dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
                "approved": True,
                "value_free": True,
            }
            _write_private(evidence_dir / filename, canonical_file(gate_body))
        private_path = root / "activation-private.pem"
        public_path = root / "activation-public.pem"
        generate_keypair(private_path, public_path)
        activation_path = issue_activation(
            output=root / "activation.json",
            private_key_path=private_path,
            public_key_path=public_path,
            scope="production",
            registry=registry,
            contract_sha256=contract_sha256,
            bridge_version=__version__,
            customer_profile_id=context.customer_profile_id,
            peer_uid=context.peer_uid,
            gateway_socket=gateway_socket,
            release=release,
            component_release=component,
            evidence_dir=evidence_dir,
            issued_at=now,
            expires_at=now + dt.timedelta(minutes=30),
        )
        activation = load_activation(
            activation_path,
            public_path,
            registry=registry,
            contract_sha256=contract_sha256,
            bridge_version=__version__,
            required_scope="production",
            customer_profile_id=context.customer_profile_id,
            release=release,
            evidence_dir=evidence_dir,
            expected_peer_uid=10001,
            gateway_socket=gateway_socket,
            component_bundle_sha256=component.bundle_sha256,
            expected_component_release=component,
            now=now,
        )

        webhook_payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "contacts": [{"wa_id": sender_id}],
                                "messages": [
                                    {
                                        "from": sender_id,
                                        "id": "wamid.linux-certification-inbound",
                                        "text": {"body": inbound_text},
                                        "timestamp": str(epoch),
                                        "type": "text",
                                    }
                                ],
                                "metadata": {"phone_number_id": phone_id},
                            },
                        }
                    ],
                    "id": waba_id,
                }
            ],
            "object": "whatsapp_business_account",
        }
        webhook_body = canonical_json(webhook_payload)
        signature = "sha256=" + hmac.new(app_secret, webhook_body, hashlib.sha256).hexdigest()
        verify_signature(webhook_body, signature, app_secret)
        batch = parse_webhook(webhook_body, business_account_id=waba_id, phone_number_id=phone_id)

        database = root / "inbox.sqlite3"
        sender = _NoNetworkSender()
        with InboxStore(database) as store:
            result = store.ingest(webhook_body, batch, registry, now=epoch)
            privacy = store.privacy_status()
            webhook_receipt = store.connection.execute(
                "SELECT raw_body_retained FROM webhook_evidence WHERE payload_sha256 = ?",
                (batch.payload_sha256,),
            ).fetchone()
            raw_body_absent_before_processing = webhook_body not in database.read_bytes()
            worker = BridgeWorker(
                store=store,
                registry=registry,
                activation=activation,
                agent=A1Agent(_StaticGateway()),
                sender=sender,
            )
            actions = tuple(item.action for item in worker.run_once(now=epoch + 1))
            state = store.state_for("wamid.linux-certification-inbound")
            store.purge_expired(now=epoch + 2 * 86_400)
            retained = store.counts()
        disk = database.read_bytes()
        retention_passed = bool(
            retained["message_evidence"] == 1
            and retained["message_payload"] == 0
            and retained["response_payload"] == 0
            and webhook_receipt
            and webhook_receipt["raw_body_retained"] == 0
            and raw_body_absent_before_processing
            and privacy
            == {
                "journal_mode_delete": True,
                "journal_sidecar_present": False,
                "raw_body_retained": False,
                "raw_webhook_table_present": False,
                "secure_delete": True,
                "shm_sidecar_present": False,
                "wal_sidecar_present": False,
            }
            and sender_id.encode() not in disk
            and inbound_text.encode() not in disk
            and outbound_text.encode() not in disk
        )
        worker_passed = bool(
            result.admitted == 1
            and actions == ("response_ready", "sent")
            and state
            and state["state"] == "sent"
            and sender.calls == [(sender_id, outbound_text)]
        )
        if not retention_passed or not worker_passed:
            raise LinuxCertificationError("WhatsApp Linux model-off pipeline self-test failed")
    return {
        "activation_signature_self_test": True,
        "hmac_webhook_self_test": True,
        "model_off_worker_self_test": True,
        "sqlite_retention_self_test": True,
    }


def _architecture() -> str:
    return {"aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine().lower(), platform.machine().lower())


def collect_linux_runtime_receipt(
    *,
    bridge_root: Path,
    agent_root: Path,
    lock: Mapping[str, Any],
) -> dict[str, Any]:
    architecture = _architecture()
    self_test = _self_test()
    dependency_versions: dict[str, str] = {}
    dependency_licenses: dict[str, dict[str, Any]] = {}
    try:
        for name in sorted(lock["dependency_versions"]):
            dependency_versions[name] = importlib.metadata.version(name)
            metadata = importlib.metadata.metadata(name)
            dependency_licenses[name] = {
                "license_expression": metadata.get("License-Expression"),
                "license_files": sorted(metadata.get_all("License-File") or []),
            }
    except importlib.metadata.PackageNotFoundError as exc:
        raise LinuxCertificationError("WhatsApp Linux dependency metadata is incomplete") from exc
    manifest = runtime_tree_manifest(bridge_root, agent_root)
    receipt = {
        **self_test,
        "agent_tree_sha256": digest(manifest["agent"]),
        "agent_version": lock["agent_version"],
        "architecture": architecture,
        "bridge_tree_sha256": digest(manifest["bridge"]),
        "bridge_version": lock["bridge_version"],
        "certified_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "credential_used": False,
        "customer_activation_present": False,
        "customer_data_used": False,
        "dependency_licenses": dependency_licenses,
        "dependency_versions": dependency_versions,
        "effective_gid": os.getegid(),
        "effective_uid": os.geteuid(),
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "platform": "linux",
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_enabled": False,
        "provider_operation_attempted": False,
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "runtime_tree_sha256": digest(manifest),
        "schema_version": 1,
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_RUNTIME",
    }
    validate_linux_runtime_receipt(receipt, lock=lock)
    return receipt


def validate_linux_runtime_receipt(receipt: Mapping[str, Any], *, lock: Mapping[str, Any]) -> None:
    if not isinstance(receipt, dict) or set(receipt) != RUNTIME_KEYS:
        raise LinuxCertificationError("WhatsApp Linux runtime receipt shape is invalid")
    _canonical_timestamp(receipt["certified_at"], label="runtime certified_at")
    architecture = receipt["architecture"]
    if (
        receipt["status"] != "PASS_MODEL_OFF_NATIVE_LINUX_RUNTIME"
        or receipt["schema_version"] != 1
        or receipt["platform"] != "linux"
        or architecture not in {"amd64", "arm64"}
        or f"linux/{architecture}" not in lock["expected_platforms"]
        or receipt["python_implementation"] != "CPython"
        or receipt["python_version"] != lock["python_version"]
        or receipt["bridge_version"] != lock["bridge_version"]
        or receipt["agent_version"] != lock["agent_version"]
        or receipt["bridge_tree_sha256"] != lock["bridge_tree_sha256"]
        or receipt["agent_tree_sha256"] != lock["agent_tree_sha256"]
        or receipt["runtime_tree_sha256"] != lock["runtime_tree_sha256"]
        or receipt["dependency_versions"] != lock["dependency_versions"]
        or receipt["dependency_licenses"] != lock["dependency_licenses"]
        or receipt["effective_uid"] != 10001
        or receipt["effective_gid"] != 10001
    ):
        raise LinuxCertificationError("WhatsApp Linux runtime receipt identity is invalid")
    for field in (
        "activation_signature_self_test",
        "hmac_webhook_self_test",
        "model_off_worker_self_test",
        "sqlite_retention_self_test",
    ):
        if receipt[field] is not True:
            raise LinuxCertificationError("WhatsApp Linux runtime self-test is incomplete")
    for field in (
        "credential_used",
        "customer_activation_present",
        "customer_data_used",
        "model_operation_attempted",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_enabled",
        "provider_operation_attempted",
    ):
        if receipt[field] is not False:
            raise LinuxCertificationError("WhatsApp Linux runtime overclaims provider or production evidence")


def validate_linux_matrix_receipt(
    receipt: Mapping[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> None:
    if not isinstance(receipt, dict) or set(receipt) != MATRIX_KEYS:
        raise LinuxCertificationError("WhatsApp Linux matrix receipt shape is invalid")
    matrix_time = _canonical_timestamp(receipt["certified_at"], label="matrix certified_at")
    if (
        receipt["status"] != "PASS_MODEL_OFF_NATIVE_LINUX_MATRIX"
        or receipt["schema_version"] != 1
        or receipt["certification_version"] != lock["certification_version"]
        or receipt["base_image"] != lock["base_image"]
        or receipt["base_image_index_sha256"] != lock["base_image_index_sha256"]
        or receipt["lock_sha256"] != lock_sha256
        or receipt["runtime_tree_sha256"] != lock["runtime_tree_sha256"]
        or receipt["build_network_used_for_pinned_inputs"] is not True
    ):
        raise LinuxCertificationError("WhatsApp Linux matrix receipt identity is invalid")
    for field in (
        "credential_used",
        "customer_data_used",
        "model_operation_attempted",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_enabled",
        "provider_operation_attempted",
    ):
        if receipt[field] is not False:
            raise LinuxCertificationError("WhatsApp Linux matrix overclaims provider or production evidence")
    platforms = receipt["platforms"]
    if (
        not isinstance(platforms, list)
        or any(not isinstance(item, dict) for item in platforms)
        or [item.get("platform") for item in platforms] != lock["expected_platforms"]
    ):
        raise LinuxCertificationError("WhatsApp Linux matrix platform coverage is incomplete")
    images: set[str] = set()
    for item in platforms:
        if set(item) != PLATFORM_KEYS:
            raise LinuxCertificationError("WhatsApp Linux matrix platform shape is invalid")
        platform_name = item["platform"]
        if item["base_manifest_sha256"] != lock["platform_manifests"][platform_name]:
            raise LinuxCertificationError("WhatsApp Linux base platform manifest differs")
        image_id = str(item["built_image_id"]).removeprefix("sha256:")
        if SHA256_RE.fullmatch(image_id) is None:
            raise LinuxCertificationError("WhatsApp Linux built image identity is invalid")
        images.add(image_id)
        runtime = item["runtime_receipt"]
        validate_linux_runtime_receipt(runtime, lock=lock)
        runtime_time = _canonical_timestamp(runtime["certified_at"], label="runtime certified_at")
        if (
            runtime["architecture"] != platform_name.split("/", 1)[1]
            or item["runtime_receipt_sha256"] != digest(runtime)
            or item["container_controls"] != lock["runtime_controls"]
            or runtime_time > matrix_time
            or matrix_time - runtime_time > dt.timedelta(hours=6)
        ):
            raise LinuxCertificationError("WhatsApp Linux runtime is not bound to its container platform")
    if len(images) != len(platforms):
        raise LinuxCertificationError("WhatsApp Linux platform images must have distinct identities")


def write_linux_matrix_receipt(
    path: Path,
    receipt: dict[str, Any],
    *,
    lock: Mapping[str, Any],
    lock_sha256: str,
) -> Path:
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    expanded = path.expanduser()
    if not expanded.is_absolute():
        raise LinuxCertificationError("WhatsApp Linux receipt path must be absolute")
    candidate = Path(os.path.abspath(str(expanded)))
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise LinuxCertificationError("WhatsApp Linux receipt parent cannot be inspected") from exc
    if (
        candidate.exists()
        or candidate.is_symlink()
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise LinuxCertificationError("WhatsApp Linux receipt requires a new file in an owner-only directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(canonical_json(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise LinuxCertificationError("WhatsApp Linux matrix receipt cannot be written") from exc
    return candidate


__all__ = [
    "LinuxCertificationError",
    "collect_linux_runtime_receipt",
    "digest",
    "load_linux_certification_lock",
    "parse_canonical_linux_json",
    "runtime_tree_manifest",
    "runtime_tree_sha256",
    "service_tree_manifest",
    "validate_linux_matrix_receipt",
    "validate_linux_runtime_receipt",
    "write_linux_matrix_receipt",
]

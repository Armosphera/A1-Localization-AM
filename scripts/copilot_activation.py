#!/usr/bin/env python3
"""Issue and validate customer-bound A1 Copilot production activation."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_copilot_gateway"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SERVICE_ROOT))

from a1_copilot_gateway.activation import (  # noqa: E402
    EVIDENCE_GATES,
    RETRIEVAL_MODES,
    ActivationError,
    CorpusBinding,
    CustomerPolicy,
    ReleaseBinding,
    ValidatedEvidence,
    _json_file,
    _write_new,
    generate_activation_keypair,
    issue_activation_receipt,
    load_customer_policy,
    prepare_activation_body,
    provider_binding_from_runtime,
    trusted_file_sha256,
    validate_evidence_directory,
    write_activation_receipt,
)
from a1_copilot_gateway.canonical import canonical_json  # noqa: E402
from a1_copilot_gateway.errors import ContractError  # noqa: E402
from a1_copilot_gateway.policy import RuntimePolicy  # noqa: E402

from rag.engine.ate2_semantic_retrieval import (  # noqa: E402
    EXPECTED_MODEL_ID,
    inspect_semantic_index,
    load_ate2_lock,
    verify_model_snapshot,
)
from rag.engine.legal_rag_engine import inspect_index, load_corpus  # noqa: E402
from scripts.a1_release_tuple import A1ReleaseTupleError, validate_tuple  # noqa: E402
from scripts.validate_ate2_linux_evidence import EvidenceError, validate_evidence  # noqa: E402

DEFAULT_RELEASE_TUPLE = ROOT / "release/a1-suite-release-tuple.json"
DEFAULT_RELEASE_PUBLIC_KEY = ROOT / "release/a1-suite-release-public.pem"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
PRODUCTION_EVALUATION_KEYS = frozenset(
    {
        "schema_version",
        "status",
        "customer_profile_id",
        "retrieval_mode",
        "corpus_sha256",
        "index_sha256",
        "semantic_index_sha256",
        "model_lock_sha256",
        "case_set_sha256",
        "case_count",
        "thresholds",
        "measured",
        "expert_reviewed",
        "production_approved",
    }
)
METRICS = frozenset(
    {
        "armenian_language_acceptance",
        "authority_accuracy",
        "citation_precision",
        "citation_recall",
        "conflict_accuracy",
        "grounded_answer_accuracy",
        "refusal_accuracy",
        "temporal_accuracy",
    }
)
MINIMUM_THRESHOLDS = {
    "armenian_language_acceptance": 1.0,
    "authority_accuracy": 1.0,
    "citation_precision": 1.0,
    "citation_recall": 0.98,
    "conflict_accuracy": 1.0,
    "grounded_answer_accuracy": 0.95,
    "refusal_accuracy": 1.0,
    "temporal_accuracy": 0.98,
}


@dataclass(frozen=True)
class ArtifactBindings:
    customer_policy: CustomerPolicy
    release: ReleaseBinding
    corpus: CorpusBinding
    provider: dict[str, Any]
    production_evaluation_sha256: str


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def _path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("path must be absolute")
    return path


def _sha256_file(path: Path, *, label: str, owner_only: bool = False) -> str:
    return trusted_file_sha256(path, label=label, owner_only=owner_only)


def _release_binding(arguments: argparse.Namespace, *, now: dt.datetime | None = None) -> ReleaseBinding:
    value = validate_tuple(
        root=arguments.distribution_root,
        tuple_path=arguments.release_tuple,
        public_key_path=arguments.release_public_key,
        extracted_source=arguments.extracted_source,
        now=now,
    )
    body = value["body"]
    return ReleaseBinding(
        tuple_sha256=_sha256_file(arguments.release_tuple, label="A1 release tuple"),
        version=body["version"],
        source_manifest_sha256=body["source_manifest_sha256"],
        source_revision=body["source_revision"],
    )


def _corpus_binding(arguments: argparse.Namespace) -> CorpusBinding:
    snapshot = load_corpus(arguments.corpus_manifest, arguments.source_policy)
    metadata = snapshot.metadata
    _require(
        metadata["corpus_kind"] == "production" and metadata["production_approved"] is True,
        "Copilot activation requires a reviewed production corpus",
    )
    index = inspect_index(arguments.lexical_index)
    _require(
        index["corpus_kind"] == "production"
        and index["production_approved"] is True
        and index["corpus_sha256"] == metadata["corpus_sha256"]
        and index["source_policy_sha256"] == metadata["source_policy_sha256"],
        "Copilot lexical index does not bind the production corpus",
    )
    return CorpusBinding(
        manifest_sha256=_sha256_file(arguments.corpus_manifest, label="Copilot production corpus manifest"),
        corpus_sha256=metadata["corpus_sha256"],
        index_sha256=_sha256_file(arguments.lexical_index, label="Copilot lexical index"),
        source_policy_file_sha256=_sha256_file(arguments.source_policy, label="Copilot source policy"),
        source_policy_content_sha256=metadata["source_policy_sha256"],
    )


def _production_evaluation(
    path: Path,
    *,
    customer_profile_id: str,
    retrieval_mode: str,
    corpus: CorpusBinding,
    semantic_index_sha256: str | None,
    model_lock_sha256: str | None,
) -> str:
    value, raw = _json_file(path, label="Copilot production evaluation", owner_only=True)
    _require(set(value) == PRODUCTION_EVALUATION_KEYS, "Copilot production evaluation fields differ")
    _require(
        value["schema_version"] == 1
        and value["status"] == "PASS_COPILOT_PRODUCTION_EVALUATION"
        and value["customer_profile_id"] == customer_profile_id
        and value["retrieval_mode"] == retrieval_mode
        and value["corpus_sha256"] == corpus.corpus_sha256
        and value["index_sha256"] == corpus.index_sha256
        and value["semantic_index_sha256"] == semantic_index_sha256
        and value["model_lock_sha256"] == model_lock_sha256
        and isinstance(value["case_set_sha256"], str)
        and SHA256_RE.fullmatch(value["case_set_sha256"]) is not None
        and value["case_set_sha256"] != "0" * 64
        and isinstance(value["case_count"], int)
        and not isinstance(value["case_count"], bool)
        and value["case_count"] >= 100
        and value["expert_reviewed"] is True
        and value["production_approved"] is True,
        "Copilot production evaluation identity or approval differs",
    )
    thresholds = value["thresholds"]
    measured = value["measured"]
    _require(
        isinstance(thresholds, dict)
        and isinstance(measured, dict)
        and set(thresholds) == METRICS
        and set(measured) == METRICS,
        "Copilot production evaluation metrics differ",
    )
    for field in METRICS:
        threshold = thresholds[field]
        result = measured[field]
        _require(
            isinstance(threshold, (int, float))
            and not isinstance(threshold, bool)
            and isinstance(result, (int, float))
            and not isinstance(result, bool)
            and math.isfinite(float(threshold))
            and math.isfinite(float(result))
            and MINIMUM_THRESHOLDS[field] <= float(threshold) <= float(result) <= 1.0,
            f"Copilot production metric {field} does not pass its minimum",
        )
    return hashlib.sha256(raw).hexdigest()


def _semantic_provider(
    arguments: argparse.Namespace,
    *,
    corpus: CorpusBinding,
    customer_profile_id: str,
    provider_tuple_sha256: str,
) -> tuple[dict[str, Any], str]:
    required = {
        "semantic_index": arguments.semantic_index,
        "model_lock": arguments.model_lock,
        "model_dir": arguments.model_dir,
        "native_linux_evidence": arguments.native_linux_evidence,
        "native_platform": arguments.native_platform,
    }
    _require(all(required.values()), "semantic ATE-2 activation arguments are incomplete")
    lock, lock_sha256 = load_ate2_lock(arguments.model_lock)
    _require(lock["model"]["model_id"] == EXPECTED_MODEL_ID, "semantic model identity differs")
    verify_model_snapshot(arguments.model_dir, lock)
    semantic_sha256 = _sha256_file(arguments.semantic_index, label="Copilot semantic index")
    semantic = inspect_semantic_index(
        arguments.semantic_index,
        expected_corpus_sha256=corpus.corpus_sha256,
        expected_model_lock_sha256=lock_sha256,
    )
    _require(
        semantic["model_snapshot_tree_sha256"] == lock["model"]["snapshot_tree_sha256"],
        "semantic index model snapshot differs",
    )
    native_payload, _native_raw = _json_file(
        arguments.native_linux_evidence,
        label="ATE-2 native Linux evidence",
        maximum=4 * 1024 * 1024,
    )
    validate_evidence(native_payload, require_native_platform=arguments.native_platform)
    evaluation_sha256 = _production_evaluation(
        arguments.production_evaluation,
        customer_profile_id=customer_profile_id,
        retrieval_mode="semantic_ate2",
        corpus=corpus,
        semantic_index_sha256=semantic_sha256,
        model_lock_sha256=lock_sha256,
    )
    provider = provider_binding_from_runtime(
        retrieval_mode="semantic_ate2",
        provider_tuple_sha256=provider_tuple_sha256,
        semantic_model_lock=arguments.model_lock,
        semantic_index_sha256=semantic_sha256,
        native_platform=arguments.native_platform,
        native_runtime_evidence=arguments.native_linux_evidence,
        production_evaluation=arguments.production_evaluation,
    )
    return provider, evaluation_sha256


def _bindings(
    arguments: argparse.Namespace,
    *,
    evidence: ValidatedEvidence | None = None,
    now: dt.datetime | None = None,
) -> ArtifactBindings:
    customer_policy = load_customer_policy(
        arguments.customer_policy,
        expected_customer_profile_id=arguments.customer_profile_id,
        now=now,
    )
    release = _release_binding(arguments, now=now)
    corpus = _corpus_binding(arguments)
    provider_gate_sha256 = evidence.file_sha256["provider_tuple"] if evidence is not None else arguments.provider_tuple_sha256
    if arguments.retrieval_mode == "semantic_ate2":
        provider, evaluation_sha256 = _semantic_provider(
            arguments,
            corpus=corpus,
            customer_profile_id=customer_policy.customer_profile_id,
            provider_tuple_sha256=provider_gate_sha256,
        )
    else:
        _require(
            not any(
                (
                    arguments.semantic_index,
                    arguments.model_lock,
                    arguments.model_dir,
                    arguments.native_linux_evidence,
                    arguments.native_platform,
                )
            ),
            "lexical activation cannot include semantic provider arguments",
        )
        evaluation_sha256 = _production_evaluation(
            arguments.production_evaluation,
            customer_profile_id=customer_policy.customer_profile_id,
            retrieval_mode="lexical",
            corpus=corpus,
            semantic_index_sha256=None,
            model_lock_sha256=None,
        )
        provider = provider_binding_from_runtime(
            retrieval_mode="lexical",
            provider_tuple_sha256=provider_gate_sha256,
            production_evaluation=arguments.production_evaluation,
        )
    return ArtifactBindings(
        customer_policy=customer_policy,
        release=release,
        corpus=corpus,
        provider=provider,
        production_evaluation_sha256=evaluation_sha256,
    )


def _evidence_sources(values: list[str]) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for value in values:
        field, separator, raw_path = value.partition("=")
        _require(separator == "=" and field in EVIDENCE_GATES and field not in result, "evidence source mapping is invalid")
        result[field] = _path(raw_path)
    _require(set(result) == set(EVIDENCE_GATES), "every Copilot evidence source must be supplied exactly once")
    return result


def _bind_evidence_sources(evidence: ValidatedEvidence, sources: dict[str, Path]) -> None:
    for field, path in sources.items():
        actual = _sha256_file(path, label=f"Copilot {field} source evidence")
        _require(actual == evidence.source_sha256[field], f"Copilot {field} source evidence hash differs")


def _add_release(command: argparse.ArgumentParser) -> None:
    command.add_argument("--distribution-root", type=_path, default=ROOT)
    command.add_argument("--release-tuple", type=_path, default=DEFAULT_RELEASE_TUPLE)
    command.add_argument("--release-public-key", type=_path, default=DEFAULT_RELEASE_PUBLIC_KEY)
    command.add_argument("--extracted-source", action="store_true")


def _add_artifacts(command: argparse.ArgumentParser) -> None:
    _add_release(command)
    command.add_argument("--customer-profile-id", required=True)
    command.add_argument("--customer-policy", type=_path, required=True)
    command.add_argument("--retrieval-mode", choices=sorted(RETRIEVAL_MODES), required=True)
    command.add_argument("--corpus-manifest", type=_path, required=True)
    command.add_argument("--source-policy", type=_path, required=True)
    command.add_argument("--lexical-index", type=_path, required=True)
    command.add_argument("--production-evaluation", type=_path, required=True)
    command.add_argument("--semantic-index", type=_path)
    command.add_argument("--model-lock", type=_path)
    command.add_argument("--model-dir", type=_path)
    command.add_argument("--native-linux-evidence", type=_path)
    command.add_argument("--native-platform", choices=("linux/amd64", "linux/arm64"))
    command.add_argument("--provider-tuple-sha256", default="")


def _init_customer_policy(arguments: argparse.Namespace) -> dict[str, Any]:
    issued = arguments.issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = arguments.expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(issued < expires <= issued + dt.timedelta(days=366), "customer policy validity window is invalid")
    value = {
        "allowed_company_ids": sorted(set(arguments.allowed_company_id)),
        "allowed_user_ids": sorted(set(arguments.allowed_user_id)),
        "audit_digest_retention_days": arguments.audit_digest_retention_days,
        "content_retention_days": 0,
        "customer_profile_id": arguments.customer_profile_id,
        "enabled_channels": sorted(set(arguments.enabled_channel)),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "external_channel_activation_required": True,
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "owner_user_ids": sorted(set(arguments.owner_user_id)),
        "peer_uids": sorted(set(arguments.peer_uid)),
        "personal_data_training_allowed": False,
        "policy_id": arguments.policy_id,
        "schema_version": 1,
        "status": "PENDING",
    }
    _write_new(arguments.output, canonical_json(value), mode=0o600, label="Copilot customer policy template")
    return {"output": str(arguments.output), "status": "PENDING_HUMAN_AND_CUSTOMER_APPROVAL"}


def _init_evidence(arguments: argparse.Namespace) -> dict[str, Any]:
    target = arguments.output_dir
    _require(target.is_absolute() and not target.exists() and not target.is_symlink(), "evidence output directory is unsafe")
    parent = os.lstat(target.parent)
    _require(
        stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.geteuid()
        and stat.S_IMODE(parent.st_mode) & 0o077 == 0,
        "evidence output parent must be owner-only",
    )
    issued = arguments.issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = arguments.expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(issued < expires <= issued + dt.timedelta(days=366), "evidence validity window is invalid")
    os.mkdir(target, mode=0o700)
    os.chmod(target, 0o700)
    created: list[Path] = []
    try:
        for field, (filename, gate, attestations) in EVIDENCE_GATES.items():
            value = {
                "attestations": {name: False for name in sorted(attestations)},
                "corpus_sha256": arguments.corpus_sha256,
                "customer_profile_id": arguments.customer_profile_id,
                "expires_at": expires.isoformat().replace("+00:00", "Z"),
                "gate": gate,
                "issued_at": issued.isoformat().replace("+00:00", "Z"),
                "release_tuple_sha256": arguments.release_tuple_sha256,
                "retrieval_mode": arguments.retrieval_mode,
                "schema_version": 1,
                "source_evidence_sha256": f"REPLACE_WITH_DISTINCT_SHA256_FOR_{field.upper()}",
                "status": "PENDING",
            }
            path = target / filename
            _write_new(path, canonical_json(value), mode=0o600, label=f"Copilot {field} evidence template")
            created.append(path)
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        target.rmdir()
        raise
    return {"evidence_files": len(created), "output_dir": str(target), "status": "PENDING_EXTERNAL_EVIDENCE"}


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen", help="generate an owner-only Ed25519 activation keypair")
    keygen.add_argument("--private-key", type=_path, required=True)
    keygen.add_argument("--public-key", type=_path, required=True)
    policy = commands.add_parser("init-customer-policy", help="create a fail-closed customer policy template")
    policy.add_argument("--output", type=_path, required=True)
    policy.add_argument("--policy-id", required=True)
    policy.add_argument("--customer-profile-id", required=True)
    policy.add_argument("--allowed-company-id", action="append", type=int, required=True)
    policy.add_argument("--allowed-user-id", action="append", type=int, required=True)
    policy.add_argument("--owner-user-id", action="append", type=int, required=True)
    policy.add_argument("--peer-uid", action="append", type=int, required=True)
    policy.add_argument("--enabled-channel", action="append", choices=("odoo", "telegram", "whatsapp"), required=True)
    policy.add_argument("--audit-digest-retention-days", type=int, default=365)
    policy.add_argument("--issued-at", type=_timestamp, required=True)
    policy.add_argument("--expires-at", type=_timestamp, required=True)
    evidence = commands.add_parser("init-evidence", help="create bound fail-closed evidence templates")
    evidence.add_argument("--output-dir", type=_path, required=True)
    evidence.add_argument("--customer-profile-id", required=True)
    evidence.add_argument("--retrieval-mode", choices=sorted(RETRIEVAL_MODES), required=True)
    evidence.add_argument("--corpus-sha256", required=True)
    evidence.add_argument("--release-tuple-sha256", required=True)
    evidence.add_argument("--issued-at", type=_timestamp, required=True)
    evidence.add_argument("--expires-at", type=_timestamp, required=True)
    issue = commands.add_parser("issue", help="issue a short-lived production activation receipt")
    _add_artifacts(issue)
    issue.add_argument("--evidence-dir", type=_path, required=True)
    issue.add_argument("--evidence-source", action="append", default=[], metavar="GATE=/ABSOLUTE/PATH")
    issue.add_argument("--private-key", type=_path, required=True)
    issue.add_argument("--output", type=_path, required=True)
    issue.add_argument("--issued-at", type=_timestamp, required=True)
    issue.add_argument("--expires-at", type=_timestamp, required=True)
    issue.add_argument("--approve-production", action="store_true")
    validate = commands.add_parser("validate-env", help="validate production runtime environment and exact release")
    _add_release(validate)
    return value


def _env_path(name: str, *, required: bool = True) -> Path | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        if required:
            raise ContractError(f"{name} is required")
        return None
    return _path(raw)


def _validate_environment(arguments: argparse.Namespace) -> dict[str, Any]:
    policy = RuntimePolicy.from_env()
    if policy.legal_rag_mode != "production":
        return {"production_enabled": False, "status": "PASS_COPILOT_NON_PRODUCTION_PREFLIGHT"}
    activation = policy.production_activation
    _require(activation is not None, "Copilot production activation was not loaded")
    runtime = argparse.Namespace(
        distribution_root=arguments.distribution_root,
        release_tuple=_env_path("A1_COPILOT_RELEASE_TUPLE"),
        release_public_key=_env_path("A1_COPILOT_RELEASE_PUBLIC_KEY"),
        extracted_source=arguments.extracted_source,
        customer_profile_id=os.environ.get("A1_COPILOT_CUSTOMER_PROFILE_ID", ""),
        customer_policy=_env_path("A1_COPILOT_CUSTOMER_POLICY"),
        retrieval_mode="semantic_ate2" if policy.legal_semantic_mode == "production" else "lexical",
        corpus_manifest=_env_path("A1_LEGAL_RAG_CORPUS_MANIFEST"),
        source_policy=_env_path("A1_LEGAL_RAG_SOURCE_POLICY"),
        lexical_index=policy.legal_rag_db,
        production_evaluation=_env_path("A1_LEGAL_RAG_PRODUCTION_EVALUATION"),
        semantic_index=policy.legal_semantic_index,
        model_lock=policy.legal_semantic_model_lock,
        model_dir=policy.legal_semantic_model_dir,
        native_linux_evidence=_env_path("A1_LEGAL_RAG_ATE2_NATIVE_RUNTIME_EVIDENCE", required=False),
        native_platform=os.environ.get("A1_LEGAL_RAG_ATE2_NATIVE_PLATFORM", "").strip() or None,
        provider_tuple_sha256="1" * 64,
    )
    bindings = _bindings(runtime, now=dt.datetime.now(dt.timezone.utc))
    _require(
        activation.release_tuple_sha256 == bindings.release.tuple_sha256
        and activation.corpus_sha256 == bindings.corpus.corpus_sha256
        and activation.customer_profile_id == bindings.customer_policy.customer_profile_id
        and activation.provider_kind == bindings.provider["kind"],
        "Copilot production activation differs after full preflight",
    )
    return {
        "corpus_sha256": activation.corpus_sha256,
        "customer_profile_id": activation.customer_profile_id,
        "production_enabled": True,
        "provider_kind": activation.provider_kind,
        "receipt_sha256": activation.receipt_sha256,
        "release_tuple_sha256": activation.release_tuple_sha256,
        "status": "PASS_COPILOT_PRODUCTION_ACTIVATION",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "keygen":
            _private, public = generate_activation_keypair(arguments.private_key, arguments.public_key)
            result = {
                "public_key_file_sha256": hashlib.sha256(public.read_bytes()).hexdigest(),
                "status": "PASS_COPILOT_ACTIVATION_KEYPAIR_CREATED",
            }
        elif arguments.command == "init-customer-policy":
            result = _init_customer_policy(arguments)
        elif arguments.command == "init-evidence":
            result = _init_evidence(arguments)
        elif arguments.command == "issue":
            _require(arguments.approve_production, "--approve-production is required")
            release = _release_binding(arguments, now=arguments.issued_at)
            corpus = _corpus_binding(arguments)
            evidence = validate_evidence_directory(
                arguments.evidence_dir,
                customer_profile_id=arguments.customer_profile_id,
                retrieval_mode=arguments.retrieval_mode,
                corpus_sha256=corpus.corpus_sha256,
                release_tuple_sha256=release.tuple_sha256,
                now=arguments.issued_at,
            )
            _bind_evidence_sources(evidence, _evidence_sources(arguments.evidence_source))
            bindings = _bindings(arguments, evidence=evidence, now=arguments.issued_at)
            _require(
                evidence.source_sha256["customer_policy"] == bindings.customer_policy.file_sha256,
                "customer-policy gate does not bind the exact customer policy",
            )
            _require(
                evidence.source_sha256["legal_answer_evaluation"] == bindings.production_evaluation_sha256,
                "evaluation gate does not bind the exact production result",
            )
            body = prepare_activation_body(
                customer_policy=bindings.customer_policy,
                retrieval_mode=arguments.retrieval_mode,
                release=bindings.release,
                corpus=bindings.corpus,
                provider=bindings.provider,
                evidence=evidence,
                issued_at=arguments.issued_at,
                expires_at=arguments.expires_at,
            )
            receipt = issue_activation_receipt(body, private_key_path=arguments.private_key)
            output = write_activation_receipt(arguments.output, receipt)
            result = {
                "customer_profile_id": arguments.customer_profile_id,
                "production_enabled": True,
                "receipt_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                "retrieval_mode": arguments.retrieval_mode,
                "status": "PASS_COPILOT_PRODUCTION_ACTIVATION_ISSUED",
            }
        else:
            result = _validate_environment(arguments)
    except (ActivationError, A1ReleaseTupleError, ContractError, EvidenceError, OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

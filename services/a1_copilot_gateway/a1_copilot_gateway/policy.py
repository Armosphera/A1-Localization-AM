"""Fail-closed runtime identity and channel policy."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import AuthorizationError, ContractError

CHANNELS = frozenset({"odoo", "telegram", "whatsapp"})
ROLES = frozenset({"viewer", "owner"})
LEGAL_RAG_MODES = frozenset({"disabled", "evaluation", "production"})
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


def _positive_ids(value: str, label: str) -> frozenset[int]:
    values: set[int] = set()
    for raw in value.split(","):
        item = raw.strip()
        if not item:
            continue
        if not item.isdecimal() or int(item) <= 0:
            raise ContractError(f"{label} contains an invalid identity")
        values.add(int(item))
    if not values:
        raise ContractError(f"{label} must not be empty")
    return frozenset(values)


def _boolean(value: str, label: str) -> bool:
    normalized = value.strip().lower()
    if normalized not in {"true", "false"}:
        raise ContractError(f"{label} must be true or false")
    return normalized == "true"


@dataclass(frozen=True)
class RuntimePolicy:
    allowed_company_ids: frozenset[int]
    allowed_user_ids: frozenset[int]
    owner_user_ids: frozenset[int]
    peer_uids: frozenset[int]
    enabled_channels: frozenset[str] = frozenset({"odoo"})
    audit_log: Path | None = None
    armsoft_socket: Path | None = None
    legal_rag_db: Path | None = None
    legal_rag_mode: str = "disabled"
    legal_rag_expected_corpus_sha256: str = ""
    legal_rag_expected_index_sha256: str = ""
    legal_rag_production_approved: bool = False
    legal_semantic_index: Path | None = None
    legal_semantic_mode: str = "disabled"
    legal_semantic_expected_index_sha256: str = ""
    legal_semantic_model_dir: Path | None = None
    legal_semantic_model_lock: Path | None = None
    legal_semantic_expected_model_lock_sha256: str = ""
    legal_semantic_production_approved: bool = False
    production_activation: Any | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> RuntimePolicy:
        source = env or os.environ
        allowed_company_ids = _positive_ids(
            source.get("A1_COPILOT_ALLOWED_COMPANY_IDS", ""),
            "A1_COPILOT_ALLOWED_COMPANY_IDS",
        )
        allowed_user_ids = _positive_ids(
            source.get("A1_COPILOT_ALLOWED_USER_IDS", ""),
            "A1_COPILOT_ALLOWED_USER_IDS",
        )
        owner_user_ids = _positive_ids(
            source.get("A1_COPILOT_OWNER_USER_IDS", ""),
            "A1_COPILOT_OWNER_USER_IDS",
        )
        peer_uids = _positive_ids(
            source.get("A1_COPILOT_PEER_UIDS", ""),
            "A1_COPILOT_PEER_UIDS",
        )
        if not owner_user_ids <= allowed_user_ids:
            raise ContractError("A1_COPILOT_OWNER_USER_IDS must be included in A1_COPILOT_ALLOWED_USER_IDS")
        channels = frozenset(
            item.strip().lower()
            for item in source.get("A1_COPILOT_ENABLED_CHANNELS", "odoo").split(",")
            if item.strip()
        )
        if not channels or not channels <= CHANNELS:
            raise ContractError("A1_COPILOT_ENABLED_CHANNELS contains an unsupported channel")
        audit = source.get("A1_COPILOT_AUDIT_LOG", "").strip()
        armsoft = source.get("A1_ARMSOFT_GATEWAY_SOCKET", "").strip()
        legal = source.get("A1_LEGAL_RAG_DB", "").strip()
        legal_mode = source.get("A1_LEGAL_RAG_MODE", "disabled").strip().lower()
        legal_hash = source.get("A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256", "").strip().lower()
        legal_index_hash = source.get("A1_LEGAL_RAG_EXPECTED_INDEX_SHA256", "").strip().lower()
        direct_legal_approval = _boolean(
            source.get("A1_LEGAL_RAG_PRODUCTION_APPROVED", "false"),
            "A1_LEGAL_RAG_PRODUCTION_APPROVED",
        )
        semantic_index = source.get("A1_LEGAL_RAG_SEMANTIC_INDEX", "").strip()
        semantic_mode = source.get("A1_LEGAL_RAG_SEMANTIC_MODE", "disabled").strip().lower()
        semantic_index_hash = source.get("A1_LEGAL_RAG_SEMANTIC_EXPECTED_INDEX_SHA256", "").strip().lower()
        semantic_model_dir = source.get("A1_LEGAL_RAG_ATE2_MODEL_DIR", "").strip()
        semantic_model_lock = source.get("A1_LEGAL_RAG_ATE2_MODEL_LOCK", "").strip()
        semantic_model_lock_hash = source.get("A1_LEGAL_RAG_ATE2_EXPECTED_LOCK_SHA256", "").strip().lower()
        direct_semantic_approval = _boolean(
            source.get("A1_LEGAL_RAG_SEMANTIC_PRODUCTION_APPROVED", "false"),
            "A1_LEGAL_RAG_SEMANTIC_PRODUCTION_APPROVED",
        )
        if direct_legal_approval or direct_semantic_approval:
            raise ContractError("direct Copilot production approval flags are forbidden; use a signed activation receipt")
        if legal_mode not in LEGAL_RAG_MODES:
            raise ContractError("A1_LEGAL_RAG_MODE is unsupported")
        if legal:
            if legal_mode == "disabled":
                raise ContractError("A1_LEGAL_RAG_MODE must be explicit when a legal index is configured")
            if not SHA256_RE.fullmatch(legal_hash):
                raise ContractError("A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256 is invalid")
            if not SHA256_RE.fullmatch(legal_index_hash):
                raise ContractError("A1_LEGAL_RAG_EXPECTED_INDEX_SHA256 is invalid")
        elif legal_mode != "disabled" or legal_hash or legal_index_hash:
            raise ContractError("legal RAG activation metadata requires A1_LEGAL_RAG_DB")
        if semantic_mode not in LEGAL_RAG_MODES:
            raise ContractError("A1_LEGAL_RAG_SEMANTIC_MODE is unsupported")
        if semantic_index:
            if not legal:
                raise ContractError("semantic retrieval requires A1_LEGAL_RAG_DB")
            if semantic_mode == "disabled" or semantic_mode != legal_mode:
                raise ContractError("semantic retrieval mode must match the legal RAG mode")
            if not SHA256_RE.fullmatch(semantic_index_hash):
                raise ContractError("A1_LEGAL_RAG_SEMANTIC_EXPECTED_INDEX_SHA256 is invalid")
            if not semantic_model_dir or not semantic_model_lock:
                raise ContractError("semantic retrieval requires exact local ATE-2 artifacts")
            if not all(
                Path(value).is_absolute()
                for value in (semantic_index, semantic_model_dir, semantic_model_lock)
            ):
                raise ContractError("semantic retrieval paths must be absolute")
            if not SHA256_RE.fullmatch(semantic_model_lock_hash):
                raise ContractError("A1_LEGAL_RAG_ATE2_EXPECTED_LOCK_SHA256 is invalid")
        elif (
            semantic_mode != "disabled"
            or semantic_index_hash
            or semantic_model_dir
            or semantic_model_lock
            or semantic_model_lock_hash
        ):
            raise ContractError("semantic activation metadata requires A1_LEGAL_RAG_SEMANTIC_INDEX")

        activation_fields = {
            "A1_COPILOT_ACTIVATION_RECEIPT": source.get("A1_COPILOT_ACTIVATION_RECEIPT", "").strip(),
            "A1_COPILOT_ACTIVATION_PUBLIC_KEY": source.get("A1_COPILOT_ACTIVATION_PUBLIC_KEY", "").strip(),
            "A1_COPILOT_CUSTOMER_PROFILE_ID": source.get("A1_COPILOT_CUSTOMER_PROFILE_ID", "").strip(),
            "A1_COPILOT_CUSTOMER_POLICY": source.get("A1_COPILOT_CUSTOMER_POLICY", "").strip(),
            "A1_COPILOT_RELEASE_PUBLIC_KEY": source.get("A1_COPILOT_RELEASE_PUBLIC_KEY", "").strip(),
            "A1_COPILOT_RELEASE_TUPLE": source.get("A1_COPILOT_RELEASE_TUPLE", "").strip(),
            "A1_LEGAL_RAG_CORPUS_MANIFEST": source.get("A1_LEGAL_RAG_CORPUS_MANIFEST", "").strip(),
            "A1_LEGAL_RAG_SOURCE_POLICY": source.get("A1_LEGAL_RAG_SOURCE_POLICY", "").strip(),
            "A1_LEGAL_RAG_PRODUCTION_EVALUATION": source.get("A1_LEGAL_RAG_PRODUCTION_EVALUATION", "").strip(),
        }
        native_evidence = source.get("A1_LEGAL_RAG_ATE2_NATIVE_RUNTIME_EVIDENCE", "").strip()
        native_platform = source.get("A1_LEGAL_RAG_ATE2_NATIVE_PLATFORM", "").strip()
        production_activation = None
        if legal_mode == "production":
            missing = sorted(field for field, value in activation_fields.items() if not value)
            if missing:
                raise ContractError(f"production Copilot activation metadata is incomplete: {', '.join(missing)}")
            path_values = {
                field: Path(value)
                for field, value in activation_fields.items()
                if field != "A1_COPILOT_CUSTOMER_PROFILE_ID"
            }
            if not all(path.is_absolute() for path in path_values.values()):
                raise ContractError("production Copilot activation paths must be absolute")
            from .activation import (
                RuntimeExpectation,
                _json_file,
                load_activation_receipt,
                load_customer_policy,
                provider_binding_from_runtime,
                trusted_file_sha256,
            )
            from .canonical import digest

            customer_policy = load_customer_policy(
                path_values["A1_COPILOT_CUSTOMER_POLICY"],
                allowed_company_ids=allowed_company_ids,
                allowed_user_ids=allowed_user_ids,
                owner_user_ids=owner_user_ids,
                peer_uids=peer_uids,
                enabled_channels=channels,
                expected_customer_profile_id=activation_fields["A1_COPILOT_CUSTOMER_PROFILE_ID"],
            )
            manifest, manifest_raw = _json_file(
                path_values["A1_LEGAL_RAG_CORPUS_MANIFEST"],
                label="Copilot production corpus manifest",
                canonical=False,
            )
            source_policy, source_policy_raw = _json_file(
                path_values["A1_LEGAL_RAG_SOURCE_POLICY"],
                label="Copilot legal source policy",
                canonical=False,
            )
            source_policy_content_sha256 = digest(source_policy)
            if (
                manifest.get("schema_version") != 1
                or manifest.get("corpus_kind") != "production"
                or manifest.get("production_approved") is not True
                or manifest.get("corpus_sha256") != legal_hash
                or manifest.get("source_policy_sha256") != source_policy_content_sha256
            ):
                raise ContractError("production corpus manifest is not approved or does not bind the runtime")
            if trusted_file_sha256(Path(legal), label="Copilot lexical index") != legal_index_hash:
                raise ContractError("Copilot lexical index hash differs from the runtime")
            retrieval_mode = "semantic_ate2" if semantic_mode == "production" else "lexical"
            if semantic_mode == "production":
                if not native_evidence or native_platform not in {"linux/amd64", "linux/arm64"}:
                    raise ContractError("production ATE-2 activation requires exact native-platform evidence")
                native_path = Path(native_evidence)
                evaluation_path = path_values["A1_LEGAL_RAG_PRODUCTION_EVALUATION"]
                if not native_path.is_absolute():
                    raise ContractError("production ATE-2 evidence path must be absolute")
                if trusted_file_sha256(Path(semantic_index), label="Copilot semantic index") != semantic_index_hash:
                    raise ContractError("Copilot semantic index hash differs from the runtime")
                provider = provider_binding_from_runtime(
                    retrieval_mode=retrieval_mode,
                    provider_tuple_sha256="1" * 64,
                    semantic_model_lock=Path(semantic_model_lock),
                    semantic_index_sha256=semantic_index_hash,
                    native_platform=native_platform,
                    native_runtime_evidence=native_path,
                    production_evaluation=evaluation_path,
                )
                if provider["model_lock_sha256"] != semantic_model_lock_hash:
                    raise ContractError("ATE-2 model lock hash differs from the runtime")
            else:
                if native_evidence or native_platform:
                    raise ContractError("lexical production activation cannot carry ATE-2 runtime evidence")
                provider = provider_binding_from_runtime(
                    retrieval_mode=retrieval_mode,
                    provider_tuple_sha256="1" * 64,
                    production_evaluation=path_values["A1_LEGAL_RAG_PRODUCTION_EVALUATION"],
                )
            production_activation = load_activation_receipt(
                path_values["A1_COPILOT_ACTIVATION_RECEIPT"],
                path_values["A1_COPILOT_ACTIVATION_PUBLIC_KEY"],
                expected=RuntimeExpectation(
                    customer_profile_id=activation_fields["A1_COPILOT_CUSTOMER_PROFILE_ID"],
                    retrieval_mode=retrieval_mode,
                    runtime_identity_sha256=customer_policy.runtime_identity_sha256,
                    customer_policy_sha256=customer_policy.file_sha256,
                    release_tuple_sha256=trusted_file_sha256(
                        path_values["A1_COPILOT_RELEASE_TUPLE"],
                        label="A1 release tuple",
                    ),
                    corpus_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
                    corpus_sha256=legal_hash,
                    index_sha256=legal_index_hash,
                    source_policy_file_sha256=hashlib.sha256(source_policy_raw).hexdigest(),
                    source_policy_content_sha256=source_policy_content_sha256,
                    provider={key: value for key, value in provider.items() if key != "provider_tuple_sha256"},
                ),
            )
        elif any(activation_fields.values()) or native_evidence or native_platform:
            raise ContractError("Copilot activation metadata is forbidden outside production mode")

        legal_approved = production_activation is not None
        semantic_approved = production_activation is not None and semantic_mode == "production"
        return cls(
            allowed_company_ids=allowed_company_ids,
            allowed_user_ids=allowed_user_ids,
            owner_user_ids=owner_user_ids,
            peer_uids=peer_uids,
            enabled_channels=channels,
            audit_log=Path(audit) if audit else None,
            armsoft_socket=Path(armsoft) if armsoft else None,
            legal_rag_db=Path(legal) if legal else None,
            legal_rag_mode=legal_mode,
            legal_rag_expected_corpus_sha256=legal_hash,
            legal_rag_expected_index_sha256=legal_index_hash,
            legal_rag_production_approved=legal_approved,
            legal_semantic_index=Path(semantic_index) if semantic_index else None,
            legal_semantic_mode=semantic_mode,
            legal_semantic_expected_index_sha256=semantic_index_hash,
            legal_semantic_model_dir=Path(semantic_model_dir) if semantic_model_dir else None,
            legal_semantic_model_lock=Path(semantic_model_lock) if semantic_model_lock else None,
            legal_semantic_expected_model_lock_sha256=semantic_model_lock_hash,
            legal_semantic_production_approved=semantic_approved,
            production_activation=production_activation,
        )

    def authorize(
        self,
        *,
        actor_id: int,
        company_id: int,
        role: str,
        channel: str,
        peer_uid: int | None,
    ) -> None:
        if peer_uid is None or peer_uid not in self.peer_uids:
            raise AuthorizationError("copilot Unix peer is not authorized")
        if company_id not in self.allowed_company_ids:
            raise AuthorizationError("copilot company is not authorized")
        if actor_id not in self.allowed_user_ids:
            raise AuthorizationError("copilot user is not authorized")
        if role not in ROLES:
            raise AuthorizationError("copilot role is not authorized")
        if role == "owner" and actor_id not in self.owner_user_ids:
            raise AuthorizationError("copilot owner role is not authorized")
        if channel not in self.enabled_channels:
            raise AuthorizationError("copilot channel is disabled")

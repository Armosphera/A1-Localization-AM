#!/usr/bin/env python3
"""Preflight one public Armenian legal-source item before local RAG intake."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
AUTHORIZATION_PATH = ROOT / "data" / "governance" / "legal_source_development_authorization.json"
POLICY_PATH = ROOT / "data" / "governance" / "legal_source_development_policy.json"
RETRIEVAL_POLICY_PATH = ROOT / "data" / "governance" / "legal_rag_source_policy_v1.json"
OWNER_RECEIPT_SHA256 = "eaaa9257b9694e204a5cb7a6f4d455366418bbe4abc3f57622f45668f76cd46e"
ARLIS_ACT_PATH = re.compile(r"^/(?:hy|en)/acts/[0-9]+(?:/(?:latest|download/act))?/?$")
SAFE_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
REQUEST_KEYS = frozenset(
    {
        "schema_version",
        "source_id",
        "content_class",
        "source_url",
        "acquisition_mode",
        "intended_uses",
        "bulk_crawl",
        "model_training",
        "redistribution",
        "contains_verbatim_source_text",
        "contains_personal_data",
        "content_scope_review_passed",
        "privacy_review_passed",
        "precedential_status_review_passed",
    }
)
KNOWN_ACQUISITION_MODES = frozenset(
    {"manual_file", "single_document_https", "single_document_metadata_https"}
)
KNOWN_ALLOWED_USES = frozenset(
    {
        "chunking",
        "citation_bound_generation_context",
        "citation_metadata",
        "embedding",
        "evaluation",
        "local_immutable_storage",
        "official_source_cross_check",
        "retrieval",
        "topic_discovery",
    }
)
EXPECTED_SOURCES = {
    "accountant_am": {
        "enabled": True,
        "hosts": {"accountant.am", "www.accountant.am"},
        "path_policy": "any_public_path",
        "path_prefixes": {"/"},
        "runtime_source_key": "accountant-am",
        "allow_query_parameters": True,
        "content_classes": {"source_metadata"},
        "acquisition_modes": {"single_document_metadata_https"},
    },
    "arlis_am": {
        "enabled": True,
        "hosts": {"arlis.am", "www.arlis.am"},
        "path_policy": "arlis_official_act",
        "path_prefixes": {"/en/acts/", "/hy/acts/"},
        "runtime_source_key": "arlis",
        "allow_query_parameters": False,
        "content_classes": {"official_legal_act_text", "official_translation"},
        "acquisition_modes": {"manual_file", "single_document_https"},
    },
    "datalex_am": {
        "enabled": True,
        "hosts": {"datalex.am", "www.datalex.am"},
        "path_policy": "any_public_path",
        "path_prefixes": {"/"},
        "runtime_source_key": "datalex",
        "allow_query_parameters": True,
        "content_classes": {"source_metadata"},
        "acquisition_modes": {"single_document_metadata_https"},
    },
    "petekamutner_am": {
        "enabled": True,
        "hosts": {"petekamutner.am", "src.am", "www.petekamutner.am", "www.src.am"},
        "path_policy": "any_public_path",
        "path_prefixes": {"/"},
        "runtime_source_key": "src-tax-customs",
        "allow_query_parameters": True,
        "content_classes": {"official_blank_form", "official_legal_act_text", "official_tax_guidance"},
        "acquisition_modes": {"manual_file", "single_document_https"},
    },
}


class IntakePolicyError(RuntimeError):
    """The intake request or policy is unsafe or malformed."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise IntakePolicyError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise IntakePolicyError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise IntakePolicyError(f"{path.name} must contain one JSON object")
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise IntakePolicyError(f"could not hash {path.name}") from exc
    return digest.hexdigest()


def load_controls(
    authorization_path: Path = AUTHORIZATION_PATH,
    policy_path: Path = POLICY_PATH,
) -> tuple[dict[str, Any], dict[str, Any]]:
    authorization = _load_json(authorization_path)
    policy = _load_json(policy_path)
    retrieval_relative = policy.get("retrieval_policy_path")
    if not isinstance(retrieval_relative, str):
        raise IntakePolicyError("development policy does not bind a retrieval policy")
    retrieval_policy_path = ROOT / retrieval_relative
    retrieval_policy = _load_json(retrieval_policy_path)
    decision = authorization.get("decision", {})
    scope = authorization.get("scope", {})
    global_policy = policy.get("global_policy", {})
    if (
        authorization.get("schema_version") != 2
        or authorization.get("authorization_id") != "a1-public-legal-source-development-2026-07-19"
        or authorization.get("status") != "owner_authorized_controlled_development"
        or authorization.get("owner", {}).get("name") != "Samvel Stepanyan"
        or authorization.get("owner", {}).get("cryptographic_signature_present") is not False
        or authorization.get("owner", {}).get("private_owner_receipt_sha256") != OWNER_RECEIPT_SHA256
        or decision.get("permission_email_response_required_before_development") is not False
        or decision.get("controlled_public_source_development_permitted") is not True
        or decision.get("production_release_permitted") is not False
        or scope.get("additional_sources_require_explicit_registry_entry") is not True
        or scope.get("datalex_metadata_sourcing_enabled") is not True
        or scope.get("datalex_source_body_embedding_enabled") is not False
        or scope.get("accountant_am_metadata_link_enabled") is not True
        or scope.get("accountant_am_published_article_embedding_enabled") is not False
    ):
        raise IntakePolicyError("owner development authorization is not exact or fail-closed")
    if (
        policy.get("schema_version") != 2
        or policy.get("policy_version") != "1.0.0-dev"
        or policy.get("status") != "owner_authorized_controlled_development"
        or policy.get("authorization_path") != str(authorization_path.relative_to(ROOT))
        or retrieval_relative != "data/governance/legal_rag_source_policy_v1.json"
        or policy.get("retrieval_policy_sha256") != _sha256_file(retrieval_policy_path)
        or policy.get("runtime_integration_enabled") is not False
        or policy.get("production_release_enabled") is not False
        or global_policy.get("permission_email_response_required_before_development") is not False
        or global_policy.get("bulk_crawl_permitted") is not False
        or global_policy.get("source_body_may_enter_git") is not False
        or global_policy.get("additional_sources_require_explicit_registry_entry") is not True
    ):
        raise IntakePolicyError("development intake policy is not exact or fail-closed")
    sources = policy.get("sources")
    if not isinstance(sources, list) or [item.get("source_id") for item in sources if isinstance(item, dict)] != [
        "accountant_am",
        "arlis_am",
        "datalex_am",
        "petekamutner_am",
    ]:
        raise IntakePolicyError("development policy source inventory is invalid")
    retrieval_sources = retrieval_policy.get("sources")
    if retrieval_policy.get("schema_version") != 1 or not isinstance(retrieval_sources, list):
        raise IntakePolicyError("retrieval source policy is invalid")
    retrieval_by_key = {
        item.get("source_key"): item for item in retrieval_sources if isinstance(item, dict)
    }
    if set(retrieval_by_key) != {item["runtime_source_key"] for item in EXPECTED_SOURCES.values()}:
        raise IntakePolicyError("retrieval and acquisition source inventories differ")
    forbidden = set(global_policy.get("prohibited_uses", []))
    if (
        not {"model_training", "fine_tuning", "public_corpus_redistribution"}.issubset(forbidden)
        or set(global_policy.get("allowed_acquisition_modes", [])) != KNOWN_ACQUISITION_MODES
    ):
        raise IntakePolicyError("development policy weakens prohibited uses")
    for source in sources:
        source_id = source.get("source_id")
        expected = EXPECTED_SOURCES[source_id]
        runtime_source = retrieval_by_key.get(source.get("runtime_source_key"))
        rules = source.get("content_rules")
        enabled = source.get("development_sourcing_enabled")
        if (
            type(enabled) is not bool
            or not isinstance(rules, list)
            or enabled is not expected["enabled"]
            or set(source.get("allowed_hosts", [])) != expected["hosts"]
            or source.get("url_path_policy") != expected["path_policy"]
            or set(source.get("allowed_path_prefixes", [])) != expected["path_prefixes"]
            or source.get("runtime_source_key") != expected["runtime_source_key"]
            or source.get("allow_query_parameters") is not expected["allow_query_parameters"]
            or set(source.get("allowed_acquisition_modes", [])) != expected["acquisition_modes"]
            or {rule.get("content_class") for rule in rules if isinstance(rule, dict)} != expected["content_classes"]
            or runtime_source is None
            or set(runtime_source.get("allowed_hosts", [])) != expected["hosts"]
            or set(runtime_source.get("allowed_path_prefixes", [])) != expected["path_prefixes"]
            or source.get("authority_class") != runtime_source.get("authority_class")
        ):
            raise IntakePolicyError("every source must define content rules")
        if not enabled:
            if rules or source.get("allowed_acquisition_modes") != [] or not source.get("disabled_reason"):
                raise IntakePolicyError("disabled sources must expose no acquisition mode or content rule")
            continue
        if not rules:
            raise IntakePolicyError("enabled sources must define content rules")
        for rule in rules:
            uses = rule.get("allowed_uses")
            if (
                not isinstance(uses, list)
                or not uses
                or not set(uses).issubset(KNOWN_ALLOWED_USES)
                or forbidden.intersection(uses)
                or type(rule.get("verbatim_source_text_permitted")) is not bool
                or type(rule.get("content_scope_review_required")) is not bool
                or type(rule.get("privacy_review_required")) is not bool
                or type(rule.get("precedential_status_review_required")) is not bool
            ):
                raise IntakePolicyError("a source rule contains invalid or prohibited uses")
            if source.get("allowed_acquisition_modes") == ["single_document_metadata_https"] and (
                rule.get("verbatim_source_text_permitted") is not False
                or {"chunking", "embedding", "retrieval"}.intersection(uses)
            ):
                raise IntakePolicyError("metadata-only sources cannot authorize source-body use")
    return authorization, policy


def _request(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != REQUEST_KEYS or value.get("schema_version") != 1:
        raise IntakePolicyError("intake request has an invalid exact schema")
    token_fields = ("source_id", "content_class", "acquisition_mode")
    if any(not isinstance(value.get(key), str) or not SAFE_TOKEN.fullmatch(value[key]) for key in token_fields):
        raise IntakePolicyError("intake request contains an invalid identifier")
    flags = (
        "bulk_crawl",
        "model_training",
        "redistribution",
        "contains_verbatim_source_text",
        "contains_personal_data",
        "content_scope_review_passed",
        "privacy_review_passed",
        "precedential_status_review_passed",
    )
    if any(type(value.get(key)) is not bool for key in flags):
        raise IntakePolicyError("intake request flags must be booleans")
    uses = value.get("intended_uses")
    if (
        not isinstance(uses, list)
        or not uses
        or len(uses) != len(set(uses))
        or any(not isinstance(item, str) or not SAFE_TOKEN.fullmatch(item) for item in uses)
    ):
        raise IntakePolicyError("intended uses must be unique safe identifiers")
    return value


def _validate_url(request: dict[str, Any], source: dict[str, Any]) -> None:
    source_url = request.get("source_url")
    if not isinstance(source_url, str) or len(source_url) > 2048:
        raise IntakePolicyError("source URL is invalid")
    try:
        parsed = urlsplit(source_url)
        port = parsed.port
    except ValueError as exc:
        raise IntakePolicyError("source URL is malformed") from exc
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
        or parsed.fragment
        or host not in source.get("allowed_hosts", [])
    ):
        raise IntakePolicyError("source URL is outside the exact HTTPS host boundary")
    if parsed.query and source.get("allow_query_parameters") is not True:
        raise IntakePolicyError("query parameters are not allowed for this source")
    path = parsed.path or "/"
    lowered_path = path.lower()
    if "\\" in path or any(token in lowered_path for token in ("%2e", "%2f", "%5c")):
        raise IntakePolicyError("source URL path contains ambiguous encoding")
    prefixes = source.get("allowed_path_prefixes", [])
    if not isinstance(prefixes, list) or not any(path.startswith(prefix) for prefix in prefixes):
        raise IntakePolicyError("source URL path is outside the registered prefix boundary")
    path_policy = source.get("url_path_policy")
    if path_policy == "arlis_official_act" and not ARLIS_ACT_PATH.fullmatch(path):
        raise IntakePolicyError("ARLIS intake is limited to exact official-act paths")
    if path_policy not in {"arlis_official_act", "any_public_path"}:
        raise IntakePolicyError("source path policy is unsupported")


@dataclass(frozen=True)
class IntakeDecision:
    allowed: bool
    authorization_id: str
    policy_version: str
    source_id: str
    content_class: str
    authority_class: str
    source_url: str
    acquisition_mode: str
    intended_uses: tuple[str, ...]
    runtime_integration_enabled: bool
    production_release_enabled: bool
    permission_email_response_required_before_development: bool


def evaluate(request_value: Any) -> IntakeDecision:
    authorization, policy = load_controls()
    request = _request(request_value)
    if request["bulk_crawl"] or request["model_training"] or request["redistribution"]:
        raise IntakePolicyError("bulk crawl, model training, and redistribution are prohibited")
    sources = {source["source_id"]: source for source in policy["sources"]}
    source = sources.get(request["source_id"])
    if source is None:
        raise IntakePolicyError("source is not explicitly registered")
    if source.get("development_sourcing_enabled") is not True:
        raise IntakePolicyError("source is explicitly disabled for development sourcing")
    if request["acquisition_mode"] not in policy["global_policy"]["allowed_acquisition_modes"]:
        raise IntakePolicyError("acquisition mode is not globally allowed")
    if request["acquisition_mode"] not in source["allowed_acquisition_modes"]:
        raise IntakePolicyError("acquisition mode is not allowed for this source")
    _validate_url(request, source)
    rules = {rule["content_class"]: rule for rule in source["content_rules"]}
    rule = rules.get(request["content_class"])
    if rule is None:
        raise IntakePolicyError("content class is not allowed for this source")
    if not set(request["intended_uses"]).issubset(set(rule["allowed_uses"])):
        raise IntakePolicyError("intended use exceeds the content-class allowlist")
    if request["contains_verbatim_source_text"] and rule["verbatim_source_text_permitted"] is not True:
        raise IntakePolicyError("verbatim source text is prohibited for this content class")
    if rule["content_scope_review_required"] is True and request["content_scope_review_passed"] is not True:
        raise IntakePolicyError("content-scope review is required")
    if rule["privacy_review_required"] is True:
        if request["privacy_review_passed"] is not True or request["contains_personal_data"] is not False:
            raise IntakePolicyError("privacy review and absence of personal data are required")
    elif request["contains_personal_data"]:
        raise IntakePolicyError("personal data is outside the public-source development authorization")
    if rule["precedential_status_review_required"] is True and request["precedential_status_review_passed"] is not True:
        raise IntakePolicyError("precedential-status review is required")
    return IntakeDecision(
        allowed=True,
        authorization_id=authorization["authorization_id"],
        policy_version=policy["policy_version"],
        source_id=request["source_id"],
        content_class=request["content_class"],
        authority_class=source["authority_class"],
        source_url=request["source_url"],
        acquisition_mode=request["acquisition_mode"],
        intended_uses=tuple(sorted(request["intended_uses"])),
        runtime_integration_enabled=False,
        production_release_enabled=False,
        permission_email_response_required_before_development=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, help="JSON intake request to preflight")
    parser.add_argument("--self-check", action="store_true", help="validate the authorization and policy only")
    arguments = parser.parse_args()
    try:
        if arguments.self_check:
            load_controls()
            print("[legal-source-intake] PASS owner-authorized development policy is fail-closed")
            return 0
        if arguments.request is None:
            raise IntakePolicyError("--request or --self-check is required")
        decision = evaluate(_load_json(arguments.request))
        print(json.dumps(asdict(decision), ensure_ascii=True, sort_keys=True))
        return 0
    except (IntakePolicyError, OSError, ValueError) as exc:
        print(f"[legal-source-intake] DENY {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

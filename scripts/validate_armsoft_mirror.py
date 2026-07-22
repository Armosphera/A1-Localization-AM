#!/usr/bin/env python3
"""Fail-closed static gate for the optional Armsoft source-mirror layer."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR = ROOT / "connectors/a1_armsoft_mirror"
SERVICE = ROOT / "services/a1_armsoft_mcp"
ADDON = ROOT / "addons_a1/a1_suite_armsoft_trace"
sys.path.insert(0, str(CONNECTOR))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantDocumentDetailContract,
    HybridReconciliationContract,
    HybridTraceProjectionContract,
    HybridTracePublicationContract,
    MirrorContract,
    OnlineMirrorMappingContract,
)
from a1_armsoft_mirror.linux_certification import (  # noqa: E402
    connector_tree_sha256,
    load_linux_certification_lock,
)

EXPECTED_DISPOSITIONS = {
    "analytics-only": 21,
    "excluded": 32,
    "imported": 18,
    "rejected": 4,
    "staged": 9,
}
EXPECTED_CATALOG_ENTRIES = 126
EXPECTED_IDENTITIES = {
    "DOCUMENTS": ("fISN",),
    "ENTRIES": ("fBASE", "fTRANS", "fDBCR"),
    "MATERIALS": ("fMTID",),
    "MTHI": ("fBASE", "fTRANS", "fROWID", "fDBCR"),
    "MTINCOMELIST": ("fISN", "fROWID"),
    "MTMOVELIST": ("fISN", "fROWID"),
    "PARTIES": ("fPARTYBASE", "fPARTYROW"),
    "PARTNERS": ("fPARTID",),
    "QNTUNIT": ("fCODE",),
    "RECEIVEDSERVICELIST": ("fISN", "fROWNUM"),
    "RECEIVEDTAXINVOICELIST": ("fISN", "fROWNUM"),
}
FULL_SNAPSHOT_CHILDREN = {
    "ENTRIES",
    "MTHI",
    "MTINCOMELIST",
    "MTMOVELIST",
    "PARTIES",
    "RECEIVEDSERVICELIST",
    "RECEIVEDTAXINVOICELIST",
}
MCP_TOOLS = {
    "a1.armsoft.reconcile",
    "a1.armsoft.supplier_balances",
    "a1.armsoft.sync_now",
    "a1.armsoft.sync_status",
    "a1.armsoft.trace_document",
    "a1.armsoft.trace_supplier",
    "a1.armsoft.unmapped_records",
}
FORBIDDEN_MODELS = {
    "a1.armsoft.import.batch",
    "a1.armsoft.import.line.raw",
    "a1.finance.ledger.line",
    "account.move",
    "account.payment",
    "account.bank.statement",
    "account.asset",
    "stock.quant",
    "stock.valuation.layer",
}
EXPECTED_VALUE_FREE_MATRIX_RECEIPT_SHA256 = "a9ff02a192962a2d21284a611a2750a95d106eb1e0993d00e2add0c7f9d4818e"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _po_value(block: str, field: str) -> str | None:
    lines = block.splitlines()
    for index, line in enumerate(lines):
        prefix = f"{field} "
        if not line.startswith(prefix):
            continue
        chunks = [line[len(prefix) :]]
        for continuation in lines[index + 1 :]:
            if not continuation.startswith('"'):
                break
            chunks.append(continuation)
        try:
            return "".join(ast.literal_eval(chunk) for chunk in chunks)
        except (SyntaxError, ValueError):
            return None
    return None


def _active_catalog_entries(catalog: str) -> dict[str, tuple[str, bool]]:
    entries: dict[str, tuple[str, bool]] = {}
    for block in re.split(r"\n\s*\n", catalog):
        if "msgid " not in block or "#~" in block:
            continue
        msgid = _po_value(block, "msgid")
        if not msgid:
            continue
        msgstr = _po_value(block, "msgstr")
        entries[msgid] = (msgstr or "", "#:" in block)
    return entries


def _validate_linux_development_status(
    value: Any,
    *,
    lock_sha256: str,
    connector_root: Path = CONNECTOR,
) -> list[str]:
    if not isinstance(value, dict):
        return ["Armsoft Linux development evidence is not an object"]
    expected_keys = {
        "connector_tree_sha256",
        "customer_native_linux_evidence_present",
        "driver",
        "generic_value_free_matrix_evidence_present",
        "lock",
        "lock_sha256",
        "matrix",
        "matrix_receipt_sha256",
        "microsoft_odbc_driver_certified",
        "private_data_emitted",
        "production_customer_certified",
        "source_connection_attempted",
        "status",
    }
    if set(value) != expected_keys:
        return ["Armsoft Linux development evidence fields are invalid"]
    try:
        current_tree_sha256 = connector_tree_sha256(connector_root)
    except Exception as exc:
        return [f"Armsoft Linux connector tree cannot be bound: {exc}"]
    if value != {
        "lock": "packaging/armsoft_linux_cert/lock.json",
        "matrix": ["linux/amd64", "linux/arm64"],
        "driver": "FreeTDS",
        "status": "pass_value_free_native_linux_matrix",
        "lock_sha256": lock_sha256,
        "connector_tree_sha256": current_tree_sha256,
        "matrix_receipt_sha256": EXPECTED_VALUE_FREE_MATRIX_RECEIPT_SHA256,
        "generic_value_free_matrix_evidence_present": True,
        "source_connection_attempted": False,
        "private_data_emitted": False,
        "customer_native_linux_evidence_present": False,
        "production_customer_certified": False,
        "microsoft_odbc_driver_certified": False,
    }:
        return ["Armsoft Linux development evidence is stale or overclaims certification"]
    return []


def validate() -> list[str]:
    problems: list[str] = []
    linux_development_status: Any = None
    hybrid_trace_contract: HybridTraceProjectionContract | None = None
    try:
        contract = MirrorContract.load()
    except Exception as exc:
        return [f"contract lock is invalid: {exc}"]
    dispositions = Counter(table.disposition for table in contract.tables.values())
    if len(contract.tables) != 84 or dict(dispositions) != EXPECTED_DISPOSITIONS:
        problems.append("source-table inventory disposition counts drifted")
    for table, identity in EXPECTED_IDENTITIES.items():
        if contract.table(table).identity != identity:
            problems.append(f"exact source identity drifted: {table}")
    for table in FULL_SNAPSHOT_CHILDREN:
        if contract.table(table).change_strategy != "full-snapshot":
            problems.append(f"unversioned child table is not correction-safe: {table}")
    for table in contract.tables.values():
        if not table.reason.strip():
            problems.append(f"source-table disposition has no reason: {table.name}")
        if any(field in {"fSUMM", "fSUMMA", "fTOTALSUM", "fPRICE"} for field in table.identity):
            problems.append(f"amount-only identity is present: {table.name}")

    try:
        development_lock = yaml.safe_load(_read(ROOT / "release/armsoft_mirror_development.yml"))
    except (OSError, yaml.YAMLError) as exc:
        problems.append(f"development release lock is invalid: {exc}")
    else:
        boundary = development_lock.get("release_boundary", {})
        connector = development_lock.get("connector", {})
        linux_development_status = connector.get("linux_certification")
        service = development_lock.get("service", {})
        addon = development_lock.get("addon", {})
        activation = development_lock.get("activation_gates", {})
        online_activation = development_lock.get("online_activation_gates", {})
        hybrid_publication_activation = development_lock.get("hybrid_trace_publication_gates", {})
        if boundary != {
            "base_tag": "v1.0.0",
            "base_graph_changed": False,
            "included_in_base_images": False,
            "production_approved": False,
            "promotion_requires_separate_signed_tuple": True,
        }:
            problems.append("development lock weakens the signed v1.0.0 boundary")
        if (
            connector.get("version") != "0.11.0"
            or connector.get("contract_sha256") != contract.digest
            or connector.get("imported_tables") != 18
            or connector.get("known_table_dispositions") != 84
            or connector.get("armsoft_writes") is not False
            or connector.get("native_odoo_accounting_writes") is not False
            or connector.get("nearest_version_fallback") is not False
            or connector.get("production_select_scope") != "imported_tables_only"
            or connector.get("nonimported_inventory") != "metadata_row_counts_only"
            or connector.get("principal_provisioning") != "contract_bound_dba_reviewed_no_credentials"
            or connector.get("principal_certification") != "value_free_live_runtime_probe"
            or connector.get("database_role_memberships_permitted") is not False
            or connector.get("customer_principal_proof_present") is not False
            or connector.get("source_mode_selection")
            != {
                "schema_version": 2,
                "registry": "data/governance/armsoft_source_modes_v1.json",
                "secret_free_profile_binding": "sha256",
                "legacy_sql_compatibility": True,
                "mirror_worker_supported_modes": ["database_mirror"],
                "unsupported_modes_visible_with_reason": True,
                "automatic_mode_switch": False,
                "mode_change_requires_new_profile": True,
                "mode_change_requires_full_reconciliation": True,
                "exact_profile_admission_required_for_new_profiles": True,
                "profile_admission_policy": "connectors/a1_armsoft_mirror/profile_admission_policy.json",
                "profile_admission_policy_sha256": "db8a251f072bce03b0af41b28012fb1a39ece416053dd4f6d492ad4133130979",
                "rolling_recent_version_window_years": 2,
                "legacy_online_and_hybrid_admission": False,
                "profile_admission_enables_production": False,
                "admission_binding_required_for_signed_activation": True,
                "legacy_v1_signed_activation": False,
                "activation_binding_status": "implemented_fail_closed",
            }
            or connector.get("activation_runtime")
            != {
                "signature_algorithm": "Ed25519",
                "package": "cryptography",
                "version": "49.0.0",
                "license": "Apache-2.0-or-BSD-3-Clause",
            }
        ):
            problems.append("connector development lock identity is invalid")
        hybrid_contract = None
        try:
            online_contract = AccountantApiContract.load()
        except Exception as exc:
            problems.append(f"online API contract lock is invalid: {exc}")
        else:
            try:
                online_mapping = OnlineMirrorMappingContract.load(
                    online_contract=online_contract,
                    mirror_contract=contract,
                )
            except Exception as exc:
                problems.append(f"online mapping contract lock is invalid: {exc}")
                online_mapping = None
            try:
                document_contract = AccountantDocumentDetailContract.load()
            except Exception as exc:
                problems.append(f"online document-detail contract lock is invalid: {exc}")
                document_contract = None
            try:
                hybrid_contract = (
                    HybridReconciliationContract.load(
                        online_contract=online_contract,
                        document_contract=document_contract,
                        mirror_contract=contract,
                    )
                    if document_contract is not None
                    else None
                )
            except Exception as exc:
                problems.append(f"online hybrid reconciliation contract lock is invalid: {exc}")
                hybrid_contract = None
            try:
                hybrid_trace_contract = (
                    HybridTraceProjectionContract.load(
                        hybrid_contract=hybrid_contract,
                        mapping_contract=online_mapping,
                        mirror_contract=contract,
                    )
                    if hybrid_contract is not None and online_mapping is not None
                    else None
                )
            except Exception as exc:
                problems.append(f"online hybrid trace projection contract lock is invalid: {exc}")
                hybrid_trace_contract = None
            try:
                hybrid_publication_contract = (
                    HybridTracePublicationContract.load(candidate_contract=hybrid_trace_contract)
                    if hybrid_trace_contract is not None
                    else None
                )
            except Exception as exc:
                problems.append(f"online hybrid trace publication contract lock is invalid: {exc}")
                hybrid_publication_contract = None
            if connector.get("online_api_candidate") != {
                "contract": "connectors/a1_armsoft_mirror/online_contract_lock.json",
                "contract_sha256": online_contract.digest,
                "official_openapi_sha256": online_contract.openapi_sha256,
                "read_dataset_count": 13,
                "runtime": "a1_armsoft_mirror.AccountantApiClient",
                "immutable_raw_pages": True,
                "minimized_application_rows": True,
                "atomic_signed_inbox_present": True,
                "inbox_schema_version": "1.0",
                "inbox_signature_algorithm": "Ed25519",
                "inbox_publication_atomic": True,
                "inbox_model_independent": True,
                "inbox_projection_created": False,
                "online_mapping_contract": "connectors/a1_armsoft_mirror/online_mapping_lock.json",
                "online_mapping_contract_sha256": (online_mapping.digest if online_mapping is not None else None),
                "verified_staging_runtime": "a1_armsoft_mirror.VerifiedApiInboxStager",
                "verified_raw_reconstruction": True,
                "source_neutral_staging_present": True,
                "staged_dataset_count": 5,
                "analytics_only_dataset_count": 4,
                "quarantined_dataset_count": 4,
                "online_target_table_inventory_count": 18,
                "cross_dataset_reference_controls": True,
                "application_staging_runtime": "a1_armsoft_mirror.OnlineApplicationRepository",
                "application_staging_schema_version": 1,
                "application_staging_append_only": True,
                "application_staging_idempotent": True,
                "application_staging_complete_dataset_inventory": True,
                "application_staging_complete_target_inventory": True,
                "application_staging_queue_runtime": "a1_armsoft_mirror.OnlineApplicationQueueRepository",
                "application_staging_queue_schema_version": 1,
                "application_staging_pipeline_runtime": "a1_armsoft_mirror.OnlineApplicationPipelineRunner",
                "application_staging_scheduler_wired": True,
                "application_staging_exact_acquisition_request_binding": True,
                "application_staging_signed_inbox_reverification": True,
                "application_staging_idempotent_crash_recovery": True,
                "application_staging_worker_network_disabled": True,
                "application_staging_worker_secret_free": True,
                "application_staging_financial_reconciliation_eligible": False,
                "application_staging_publication_eligible": False,
                "document_detail_contract": "connectors/a1_armsoft_mirror/online_document_detail_lock.json",
                "document_detail_contract_sha256": (
                    document_contract.digest if document_contract is not None else None
                ),
                "document_detail_operation_count": 8,
                "document_detail_exact_line_operation_count": 6,
                "document_detail_quarantined_operation_count": 1,
                "document_detail_header_only_operation_count": 1,
                "document_detail_runtime": "a1_armsoft_mirror.AccountantDocumentDetailClient",
                "document_detail_verified_stager": "a1_armsoft_mirror.VerifiedDocumentDetailStager",
                "document_detail_signed_raw_evidence": True,
                "document_type_mapping_customer_profile_bound": True,
                "document_detail_mirror_projection_present": False,
                "document_detail_journal_linkage_certified": False,
                "hybrid_reconciliation_contract": (
                    "connectors/a1_armsoft_mirror/online_hybrid_reconciliation_lock.json"
                ),
                "hybrid_reconciliation_contract_sha256": (
                    hybrid_contract.digest if hybrid_contract is not None else None
                ),
                "exact_hybrid_route_count": 3,
                "profile_certifiable_hybrid_route_count": 2,
                "hybrid_route_authority_runtime": "a1_armsoft_mirror.HybridRouteAuthority",
                "hybrid_route_authority_owner_only": True,
                "hybrid_route_authority_publication_eligible": False,
                "exact_hybrid_document_linkage_candidate_present": True,
                "exact_hybrid_transaction_multiset_control_present": True,
                "hybrid_trace_projection_contract": (
                    "connectors/a1_armsoft_mirror/hybrid_trace_projection_lock.json"
                ),
                "hybrid_trace_projection_contract_sha256": (
                    hybrid_trace_contract.digest if hybrid_trace_contract is not None else None
                ),
                "hybrid_trace_projection_runtime": "a1_armsoft_mirror.build_hybrid_trace_projection",
                "hybrid_trace_repository_runtime": "a1_armsoft_mirror.HybridTraceProjectionRepository",
                "hybrid_trace_publication_contract": (
                    "connectors/a1_armsoft_mirror/hybrid_trace_publication_lock.json"
                ),
                "hybrid_trace_publication_contract_sha256": (
                    hybrid_publication_contract.digest if hybrid_publication_contract is not None else None
                ),
                "hybrid_trace_publication_runtime": "a1_armsoft_mirror.HybridTracePublicationRepository",
                "hybrid_trace_publication_activation_runtime": (
                    "a1_armsoft_mirror.load_hybrid_publication_activation"
                ),
                "hybrid_trace_signed_activation_supported": True,
                "hybrid_trace_customer_activation_receipt_present": False,
                "hybrid_trace_candidate_cursor_present": True,
                "hybrid_trace_production_cursor_present": False,
                "hybrid_trace_production_cursor_repository_present": True,
                "hybrid_trace_complete_document_dispositions_required": True,
                "hybrid_trace_customer_policy_required": True,
                "hybrid_trace_application_cycle_integrity_required": True,
                "hybrid_trace_latest_sql_publication_required": True,
                "hybrid_trace_sql_reconciliation_required": True,
                "hybrid_trace_financial_source": "authoritative_sql_mirror",
                "hybrid_trace_online_projection": "trace_only",
                "hybrid_trace_mcp_diagnostics_present": True,
                "hybrid_trace_production_publication_eligible": False,
                "financial_reconciliation_present": False,
                "orchestration_runtime": "a1_armsoft_mirror.OnlineSyncRunner",
                "acquisition_state_repository_present": True,
                "acquisition_cursor_advances_after_signed_inbox_only": True,
                "acquisition_overlap_and_periodic_full_refresh": True,
                "bounded_retry_and_lease_fencing": True,
                "scheduler_present": True,
                "scheduler_runtime": "a1_armsoft_mirror.enqueue_daily_online_pipeline_from_env",
                "scheduler_enabled_by_default": False,
                "scheduler_activation_marker_required": True,
                "scheduler_signed_activation_required": True,
                "scheduler_activation_runtime": "a1_armsoft_mirror.online_activation",
                "scheduler_activation_receipt_scope": "signed_inbox_acquisition_and_nonpublishing_application_staging",
                "scheduler_activation_cli": "scripts/armsoft_online_activation.py",
                "scheduler_activation_binds_inbox_public_key": True,
                "scheduler_activation_verifies_immutable_inbox": True,
                "packaged_execstartpre_validation": True,
                "scheduler_acquisition_and_nonpublishing_staging_only": True,
                "scheduler_secret_free_enqueue": True,
                "scheduler_worker_secret_isolated": True,
                "production_cursor_repository_present": True,
                "candidate_trace_repository_present": True,
                "publication_eligible": False,
                "live_customer_tested": False,
                "cursor_repository_present": True,
                "mirror_projection_present": False,
                "production_readiness_report_present": True,
                "production_activation_supported": True,
            }:
                problems.append("Armsoft online API development lock identity is invalid")
        if connector.get("hybrid_candidate") != {
            "runtime": "a1_armsoft_mirror.reconcile_hybrid_document",
            "transaction_control_runtime": "a1_armsoft_mirror.reconcile_hybrid_transaction_controls",
            "contract": "connectors/a1_armsoft_mirror/online_hybrid_reconciliation_lock.json",
            "contract_sha256": hybrid_contract.digest if hybrid_contract is not None else None,
            "trace_projection_contract": "connectors/a1_armsoft_mirror/hybrid_trace_projection_lock.json",
            "trace_projection_contract_sha256": (
                hybrid_trace_contract.digest if hybrid_trace_contract is not None else None
            ),
            "trace_projection_runtime": "a1_armsoft_mirror.build_hybrid_trace_projection",
            "trace_repository_runtime": "a1_armsoft_mirror.HybridTraceProjectionRepository",
            "production_trace_contract": "connectors/a1_armsoft_mirror/hybrid_trace_publication_lock.json",
            "production_trace_contract_sha256": (
                hybrid_publication_contract.digest if hybrid_publication_contract is not None else None
            ),
            "production_trace_repository_runtime": "a1_armsoft_mirror.HybridTracePublicationRepository",
            "production_trace_activation_runtime": "a1_armsoft_mirror.load_hybrid_publication_activation",
            "production_trace_signed_activation_supported": True,
            "production_trace_activation_receipt_present": False,
            "production_trace_cursor_repository_present": True,
            "production_trace_cursor_present": False,
            "customer_coverage_policy_runtime": "a1_armsoft_mirror.HybridTraceCoveragePolicy",
            "customer_coverage_policy_example": (
                "packaging/systemd/a1-suite-armsoft-hybrid-trace-policy.example.json"
            ),
            "customer_coverage_policy_cli": "scripts/armsoft_hybrid_trace_policy.py",
            "sql_journal_identity_authoritative": True,
            "api_transaction_identity_claim": "control_multiset_only",
            "exact_document_isn_required": True,
            "exact_line_identity_required": True,
            "supported_exact_line_routes": ["invoice", "materials_movement", "storage_input_order"],
            "profile_certifiable_line_routes": ["retail_sale", "transfer_invoice"],
            "profile_certifiable_route_authority_required": True,
            "route_authority_exact_source_version_build_required": True,
            "route_authority_profile_admission_receipt_required": True,
            "route_authority_sql_schema_evidence_required": True,
            "unsupported_routes_quarantined": True,
            "source_lineage_required": True,
            "candidate_projection_only": True,
            "candidate_cursor_only": True,
            "backdated_document_corrections_visible_without_cursor_regression": True,
            "every_document_type_disposition_required": True,
            "journal_only_disposition_requires_customer_evidence": True,
            "duplicate_financial_projection_permitted": False,
            "exact_control_keys": True,
            "row_coalescing": False,
            "automatic_failover": False,
            "native_odoo_accounting_writes": False,
            "publication_eligible": False,
        }:
            problems.append("Armsoft hybrid development lock identity is invalid")
        if (
            service.get("transport") != "stdio"
            or service.get("odoo_gateway") != "unix_domain_socket_only"
            or service.get("network_exposed") is not False
            or service.get("raw_payload_tools") is not False
            or service.get("model_access") is not False
            or service.get("bulk_mcp_sync") is not False
            or service.get("hybrid_trace_status_source") != "optional_owner_only_sqlite"
        ):
            problems.append("Armsoft MCP development boundary is invalid")
        if (
            addon.get("version") != "19.0.0.1.0"
            or addon.get("auto_install") is not False
            or addon.get("translation_entries_per_locale") != EXPECTED_CATALOG_ENTRIES
            or addon.get("translation_review") != "pending_h2"
            or addon.get("translation_automated_qa") != "pass_automated_not_human"
            or addon.get("h2_packet") != "data/review/armsoft_trace_h2_manifest.json"
        ):
            problems.append("Armsoft trace addon development lock is invalid")
        h2_path = ROOT / str(addon.get("h2_packet", ""))
        try:
            h2_raw = h2_path.read_bytes()
            h2_manifest = json.loads(h2_raw.decode("utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            problems.append(f"Armsoft trace H2 packet cannot be loaded: {exc}")
        else:
            if (
                addon.get("h2_packet_sha256") != hashlib.sha256(h2_raw).hexdigest()
                or addon.get("h2_catalog_set_sha256") != h2_manifest.get("catalog_set_sha256")
                or addon.get("h2_item_set_sha256") != h2_manifest.get("item_set_sha256")
                or h2_manifest.get("status") != "PENDING_H2"
                or h2_manifest.get("release_effect") != "HOLD"
                or h2_manifest.get("item_count") != EXPECTED_CATALOG_ENTRIES * 2
                or h2_manifest.get("language_counts")
                != {"hy": EXPECTED_CATALOG_ENTRIES, "ru": EXPECTED_CATALOG_ENTRIES}
            ):
                problems.append("Armsoft trace H2 packet identity is invalid")
        expected_activation = {
            "exact_customer_product_version_schema_profile": "required",
            "approved_source_rights": "required",
            "production_h5": "required",
            "read_only_principal_proof": "required",
            "first_full_reconciliation": "required",
            "native_linux_runtime": "required",
            "signed_connector_tuple": "required",
            "armenian_russian_h2": "required",
            "profile_admission_request_and_receipt": "required",
            "source_selection_schema": 2,
            "scheduler_control": "ed25519_profile_evidence_baseline_receipt",
            "activation_receipt_schema": 3,
            "evidence_validation": "semantic_profile_bound_exact_schema",
            "connector_tuple_signature": "ed25519_trusted_release_key",
            "generic_linux_matrix_accepted_for_production": False,
            "initial_reconciliation_control": "one_time_prepublication_all_evidence_required",
            "boolean_only_activation_permitted": False,
            "all_currently_satisfied": False,
        }
        if activation != expected_activation:
            problems.append("Armsoft activation gate contract is invalid")
        expected_online_activation = {
            "receipt_scope": "signed_inbox_acquisition_and_nonpublishing_application_staging",
            "signature_algorithm": "Ed25519",
            "exact_customer_product_edition_version_build": "required",
            "licensed_online_interface": "required",
            "read_only_principal": "required",
            "production_h5": "required",
            "owner_only_secret_store": "required",
            "full_signed_inbox_baseline": "required",
            "native_linux_runtime": "required",
            "owner_activation": "required",
            "profile_admission_request_and_receipt": "required",
            "source_selection_schema": 2,
            "activation_receipt_schema": 2,
            "hybrid_independent_control": "required_for_hybrid",
            "exact_mapping_for_production": "unresolved",
            "source_to_a1_reconciliation_for_production": "unresolved",
            "production_cursor": "absent",
            "normalized_mirror_projection": "absent",
            "native_odoo_accounting_writes": False,
            "production_publication_enabled": False,
        }
        if online_activation != expected_online_activation:
            problems.append("Armsoft online activation gate contract is invalid")
        expected_hybrid_publication_activation = {
            "receipt_scope": "publish_reconciled_hybrid_trace_only",
            "signature_algorithm": "Ed25519",
            "activation_receipt_schema": 1,
            "exact_candidate_binding": "required",
            "exact_a1_release_binding": "required",
            "sql_activation_receipt": "required",
            "online_activation_receipt": "required",
            "customer_policy": "required",
            "dual_source_reconciliation": "required",
            "recovery_and_rollback": "required",
            "owner_activation": "required",
            "candidate_must_be_current_for_window": True,
            "production_cursor_repository": "implemented_append_only_transactional",
            "backdated_cursor_regression_permitted": False,
            "financial_source": "authoritative_sql_mirror",
            "online_projection": "trace_only",
            "source_writes": False,
            "native_odoo_accounting_writes": False,
            "customer_activation_receipt_present": False,
            "production_publication_enabled": False,
        }
        if hybrid_publication_activation != expected_hybrid_publication_activation:
            problems.append("Armsoft hybrid publication activation gate contract is invalid")

    try:
        manifest = ast.literal_eval(_read(ADDON / "__manifest__.py"))
    except (OSError, SyntaxError, ValueError) as exc:
        problems.append(f"Armsoft trace manifest is invalid: {exc}")
    else:
        if (
            manifest.get("version") != "19.0.0.1.0"
            or manifest.get("license") != "LGPL-3"
            or manifest.get("installable") is not True
            or manifest.get("application") is not True
            or manifest.get("auto_install") is not False
        ):
            problems.append("Armsoft trace manifest boundary is invalid")

    server_source = _read(SERVICE / "a1_armsoft_mcp/server.py")
    observed_tools = set(re.findall(r'@server\.tool\(name="([^"]+)"', server_source))
    if observed_tools != MCP_TOOLS:
        problems.append("owner MCP tool allowlist drifted")
    gateway_source = _read(SERVICE / "a1_armsoft_mcp/gateway.py")
    if 'if __name__ == "__main__":' not in gateway_source:
        problems.append("Unix gateway has no executable module guard")
    for control in ("authorize_odoo_actor", 'outcome="denied"', "0o027"):
        if control not in gateway_source:
            problems.append(f"Unix gateway owner/audit boundary is missing: {control}")
    engine_source = _read(CONNECTOR / "a1_armsoft_mirror/engine.py")
    repository_source_text = _read(CONNECTOR / "a1_armsoft_mirror/repository.py")
    worker_source = _read(CONNECTOR / "a1_armsoft_mirror/worker.py")
    reconciliation_source = _read(CONNECTOR / "a1_armsoft_mirror/reconciliation.py")
    hybrid_trace_source = _read(CONNECTOR / "a1_armsoft_mirror/hybrid_trace_projection.py")
    hybrid_publication_source = _read(CONNECTOR / "a1_armsoft_mirror/hybrid_trace_publication.py")
    for control in ("SOURCE_CURSOR_REGRESSION", "ROWVERSION_AFTER_CURSOR"):
        if control not in engine_source:
            problems.append(f"Armsoft incremental cursor control is missing: {control}")
    for control in (
        "normalized_cardinality:",
        "amount_only_link_usage",
        "normalized_lineage_completeness",
        "invoice_line_controls_by_identity",
        "invoice_totals_by_document",
        "product_line_totals_by_document_item",
    ):
        if control not in reconciliation_source:
            problems.append(f"Armsoft normalized reconciliation control is missing: {control}")
    for control in (
        "renew_sync_request_lease",
        "request_attempt",
        "publication lease expired before commit",
    ):
        if control not in repository_source_text:
            problems.append(f"Armsoft worker lease fence is missing: {control}")
    for control in (
        "published_source_binding",
        "cursor_token_sha256",
        "latest_reconciliation",
    ):
        if control not in repository_source_text:
            problems.append(f"Armsoft source status/binding control is missing: {control}")
    for control in (
        "_validate_published_source_binding",
        "different published source tuple",
    ):
        if control not in engine_source:
            problems.append(f"Armsoft published-source binding fence is missing: {control}")
    for control in ("_SyncLeaseHeartbeat", "WORKER_HEARTBEAT_SECONDS", "SYNC_LEASE_LOST"):
        if control not in worker_source:
            problems.append(f"Armsoft worker heartbeat control is missing: {control}")
    for control in (
        "authoritative_sql_mirror",
        "trace_only",
        "HybridTraceCoveragePolicy",
        "HybridTraceProjectionRepository",
        "complete_transaction_window_required",
        "every_document_type_disposition_required",
        "journal_only_types_require_customer_evidence",
        "PRAGMA journal_mode=DELETE",
        "production_publication_eligible is False",
        "production_cursor_advanced is False",
        "amount_only_link_used is False",
        "ORDER BY c.created_at DESC",
    ):
        if control not in hybrid_trace_source:
            problems.append(f"Armsoft hybrid trace safety control is missing: {control}")
    for control in (
        "APPROVED_FOR_HYBRID_TRACE_PUBLICATION",
        "HybridTracePublicationRepository",
        "candidate_must_be_current_for_window",
        "published_trace_only",
        "production_cursor_transactional",
        "source_write_capability",
        "cursor_advanced",
        "BEGIN IMMEDIATE",
    ):
        if control not in hybrid_publication_source:
            problems.append(f"Armsoft hybrid publication safety control is missing: {control}")
    mcp_policy_source = _read(SERVICE / "a1_armsoft_mcp/policy.py")
    mcp_service_source = _read(SERVICE / "a1_armsoft_mcp/service.py")
    environment_example = _read(ROOT / "packaging/systemd/a1-suite-armsoft-mirror.env.example")
    for control in (
        "A1_ARMSOFT_HYBRID_TRACE_DB",
        "A1_ARMSOFT_HYBRID_PUBLICATION_DB",
        "hybrid_trace_database",
        "hybrid_publication_database",
    ):
        if control not in mcp_policy_source + environment_example:
            problems.append(f"Armsoft hybrid trace MCP configuration is missing: {control}")
    for control in (
        "hybrid_trace_projection",
        "hybrid_trace_publication",
        "trace_document",
        "unmapped_records",
    ):
        if control not in mcp_service_source:
            problems.append(f"Armsoft hybrid trace MCP diagnostic is missing: {control}")
    hybrid_trace_policy_cli = _read(ROOT / "scripts/armsoft_hybrid_trace_policy.py")
    for control in (
        "PASS_NONPUBLISHING_HYBRID_TRACE_POLICY",
        "HybridTraceCoveragePolicy.load",
        '"production_publication_eligible": False',
        '"production_cursor_advanced": False',
    ):
        if control not in hybrid_trace_policy_cli:
            problems.append(f"Armsoft hybrid trace policy CLI control is missing: {control}")
    try:
        policy_example = json.loads(
            _read(ROOT / "packaging/systemd/a1-suite-armsoft-hybrid-trace-policy.example.json")
        )
    except (OSError, json.JSONDecodeError) as exc:
        problems.append(f"Armsoft hybrid trace policy example is invalid: {exc}")
    else:
        if (
            policy_example.get("projection_contract_sha256")
            != (hybrid_trace_contract.digest if hybrid_trace_contract is not None else None)
            or policy_example.get("controls", {}).get("financial_source") != "authoritative_sql_mirror"
            or policy_example.get("controls", {}).get("online_projection") != "trace_only"
            or policy_example.get("controls", {}).get("production_publication_permitted") is not False
            or policy_example.get("controls", {}).get("production_cursor_permitted") is not False
            or not policy_example.get("sql_source_product")
            or not policy_example.get("sql_source_version")
        ):
            problems.append("Armsoft hybrid trace policy example weakens or drifts from the contract")

    component_text = "\n".join(
        _read(path)
        for root in (CONNECTOR, SERVICE, ADDON)
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and "tests" not in path.parts
        and path.suffix not in {".pyc"}
    ).casefold()
    for model in FORBIDDEN_MODELS:
        if model in component_text:
            problems.append(f"forbidden native Odoo model appears in Armsoft component: {model}")
    for customer in ("armosphera", "spayka"):
        if customer in component_text:
            problems.append(f"customer-specific identity appears in universal component: {customer}")
    repository_source = _read(CONNECTOR / "a1_armsoft_mirror/repository.py").upper()
    for statement in (
        "UPDATE RAW_VERSIONS",
        "DELETE FROM RAW_VERSIONS",
        "UPDATE ENTITY_VERSIONS",
        "DELETE FROM ENTITY_VERSIONS",
    ):
        if statement in repository_source:
            problems.append(f"immutable evidence mutation exists: {statement}")
    source_boundary = _read(CONNECTOR / "a1_armsoft_mirror/source.py")
    for control in (
        "VIEW DEFINITION",
        "database role membership",
        "database-wide row access",
        "non-imported source table",
        "LEFT JOIN sys.partitions",
        "exact-imported-metadata-only-nonimported",
    ):
        if control not in source_boundary:
            problems.append(f"Armsoft SQL least-privilege inventory control is missing: {control}")
    principal_source = _read(CONNECTOR / "a1_armsoft_mirror/principal.py")
    for control in (
        "sys.database_role_members",
        "REVOKE SELECT, INSERT, UPDATE, DELETE, EXECUTE, ALTER, CONTROL, TAKE OWNERSHIP",
        "GRANT VIEW DEFINITION",
        "PASS_READ_ONLY_PRINCIPAL",
        "production_certified",
        "O_EXCL",
        "O_NOFOLLOW",
    ):
        if control not in principal_source:
            problems.append(f"Armsoft SQL principal control is missing: {control}")
    activation_source = _read(CONNECTOR / "a1_armsoft_mirror/activation.py")
    for control in (
        "Ed25519PublicKey",
        "APPROVED_FOR_SCHEDULED_SYNC",
        "ActivationEvidencePaths",
        "baseline_reconciliation_sha256",
        "signed_connector_tuple_sha256",
        "connector_release_public_key_sha256",
        "production_h5_sha256",
        "validate_profile_gate_receipt",
        "validate_native_linux_receipt",
        "validate_h2_receipt",
        "O_NOFOLLOW",
    ):
        if control not in activation_source:
            problems.append(f"Armsoft activation receipt control is missing: {control}")
    release_tuple_source = _read(CONNECTOR / "a1_armsoft_mirror/release_tuple.py")
    for control in (
        "APPROVED_CONNECTOR_RELEASE",
        "distribution_manifest_sha256",
        "h2_catalog_set_sha256",
        "odbc_driver_package_sha256",
        "odbc_driver_license_evidence_sha256",
        "Ed25519PublicKey",
        "production_release_approved",
    ):
        if control not in release_tuple_source:
            problems.append(f"Armsoft signed release-tuple control is missing: {control}")
    gate_evidence_source = _read(CONNECTOR / "a1_armsoft_mirror/gate_evidence.py")
    for control in (
        "APPROVED_READ_ONLY_SQL_EXTRACTION",
        "APPROVED_PRODUCTION_FINANCE_MIRROR",
        "PASS_CUSTOMER_NATIVE_LINUX",
        "PASS_H2_REVIEW",
        "production_customer_certified",
    ):
        if control not in gate_evidence_source:
            problems.append(f"Armsoft semantic gate-evidence control is missing: {control}")
    for control in (
        "load_activation_receipt",
        "ACTIVATION_RECEIPT_INVALID",
        "activation_receipt_sha256",
        "A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED",
        "INITIAL_RECONCILIATION_SCOPE_INVALID",
    ):
        if control not in worker_source:
            problems.append(f"Armsoft daily activation enforcement is missing: {control}")
    connector_requirements = _read(CONNECTOR / "requirements.lock")
    for dependency in ("cryptography==49.0.0", "pyodbc==5.3.0"):
        if dependency not in connector_requirements.splitlines():
            problems.append(f"Armsoft runtime dependency is not exactly pinned: {dependency}")
    certification_root = ROOT / "packaging/armsoft_linux_cert"
    try:
        linux_lock, _linux_lock_sha256 = load_linux_certification_lock(
            certification_root / "lock.json",
            certification_root / "lock.sha256",
        )
    except Exception as exc:
        problems.append(f"Armsoft Linux certification lock is invalid: {exc}")
    else:
        problems.extend(
            _validate_linux_development_status(
                linux_development_status,
                lock_sha256=_linux_lock_sha256,
            )
        )
        harness_paths = {
            "dockerfile_sha256": certification_root / "Dockerfile",
            "dockerignore_sha256": certification_root / "Dockerfile.dockerignore",
            "requirements_sha256": certification_root / "requirements.lock",
            "runner_sha256": ROOT / "scripts/run_armsoft_linux_certification.py",
        }
        for field, path in harness_paths.items():
            try:
                actual = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as exc:
                problems.append(f"Armsoft Linux certification harness is missing: {path.name}: {exc}")
                continue
            if linux_lock["harness"].get(field) != actual:
                problems.append(f"Armsoft Linux certification harness hash differs: {path.name}")
        dockerfile = _read(certification_root / "Dockerfile")
        for control in (
            "python:3.12.11-slim-bookworm@sha256:",
            '"tdsodbc=${TDSODBC_VERSION}"',
            '"unixodbc=${UNIXODBC_VERSION}"',
            "USER 10001:10001",
            "--require-hashes",
            "CERTIFICATION_LOCK_SHA256",
            "CONNECTOR_TREE_SHA256",
        ):
            if control not in dockerfile:
                problems.append(f"Armsoft Linux Dockerfile control is missing: {control}")
        if "microsoft" in dockerfile.casefold():
            problems.append("Armsoft Linux engineering image unexpectedly includes a Microsoft driver")

    group_source = _read(ADDON / "security/armsoft_trace_groups.xml")
    if "group_a1_armsoft_owner" not in group_source or "group_a1_suite_admin" in group_source:
        problems.append("Armsoft owner role is not explicit and isolated")
    catalog_identities: dict[str, set[str]] = {}
    scripts = {"hy": re.compile(r"[\u0531-\u0586]"), "ru": re.compile(r"[А-Яа-яЁё]")}
    for locale in ("hy", "ru"):
        try:
            catalog = _read(ADDON / f"i18n/{locale}.po")
        except (OSError, UnicodeError) as exc:
            problems.append(f"{locale} catalog cannot be parsed: {exc}")
            continue
        entries = _active_catalog_entries(catalog)
        catalog_identities[locale] = set(entries)
        if "#, fuzzy" in catalog or len(entries) != EXPECTED_CATALOG_ENTRIES:
            problems.append(f"{locale} catalog identity count drifted")
        if any(not translation or not has_occurrence for translation, has_occurrence in entries.values()):
            problems.append(f"{locale} catalog contains empty or unbound translations")
        if any(not scripts[locale].search(translation) for translation, _occurrence in entries.values()):
            problems.append(f"{locale} catalog contains source-identical or wrong-script UI")
    if catalog_identities.get("hy") != catalog_identities.get("ru"):
        problems.append("Armenian and Russian catalog identities differ")

    units = {
        "packaging/systemd/a1-suite-armsoft-worker.service": (
            "User=a1-armsoft",
            "IPAddressDeny=any",
            "NoNewPrivileges=true",
            "ProtectSystem=strict",
        ),
        "packaging/systemd/a1-suite-armsoft-daily.service": (
            "PrivateNetwork=true",
            "--enqueue-daily",
        ),
        "packaging/systemd/a1-suite-armsoft-gateway.service": (
            "PrivateNetwork=true",
            "RestrictAddressFamilies=AF_UNIX",
            "RuntimeDirectoryMode=0750",
            "ReadWritePaths=/var/lib/a1-suite-armsoft /run/a1-armsoft",
            "python3 -m a1_armsoft_mcp.gateway",
        ),
    }
    for relative, controls in units.items():
        try:
            source = _read(ROOT / relative)
        except OSError:
            problems.append(f"required deployment unit is missing: {relative}")
            continue
        for control in controls:
            if control not in source:
                problems.append(f"deployment unit lacks {control}: {relative}")
        if relative.endswith("gateway.service") and "ReadOnlyPaths=/var/lib/a1-suite-armsoft" in source:
            problems.append("Armsoft gateway cannot audit or enqueue against a read-only mirror")
    odoo_unit = _read(ROOT / "packaging/systemd/a1-odoo.service")
    if "SupplementaryGroups=a1suite" not in odoo_unit:
        problems.append("Odoo service cannot reach the owner-only Armsoft Unix gateway socket")
    environment_source = _read(ROOT / "packaging/systemd/a1-suite-armsoft-mirror.env.example")
    if "A1_ARMSOFT_ODOO_OWNER_USER_IDS=" not in environment_source:
        problems.append("Armsoft gateway has no explicit Odoo owner-user allowlist")
    if "A1_ARMSOFT_ODOO_PEER_UID=" not in environment_source:
        problems.append("Armsoft gateway has no kernel peer-UID binding")
    for variable in (
        "A1_ARMSOFT_ACTIVATION_RECEIPT=",
        "A1_ARMSOFT_ACTIVATION_PUBLIC_KEY=",
        "A1_ARMSOFT_SOURCE_RIGHTS_EVIDENCE=",
        "A1_ARMSOFT_PRODUCTION_H5_EVIDENCE=",
        "A1_ARMSOFT_PRINCIPAL_RECEIPT=",
        "A1_ARMSOFT_NATIVE_LINUX_EVIDENCE=",
        "A1_ARMSOFT_SIGNED_TUPLE_EVIDENCE=",
        "A1_ARMSOFT_RELEASE_PUBLIC_KEY=",
        "A1_ARMSOFT_H2_EVIDENCE=",
        "A1_ARMSOFT_PROFILE_ADMISSION_REQUEST=",
        "A1_ARMSOFT_PROFILE_ADMISSION_RECEIPT=",
        "A1_ARMSOFT_DISTRIBUTION_ROOT=",
        "A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED=",
    ):
        if variable not in environment_source:
            problems.append(f"Armsoft activation environment is missing: {variable}")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print("PASS: optional Armsoft source mirror contract, security, and release boundary are valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

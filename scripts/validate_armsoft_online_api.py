#!/usr/bin/env python3
"""Validate the non-publishing Accountant 9 REST and hybrid-control candidate."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR = ROOT / "connectors/a1_armsoft_mirror"
PROFILE_EXAMPLE = ROOT / "packaging/systemd/a1-suite-armsoft-online-profile.example.json"
DOCUMENT_PROFILE_EXAMPLE = ROOT / "packaging/systemd/a1-suite-armsoft-online-document-profile.example.json"
ROUTE_AUTHORITY_EXAMPLE = ROOT / "packaging/systemd/a1-suite-armsoft-hybrid-route-authority.example.json"
SCHEDULE_EXAMPLE = ROOT / "packaging/systemd/a1-suite-armsoft-online-schedule.example.json"
SELECTION_EXAMPLE = ROOT / "packaging/systemd/a1-suite-armsoft-online-source-selection.example.json"
ENQUEUE_SERVICE = ROOT / "packaging/systemd/a1-suite-armsoft-online-enqueue.service"
ENQUEUE_TIMER = ROOT / "packaging/systemd/a1-suite-armsoft-online-enqueue.timer"
WORKER_SERVICE = ROOT / "packaging/systemd/a1-suite-armsoft-online-worker.service"
WORKER_TIMER = ROOT / "packaging/systemd/a1-suite-armsoft-online-worker.timer"
APPLICATION_WORKER_SERVICE = ROOT / "packaging/systemd/a1-suite-armsoft-online-application-worker.service"
APPLICATION_WORKER_TIMER = ROOT / "packaging/systemd/a1-suite-armsoft-online-application-worker.timer"
ENVIRONMENT_EXAMPLE = ROOT / "packaging/systemd/a1-suite-armsoft-online.env.example"
RELEASE_LOCK = ROOT / "release/armsoft_mirror_development.yml"
INBOX_MODULE = CONNECTOR / "a1_armsoft_mirror/online_inbox.py"
SYNC_MODULE = CONNECTOR / "a1_armsoft_mirror/online_sync.py"
STAGING_MODULE = CONNECTOR / "a1_armsoft_mirror/online_staging.py"
DOCUMENT_DETAIL_MODULE = CONNECTOR / "a1_armsoft_mirror/online_document_detail.py"
HYBRID_RECONCILIATION_MODULE = CONNECTOR / "a1_armsoft_mirror/online_hybrid_reconciliation.py"
WORKER_MODULE = CONNECTOR / "a1_armsoft_mirror/online_worker.py"
APPLICATION_WORKER_MODULE = CONNECTOR / "a1_armsoft_mirror/online_application_worker.py"
ACTIVATION_MODULE = CONNECTOR / "a1_armsoft_mirror/online_activation.py"
ACTIVATION_SCRIPT = ROOT / "scripts/armsoft_online_activation.py"
ROUTE_AUTHORITY_SCRIPT = ROOT / "scripts/armsoft_hybrid_route_authority.py"
sys.path.insert(0, str(CONNECTOR))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantDocumentDetailClient,
    AccountantDocumentDetailContract,
    HybridReconciliationContract,
    HybridRouteAuthority,
    ImmutableApiInbox,
    MirrorContract,
    OnlineAcquisitionSchedule,
    OnlineActivationEvidencePaths,
    OnlineApplicationPipelineRunner,
    OnlineApplicationQueueRepository,
    OnlineMirrorMappingContract,
    OnlineSyncRunner,
    OnlineSyncStateRepository,
    VerifiedApiInboxStager,
    VerifiedDocumentDetailStager,
    enqueue_daily_online_from_env,
    enqueue_daily_online_pipeline_from_env,
    online_activation_readiness,
    reconcile_hybrid_document,
    reconcile_hybrid_transaction_controls,
)
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.online_inbox import CONTROL_VALUES, INBOX_SCHEMA_VERSION  # noqa: E402
from a1_armsoft_mirror.source_modes import HYBRID, ONLINE_API, source_mode_status  # noqa: E402


def validate() -> list[str]:
    problems: list[str] = []
    mirror_contract = None
    try:
        contract = AccountantApiContract.load()
    except ContractError as exc:
        return [str(exc)]
    if len(contract.operations) != 13:
        problems.append("Armsoft API contract must expose the exact 13 certified read datasets")
    for dataset, operation in contract.operations.items():
        if operation.method not in {"GET", "POST"}:
            problems.append(f"Armsoft API operation is not read-allowlisted: {dataset}")
        if any(fragment in operation.path.lower() for fragment in ("delete", "update", "create")):
            problems.append(f"Armsoft API operation path looks mutable: {dataset}")
        if set(operation.projection_fields) & contract.forbidden_projection_fields:
            problems.append(f"Armsoft API minimized projection includes denied personal fields: {dataset}")
    try:
        mirror_contract = MirrorContract.load()
        mapping = OnlineMirrorMappingContract.load(
            online_contract=contract,
            mirror_contract=mirror_contract,
        )
    except ContractError as exc:
        problems.append(str(exc))
        mapping = None
    if mapping is not None:
        dispositions = [item.disposition for item in mapping.datasets.values()]
        if (
            len(mapping.datasets) != 13
            or len(mapping.target_tables) != 18
            or dispositions.count("staged") != 5
            or dispositions.count("analytics-only") != 4
            or dispositions.count("requires-review") != 4
            or mapping.target_tables["ENTRIES"].disposition != "requires-review"
            or mapping.target_tables["QNTUNIT"].disposition != "excluded"
        ):
            problems.append("Armsoft online mapping coverage or fail-closed dispositions drifted")
    try:
        document_contract = AccountantDocumentDetailContract.load()
    except ContractError as exc:
        problems.append(str(exc))
        document_contract = None
    if document_contract is not None:
        document_dispositions = [operation.disposition for operation in document_contract.operations.values()]
        if (
            len(document_contract.operations) != 8
            or document_contract.base_online_contract_sha256 != contract.digest
            or document_contract.openapi_sha256 != contract.openapi_sha256
            or document_dispositions.count("exact-lines") != 6
            or document_dispositions.count("requires-review") != 1
            or document_dispositions.count("header-only") != 1
            or document_contract.operations["memorial_order"].line_identity_fields
            or document_contract.operations["payment_order"].line_collection is not None
            or document_contract.operations["storage_input_order"].line_identity_fields != ("rowId",)
        ):
            problems.append("Armsoft online document-detail contract or dispositions drifted")
    try:
        hybrid_contract = (
            HybridReconciliationContract.load(
                online_contract=contract,
                document_contract=document_contract,
                mirror_contract=mirror_contract,
            )
            if document_contract is not None and mirror_contract is not None
            else None
        )
    except ContractError as exc:
        problems.append(str(exc))
        hybrid_contract = None
    if hybrid_contract is not None:
        exact_routes = {
            route
            for route, binding in hybrid_contract.routes.items()
            if binding.disposition == "exact-hybrid-candidate"
        }
        profile_certifiable_routes = {
            route
            for route, binding in hybrid_contract.routes.items()
            if binding.disposition == "profile-certification-required"
        }
        if (
            exact_routes != {"invoice", "materials_movement", "storage_input_order"}
            or profile_certifiable_routes != {"retail_sale", "transfer_invoice"}
            or hybrid_contract.routes["invoice"].target_entity_type != "outbound_invoice_line"
            or hybrid_contract.routes["storage_input_order"].target_entity_type != "material_receipt"
            or hybrid_contract.routes["materials_movement"].target_entity_type != "material_movement"
            or tuple(hybrid_contract.transaction_control_fields)
            != (
                "isn",
                "date",
                "documentNumber",
                "type",
                "debitAccount",
                "creditAccount",
                "amount",
                "currencyAmount",
            )
        ):
            problems.append("Armsoft exact hybrid reconciliation contract drifted")
    try:
        example = json.loads(PROFILE_EXAMPLE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        problems.append(f"Armsoft API example profile cannot be loaded: {exc}")
        example = {}
    if (
        example.get("api_base_url") != contract.base_url
        or example.get("openapi_sha256") != contract.openapi_sha256
        or example.get("online_contract_sha256") != contract.digest
        or set(example.get("enabled_datasets", [])) != set(contract.operations)
        or example.get("approved_read_only") is not True
        or example.get("automatic_failover") is not False
        or example.get("source_writes") is not False
        or example.get("native_odoo_accounting_writes") is not False
        or example.get("network_exposed") is not False
    ):
        problems.append("Armsoft API example profile drifted from the contract or safety boundary")
    try:
        document_profile_example = json.loads(DOCUMENT_PROFILE_EXAMPLE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        problems.append(f"Armsoft document-detail example profile cannot be loaded: {exc}")
        document_profile_example = {}
    document_profile_keys = {
        "approved_read_only",
        "base_profile_sha256",
        "document_contract_sha256",
        "document_type_routes",
        "maximum_lines_per_document",
        "native_odoo_accounting_writes",
        "production_publication_permitted",
        "profile_generation",
        "profile_id",
        "schema_version",
        "source_writes",
    }
    if (
        set(document_profile_example) != document_profile_keys
        or document_profile_example.get("approved_read_only") is not True
        or document_profile_example.get("source_writes") is not False
        or document_profile_example.get("native_odoo_accounting_writes") is not False
        or document_profile_example.get("production_publication_permitted") is not False
        or document_profile_example.get("document_type_routes")
        != {"EXACT-ARMSOFT-DOCUMENT-TYPE-REQUIRED": "storage_input_order"}
    ):
        problems.append("Armsoft document-detail example profile safety boundary drifted")
    try:
        route_authority_example = json.loads(ROUTE_AUTHORITY_EXAMPLE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        problems.append(f"Armsoft hybrid route-authority example cannot be loaded: {exc}")
        route_authority_example = {}
    route_authority_keys = {
        "amount_only_links_permitted",
        "approved_read_only",
        "authority_generation",
        "authority_id",
        "base_profile_sha256",
        "document_profile_sha256",
        "hybrid_contract_sha256",
        "native_odoo_accounting_writes",
        "profile_admission_receipt_sha256",
        "profile_generation",
        "profile_id",
        "production_publication_permitted",
        "route_bindings",
        "schema_version",
        "source_build",
        "source_company_code",
        "source_edition",
        "source_product",
        "source_version",
        "source_writes",
        "sql_mirror_contract_sha256",
    }
    route_example = route_authority_example.get("route_bindings", {}).get("retail_sale", {})
    if (
        set(route_authority_example) != route_authority_keys
        or route_authority_example.get("schema_version") != 1
        or route_authority_example.get("amount_only_links_permitted") is not False
        or route_authority_example.get("approved_read_only") is not True
        or route_authority_example.get("native_odoo_accounting_writes") is not False
        or route_authority_example.get("production_publication_permitted") is not False
        or route_authority_example.get("source_writes") is not False
        or route_example.get("target_entity_type") != "outbound_invoice_line"
        or route_example.get("source_table") != "MTINVOICELIST"
        or "REQUIRED" not in str(route_example.get("evidence_sha256"))
    ):
        problems.append("Armsoft hybrid route-authority example safety boundary drifted")
    try:
        schedule_example = json.loads(SCHEDULE_EXAMPLE.read_text(encoding="utf-8"))
        selection_example = json.loads(SELECTION_EXAMPLE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        problems.append(f"Armsoft online scheduler example cannot be loaded: {exc}")
        schedule_example = {}
        selection_example = {}
    if (
        set(schedule_example.get("datasets", [])) != set(contract.operations)
        or schedule_example.get("timezone") != "Asia/Yerevan"
        or schedule_example.get("customer_online_acquisition_approved") is not True
        or schedule_example.get("enabled") is not True
        or schedule_example.get("publication_enabled") is not False
        or selection_example.get("mode") != "online_api"
        or selection_example.get("adapter_id") != "armsoft_accountant9_rest_v1"
        or selection_example.get("credential_reference") != "A1_ARMSOFT_API_KEY_SECRET"
        or selection_example.get("automatic_failover") is not False
        or selection_example.get("source_writes") is not False
        or selection_example.get("native_odoo_accounting_writes") is not False
    ):
        problems.append("Armsoft online scheduler or selection example drifted")
    try:
        development_lock = yaml.safe_load(RELEASE_LOCK.read_text(encoding="utf-8"))
        inbox = development_lock["connector"]["online_api_candidate"]
    except (OSError, UnicodeError, yaml.YAMLError, KeyError, TypeError) as exc:
        problems.append(f"Armsoft online inbox release lock cannot be loaded: {exc}")
        inbox = {}
    if (
        inbox.get("atomic_signed_inbox_present") is not True
        or inbox.get("inbox_schema_version") != INBOX_SCHEMA_VERSION
        or inbox.get("inbox_signature_algorithm") != "Ed25519"
        or inbox.get("inbox_publication_atomic") is not True
        or inbox.get("inbox_model_independent") is not True
        or inbox.get("inbox_projection_created") is not False
        or inbox.get("online_mapping_contract") != "connectors/a1_armsoft_mirror/online_mapping_lock.json"
        or mapping is None
        or inbox.get("online_mapping_contract_sha256") != mapping.digest
        or inbox.get("verified_staging_runtime") != "a1_armsoft_mirror.VerifiedApiInboxStager"
        or inbox.get("verified_raw_reconstruction") is not True
        or inbox.get("source_neutral_staging_present") is not True
        or inbox.get("staged_dataset_count") != 5
        or inbox.get("analytics_only_dataset_count") != 4
        or inbox.get("quarantined_dataset_count") != 4
        or inbox.get("online_target_table_inventory_count") != 18
        or inbox.get("cross_dataset_reference_controls") is not True
        or inbox.get("application_staging_queue_runtime") != "a1_armsoft_mirror.OnlineApplicationQueueRepository"
        or inbox.get("application_staging_queue_schema_version") != 1
        or inbox.get("application_staging_pipeline_runtime") != "a1_armsoft_mirror.OnlineApplicationPipelineRunner"
        or inbox.get("application_staging_scheduler_wired") is not True
        or inbox.get("application_staging_exact_acquisition_request_binding") is not True
        or inbox.get("application_staging_signed_inbox_reverification") is not True
        or inbox.get("application_staging_idempotent_crash_recovery") is not True
        or inbox.get("application_staging_worker_network_disabled") is not True
        or inbox.get("application_staging_worker_secret_free") is not True
        or document_contract is None
        or inbox.get("document_detail_contract") != "connectors/a1_armsoft_mirror/online_document_detail_lock.json"
        or inbox.get("document_detail_contract_sha256") != document_contract.digest
        or inbox.get("document_detail_operation_count") != 8
        or inbox.get("document_detail_exact_line_operation_count") != 6
        or inbox.get("document_detail_quarantined_operation_count") != 1
        or inbox.get("document_detail_header_only_operation_count") != 1
        or inbox.get("document_detail_runtime") != "a1_armsoft_mirror.AccountantDocumentDetailClient"
        or inbox.get("document_detail_verified_stager") != "a1_armsoft_mirror.VerifiedDocumentDetailStager"
        or inbox.get("document_detail_signed_raw_evidence") is not True
        or inbox.get("document_type_mapping_customer_profile_bound") is not True
        or inbox.get("document_detail_mirror_projection_present") is not False
        or inbox.get("document_detail_journal_linkage_certified") is not False
        or hybrid_contract is None
        or inbox.get("hybrid_reconciliation_contract")
        != "connectors/a1_armsoft_mirror/online_hybrid_reconciliation_lock.json"
        or inbox.get("hybrid_reconciliation_contract_sha256") != hybrid_contract.digest
        or inbox.get("exact_hybrid_route_count") != 3
        or inbox.get("profile_certifiable_hybrid_route_count") != 2
        or inbox.get("hybrid_route_authority_runtime") != "a1_armsoft_mirror.HybridRouteAuthority"
        or inbox.get("hybrid_route_authority_owner_only") is not True
        or inbox.get("hybrid_route_authority_publication_eligible") is not False
        or inbox.get("exact_hybrid_document_linkage_candidate_present") is not True
        or inbox.get("exact_hybrid_transaction_multiset_control_present") is not True
        or inbox.get("hybrid_trace_projection_runtime") != "a1_armsoft_mirror.build_hybrid_trace_projection"
        or inbox.get("hybrid_trace_repository_runtime")
        != "a1_armsoft_mirror.HybridTraceProjectionRepository"
        or inbox.get("hybrid_trace_publication_contract")
        != "connectors/a1_armsoft_mirror/hybrid_trace_publication_lock.json"
        or inbox.get("hybrid_trace_publication_runtime")
        != "a1_armsoft_mirror.HybridTracePublicationRepository"
        or inbox.get("hybrid_trace_publication_activation_runtime")
        != "a1_armsoft_mirror.load_hybrid_publication_activation"
        or inbox.get("hybrid_trace_signed_activation_supported") is not True
        or inbox.get("hybrid_trace_customer_activation_receipt_present") is not False
        or inbox.get("hybrid_trace_production_cursor_repository_present") is not True
        or inbox.get("hybrid_trace_production_cursor_present") is not False
        or inbox.get("financial_reconciliation_present") is not False
        or inbox.get("orchestration_runtime") != "a1_armsoft_mirror.OnlineSyncRunner"
        or inbox.get("acquisition_state_repository_present") is not True
        or inbox.get("acquisition_cursor_advances_after_signed_inbox_only") is not True
        or inbox.get("acquisition_overlap_and_periodic_full_refresh") is not True
        or inbox.get("bounded_retry_and_lease_fencing") is not True
        or inbox.get("scheduler_present") is not True
        or inbox.get("scheduler_runtime") != "a1_armsoft_mirror.enqueue_daily_online_pipeline_from_env"
        or inbox.get("scheduler_enabled_by_default") is not False
        or inbox.get("scheduler_activation_marker_required") is not True
        or inbox.get("scheduler_signed_activation_required") is not True
        or inbox.get("scheduler_activation_runtime") != "a1_armsoft_mirror.online_activation"
        or inbox.get("scheduler_activation_receipt_scope")
        != "signed_inbox_acquisition_and_nonpublishing_application_staging"
        or inbox.get("scheduler_activation_cli") != "scripts/armsoft_online_activation.py"
        or inbox.get("scheduler_activation_binds_inbox_public_key") is not True
        or inbox.get("scheduler_activation_verifies_immutable_inbox") is not True
        or inbox.get("packaged_execstartpre_validation") is not True
        or inbox.get("scheduler_acquisition_and_nonpublishing_staging_only") is not True
        or inbox.get("scheduler_secret_free_enqueue") is not True
        or inbox.get("scheduler_worker_secret_isolated") is not True
        or inbox.get("production_cursor_repository_present") is not True
        or inbox.get("cursor_repository_present") is not True
        or inbox.get("mirror_projection_present") is not False
        or inbox.get("production_readiness_report_present") is not True
        or inbox.get("production_activation_supported") is not True
        or inbox.get("publication_eligible") is not False
    ):
        problems.append("Armsoft online inbox release boundary drifted")
    if (
        CONTROL_VALUES.get("publication_eligible") is not False
        or CONTROL_VALUES.get("production_cursor_advanced") is not False
    ):
        problems.append("Armsoft online inbox can advance a production state")
    if ImmutableApiInbox.__module__ != "a1_armsoft_mirror.online_inbox":
        problems.append("Armsoft online inbox public runtime export drifted")
    if (
        OnlineSyncRunner.__module__ != "a1_armsoft_mirror.online_sync"
        or OnlineSyncStateRepository.__module__ != "a1_armsoft_mirror.online_sync"
    ):
        problems.append("Armsoft online sync public runtime export drifted")
    if VerifiedApiInboxStager.__module__ != "a1_armsoft_mirror.online_staging":
        problems.append("Armsoft online verified staging public runtime export drifted")
    if (
        OnlineApplicationPipelineRunner.__module__ != "a1_armsoft_mirror.online_application_worker"
        or OnlineApplicationQueueRepository.__module__ != "a1_armsoft_mirror.online_application_worker"
        or enqueue_daily_online_pipeline_from_env.__module__ != "a1_armsoft_mirror.online_application_worker"
    ):
        problems.append("Armsoft online application pipeline public runtime export drifted")
    if (
        AccountantDocumentDetailClient.__module__ != "a1_armsoft_mirror.online_document_detail"
        or VerifiedDocumentDetailStager.__module__ != "a1_armsoft_mirror.online_document_detail"
    ):
        problems.append("Armsoft online document-detail public runtime export drifted")
    if (
        reconcile_hybrid_document.__module__ != "a1_armsoft_mirror.online_hybrid_reconciliation"
        or reconcile_hybrid_transaction_controls.__module__ != "a1_armsoft_mirror.online_hybrid_reconciliation"
    ):
        problems.append("Armsoft online hybrid reconciliation public runtime export drifted")
    if HybridRouteAuthority.__module__ != "a1_armsoft_mirror.online_hybrid_reconciliation":
        problems.append("Armsoft hybrid route-authority public runtime export drifted")
    if (
        OnlineAcquisitionSchedule.__module__ != "a1_armsoft_mirror.online_worker"
        or enqueue_daily_online_from_env.__module__ != "a1_armsoft_mirror.online_worker"
    ):
        problems.append("Armsoft online scheduler public runtime export drifted")
    if (
        OnlineActivationEvidencePaths.__module__ != "a1_armsoft_mirror.online_activation"
        or online_activation_readiness.__module__ != "a1_armsoft_mirror.online_activation"
    ):
        problems.append("Armsoft online activation public runtime export drifted")
    for module_path in (
        INBOX_MODULE,
        STAGING_MODULE,
        DOCUMENT_DETAIL_MODULE,
        HYBRID_RECONCILIATION_MODULE,
        SYNC_MODULE,
        WORKER_MODULE,
        APPLICATION_WORKER_MODULE,
        ACTIVATION_MODULE,
    ):
        try:
            syntax = ast.parse(module_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SyntaxError) as exc:
            problems.append(f"Armsoft online source module cannot be inspected: {exc}")
            continue
        forbidden_imports = {"mcp", "odoo", "psycopg", "psycopg2", "pyodbc", "sqlalchemy", "torch", "transformers"}
        imported_roots: set[str] = set()
        for node in ast.walk(syntax):
            if isinstance(node, ast.Import):
                imported_roots.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_roots.add(node.module.split(".", 1)[0])
        if imported_roots & forbidden_imports:
            problems.append(
                "Armsoft online source path improperly depends on Odoo, source SQL, MCP, or a model runtime"
            )
    try:
        enqueue_service = ENQUEUE_SERVICE.read_text(encoding="utf-8")
        enqueue_timer = ENQUEUE_TIMER.read_text(encoding="utf-8")
        worker_service = WORKER_SERVICE.read_text(encoding="utf-8")
        worker_timer = WORKER_TIMER.read_text(encoding="utf-8")
        application_worker_service = APPLICATION_WORKER_SERVICE.read_text(encoding="utf-8")
        application_worker_timer = APPLICATION_WORKER_TIMER.read_text(encoding="utf-8")
        environment_example = ENVIRONMENT_EXAMPLE.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        problems.append(f"Armsoft online systemd runtime cannot be loaded: {exc}")
    else:
        marker = "ConditionPathExists=/etc/a1-suite/armsoft-online.enabled"
        signed_preflight = "ExecStartPre=/usr/bin/python3 scripts/armsoft_online_activation.py validate"
        signed_inbox_preflight = (
            "--inbox ${A1_ARMSOFT_ONLINE_INBOX} --inbox-public-key ${A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY}"
        )
        if (
            marker not in enqueue_service
            or signed_preflight not in enqueue_service
            or signed_inbox_preflight not in enqueue_service
            or "A1_ARMSOFT_ONLINE_ACTIVATION_RECEIPT" not in enqueue_service
            or "--online-enqueue-daily" not in enqueue_service
            or "PrivateNetwork=true" not in enqueue_service
            or "RestrictAddressFamilies=AF_UNIX" not in enqueue_service
            or "--online-worker-once" in enqueue_service
        ):
            problems.append("Armsoft online enqueue service is not secret-free and network-isolated")
        if (
            marker not in worker_service
            or signed_preflight not in worker_service
            or signed_inbox_preflight not in worker_service
            or "A1_ARMSOFT_ONLINE_ACTIVATION_RECEIPT" not in worker_service
            or "--online-worker-once" not in worker_service
            or "PrivateNetwork=true" in worker_service
            or "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX" not in worker_service
            or "ReadOnlyPaths=/etc/a1-suite/private/armsoft-online" not in worker_service
        ):
            problems.append("Armsoft online worker service boundary drifted")
        if (
            marker not in application_worker_service
            or signed_preflight not in application_worker_service
            or signed_inbox_preflight not in application_worker_service
            or "A1_ARMSOFT_ONLINE_ACTIVATION_RECEIPT" not in application_worker_service
            or "--online-application-worker-once" not in application_worker_service
            or "PrivateNetwork=true" not in application_worker_service
            or "RestrictAddressFamilies=AF_UNIX" not in application_worker_service
            or "ReadOnlyPaths=/etc/a1-suite/private/armsoft-online" not in application_worker_service
            or "A1_ARMSOFT_API_KEY_SECRET" in application_worker_service
            or "--online-worker-once" in application_worker_service
        ):
            problems.append("Armsoft online application worker is not secret-free and network-isolated")
        if (
            "Asia/Yerevan" not in enqueue_timer
            or "Unit=a1-suite-armsoft-online-enqueue.service" not in enqueue_timer
            or "Unit=a1-suite-armsoft-online-worker.service" not in worker_timer
            or "Unit=a1-suite-armsoft-online-application-worker.service" not in application_worker_timer
        ):
            problems.append("Armsoft online timer boundary drifted")
        if (
            "A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB=" not in environment_example
            or "A1_ARMSOFT_ONLINE_APPLICATION_DB=" not in environment_example
        ):
            problems.append("Armsoft online application state paths are absent from the environment contract")
    try:
        activation_syntax = ast.parse(ACTIVATION_SCRIPT.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        problems.append(f"Armsoft online activation CLI cannot be inspected: {exc}")
    else:
        names = {node.name for node in ast.walk(activation_syntax) if isinstance(node, ast.FunctionDef)}
        if "main" not in names or "_release_binding" not in names or "_connector_binding" not in names:
            problems.append("Armsoft online activation CLI lacks exact release binding")
    try:
        route_authority_syntax = ast.parse(ROUTE_AUTHORITY_SCRIPT.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        problems.append(f"Armsoft hybrid route-authority CLI cannot be inspected: {exc}")
    else:
        names = {node.name for node in ast.walk(route_authority_syntax) if isinstance(node, ast.FunctionDef)}
        if {"main", "validate_authority"} - names:
            problems.append("Armsoft hybrid route-authority CLI lacks deterministic validation")
    status = {item["mode"]: item for item in source_mode_status()["modes"]}
    online = status.get(ONLINE_API, {})
    hybrid = status.get(HYBRID, {})
    if (
        online.get("runtime") != "a1_armsoft_mirror.AccountantApiClient"
        or online.get("implementation_status") != "implemented_signed_acquisition_candidate"
        or online.get("mirror_worker_supported") is not False
        or online.get("production_enabled_by_default") is not False
        or online.get("unavailable_reason") != "CUSTOMER_SIGNED_ACQUISITION_AND_PRODUCTION_PROJECTION_REQUIRED"
    ):
        problems.append("Armsoft online API source-mode boundary drifted")
    if (
        hybrid.get("runtime") != "a1_armsoft_mirror.reconcile_hybrid_document"
        or hybrid.get("implementation_status") != "implemented_exact_hybrid_linkage_candidate"
        or hybrid.get("mirror_worker_supported") is not False
        or hybrid.get("production_enabled_by_default") is not False
        or hybrid.get("unavailable_reason") != "CUSTOMER_SIGNED_HYBRID_ACQUISITION_AND_PROJECTION_REQUIRED"
    ):
        problems.append("Armsoft hybrid source-mode boundary drifted")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    contract = AccountantApiContract.load()
    print(
        "Armsoft Accountant 9 API candidate OK: "
        f"{len(contract.operations)} exact read datasets; OpenAPI {contract.openapi_sha256}; "
        "signed acquisition-and-staging activation present; online publication remains disabled"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

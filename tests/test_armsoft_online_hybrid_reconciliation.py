from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from types import MappingProxyType

import pytest
from a1_armsoft_mirror import (
    AccountantApiContract,
    AccountantApiProfile,
    ApiDatasetBundle,
    ApiPageEvidence,
    ApiProjectedRow,
    ContractError,
    DocumentDetailHydration,
    Entity,
    HybridReconciliationContract,
    HybridRouteAuthority,
    HybridRouteAuthorityBinding,
    reconcile_hybrid_document,
    reconcile_hybrid_transaction_controls,
)
from a1_armsoft_mirror.canonical import digest
from a1_armsoft_mirror.online_document_detail import (
    AccountantDocumentDetailContract,
    AccountantDocumentDetailProfile,
    project_document_detail_response,
)

from scripts.armsoft_hybrid_route_authority import validate_authority

DOCUMENT_ISN = "11111111-2222-4333-8444-555555555555"
DOCUMENT_ISN_UPPER = DOCUMENT_ISN.upper()
PROFILE_ID = "synthetic-hybrid-profile"
COMPANY_CODE = "SYNTHETIC-COMPANY"


def _online_profile() -> AccountantApiProfile:
    contract = AccountantApiContract.load()
    return AccountantApiProfile(
        profile_id=PROFILE_ID,
        profile_generation=1,
        source_company_code=COMPANY_CODE,
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD",
        expected_version_response="9.0.0",
        api_base_url=contract.base_url,
        openapi_sha256=contract.openapi_sha256,
        online_contract_sha256=contract.digest,
        credential_id="synthetic-accountant9-key",
        language="hy-AM",
        enabled_datasets=("documents",),
        page_size=1000,
        maximum_pages=10,
        maximum_rows_per_dataset=100,
        maximum_response_bytes=1024 * 1024,
        timeout_seconds=10,
        maximum_retries=0,
        overlap_seconds=86_400,
        maximum_window_days=366,
        full_baseline_interval_days=7,
        naive_timestamp_utc_offset_minutes=240,
    )


def _profile_payload(profile: AccountantApiProfile) -> dict[str, object]:
    return {
        "api_base_url": profile.api_base_url,
        "approved_read_only": True,
        "automatic_failover": False,
        "credential_id": profile.credential_id,
        "enabled_datasets": list(profile.enabled_datasets),
        "expected_version_response": profile.expected_version_response,
        "full_baseline_interval_days": profile.full_baseline_interval_days,
        "language": profile.language,
        "maximum_pages": profile.maximum_pages,
        "maximum_response_bytes": profile.maximum_response_bytes,
        "maximum_retries": profile.maximum_retries,
        "maximum_rows_per_dataset": profile.maximum_rows_per_dataset,
        "maximum_window_days": profile.maximum_window_days,
        "native_odoo_accounting_writes": False,
        "naive_timestamp_utc_offset_minutes": profile.naive_timestamp_utc_offset_minutes,
        "network_exposed": False,
        "online_contract_sha256": profile.online_contract_sha256,
        "openapi_sha256": profile.openapi_sha256,
        "overlap_seconds": profile.overlap_seconds,
        "page_size": profile.page_size,
        "profile_generation": profile.profile_generation,
        "profile_id": profile.profile_id,
        "schema_version": 1,
        "source_build": profile.source_build,
        "source_company_code": profile.source_company_code,
        "source_edition": profile.source_edition,
        "source_product": profile.source_product,
        "source_version": profile.source_version,
        "source_writes": False,
        "timeout_seconds": profile.timeout_seconds,
    }


def _owner_json(path, payload):
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    path.chmod(0o600)
    return path


def _document_profile(route="storage_input_order", document_type="42"):
    detail_contract = AccountantDocumentDetailContract.load()
    return AccountantDocumentDetailProfile(
        profile_id=PROFILE_ID,
        profile_generation=1,
        base_profile_sha256="a" * 64,
        document_contract_sha256=detail_contract.digest,
        document_type_routes={document_type: route},
        maximum_lines_per_document=100,
    )


def _storage_input_response(*, second_amount=32000, second_quantity=1):
    return {
        "isn": DOCUMENT_ISN,
        "date": "2026-04-10",
        "documentNumber": "SYN-IN-001",
        "state": 2,
        "currency": "AMD",
        "totalAmount": 224000,
        "supplierCode": "SYN-SUPPLIER",
        "supplierName": "Synthetic Supplier",
        "supplierAccount": "5211",
        "storage": "MAIN",
        "materialsList": [
            {
                "rowId": 91,
                "rowNumber": 1,
                "id": 10013,
                "code": "SYN-ITEM-001",
                "name": "Synthetic packaged item",
                "unitAbbreviation": "box",
                "quantity": 6,
                "price": 32000,
                "amount": 192000,
                "vat": False,
                "account": "2111",
            },
            {
                "rowId": 92,
                "rowNumber": 2,
                "id": 10014,
                "code": "SYN-ITEM-002",
                "name": "Synthetic second item",
                "unitAbbreviation": "box",
                "quantity": second_quantity,
                "price": 32000,
                "amount": second_amount,
                "vat": False,
                "account": "2111",
            },
        ],
    }


def _hydration(route="storage_input_order", *, response=None, document_type="42"):
    detail_contract = AccountantDocumentDetailContract.load()
    document_profile = _document_profile(route, document_type)
    operation = detail_contract.operations[route]
    raw_body = json.dumps(response or _storage_input_response(), ensure_ascii=False, separators=(",", ":")).encode()
    response_sha256 = hashlib.sha256(raw_body).hexdigest()
    rows, issues, line_count = project_document_detail_response(
        operation=operation,
        document_isn=DOCUMENT_ISN,
        document_type=document_type,
        response_sha256=response_sha256,
        raw_body=raw_body,
        maximum_lines=100,
        contract_sha256=detail_contract.digest,
    )
    bundle = ApiDatasetBundle(
        extraction_id="synthetic-hybrid-document",
        profile_id=PROFILE_ID,
        profile_sha256="a" * 64,
        source_company_code=COMPANY_CODE,
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD",
        contract_sha256=detail_contract.digest,
        openapi_sha256=detail_contract.openapi_sha256,
        source_version_response="9.0.0",
        dataset=f"document_detail_{route}",
        fetched_at="2026-07-20T05:00:00Z",
        request_parameters=MappingProxyType(
            {
                "documentDetailProfileSha256": document_profile.digest,
                "documentIsn": DOCUMENT_ISN,
                "documentType": document_type,
                "route": route,
            }
        ),
        pages=(
            ApiPageEvidence(
                page_index=0,
                path=f"/synthetic/{route}/{DOCUMENT_ISN}",
                request_sha256=hashlib.sha256(b"").hexdigest(),
                response_sha256=response_sha256,
                response_bytes=len(raw_body),
                raw_body=raw_body,
            ),
        ),
        rows=rows,
        proposed_cursor=None,
        session_closed=True,
        publication_eligible=False,
    )
    return DocumentDetailHydration(
        source_bundle=bundle,
        document_isn=DOCUMENT_ISN,
        document_type=document_type,
        route=route,
        disposition=operation.disposition,
        line_count=line_count,
        issues=issues,
        publication_eligible=False,
        mirror_projection_eligible=False,
    )


def _entity(entity_type, entity_key, payload):
    tables = {
        "document": ("DOCUMENTS",),
        "journal": ("ENTRIES", "ENTRIES"),
        "material_movement": ("MTMOVELIST",),
        "material_receipt": ("MTINCOMELIST",),
        "outbound_invoice_line": ("MTINVOICELIST",),
    }[entity_type]
    lineage = tuple(
        {
            "table": table,
            "identity_sha256": digest({"entity_key": entity_key, "table": table, "side": index}),
            "content_sha256": digest({"payload": payload, "table": table, "side": index}),
        }
        for index, table in enumerate(tables)
    )
    return Entity(entity_type, entity_key, MappingProxyType(payload), lineage)


def _sql_entities(*, second_amount="32000", second_quantity="1", include_journal=True):
    document_key = f"document:{DOCUMENT_ISN_UPPER}"
    entities = [
        _entity(
            "document",
            document_key,
            {
                "source_isn": DOCUMENT_ISN_UPPER,
                "document_type": 42,
                "document_state": 2,
                "date": "2026-04-10",
                "document_number": "SYN-IN-001",
                "amount": "224000",
            },
        ),
        _entity(
            "material_receipt",
            f"material_receipt:{DOCUMENT_ISN_UPPER}:91",
            {
                "document_key": document_key,
                "source_row_id": 91,
                "source_row_number": 1,
                "item_key": "material:10013",
                "quantity": "6",
                "unit_cost": "32000",
                "amount": "192000",
                "amount_only_link_used": False,
            },
        ),
        _entity(
            "material_receipt",
            f"material_receipt:{DOCUMENT_ISN_UPPER}:92",
            {
                "document_key": document_key,
                "source_row_id": 92,
                "source_row_number": 2,
                "item_key": "material:10014",
                "quantity": second_quantity,
                "unit_cost": "32000",
                "amount": second_amount,
                "amount_only_link_used": False,
            },
        ),
    ]
    if include_journal:
        entities.append(
            _entity(
                "journal",
                f"journal:{DOCUMENT_ISN_UPPER}:7",
                {
                    "document_key": document_key,
                    "source_isn": DOCUMENT_ISN_UPPER,
                    "source_base": DOCUMENT_ISN_UPPER,
                    "source_trans": 7,
                    "source_sides": [0, 1],
                    "document_number": "SYN-IN-001",
                    "date": "2026-04-10",
                    "debit_account": "2111",
                    "credit_account": "5211",
                    "amount": "224000",
                    "currency_amount": "224000",
                    "financial_reporting_eligible": True,
                    "amount_only_link_used": False,
                },
            )
        )
    return tuple(entities)


def _invoice_response():
    return {
        "isn": DOCUMENT_ISN,
        "date": "2026-04-10",
        "documentNumber": "SYN-INV-001",
        "state": 2,
        "currency": "AMD",
        "totalAmount": 192000,
        "customer": "SYN-CUSTOMER",
        "customerName": "Synthetic Customer",
        "customerAccount": "2211",
        "storage": "MAIN",
        "itemList": [
            {
                "rowId": 0,
                "rowNumber": 1,
                "type": 1,
                "id": 10013,
                "code": "SYN-ITEM-001",
                "name": "Synthetic packaged item",
                "unitAbbreviation": "box",
                "quantity": 6,
                "price": 32000,
                "discountPercent": 0,
                "amount": 192000,
                "vat": False,
                "incomeAccount": "6111",
                "expenseAccount": "7111",
                "storage": "MAIN",
                "dealType": 1,
            }
        ],
    }


def _outbound_invoice_sql_entities(*, include_journal=True, document_type=77):
    document_key = f"document:{DOCUMENT_ISN_UPPER}"
    entities = [
        _entity(
            "document",
            document_key,
            {
                "source_isn": DOCUMENT_ISN_UPPER,
                "document_type": document_type,
                "document_state": 2,
                "date": "2026-04-10",
                "document_number": "SYN-INV-001",
                "amount": "192000",
            },
        ),
        _entity(
            "outbound_invoice_line",
            f"outbound_invoice_line:{DOCUMENT_ISN_UPPER}:0",
            {
                "document_key": document_key,
                "source_row_id": 0,
                "source_row_number": 1,
                "source_item_type": 1,
                "source_item_id": 10013,
                "item_name": "Synthetic packaged item",
                "unit_brief": "box",
                "storage_code": "MAIN",
                "quantity": "6",
                "unit_price": "32000",
                "discount": "0",
                "amount": "192000",
                "expense_account": "7111",
                "income_account": "6111",
                "amount_only_link_used": False,
            },
        ),
    ]
    if include_journal:
        entities.append(
            _entity(
                "journal",
                f"journal:{DOCUMENT_ISN_UPPER}:8",
                {
                    "document_key": document_key,
                    "source_isn": DOCUMENT_ISN_UPPER,
                    "source_base": DOCUMENT_ISN_UPPER,
                    "source_trans": 8,
                    "source_sides": [0, 1],
                    "document_number": "SYN-INV-001",
                    "date": "2026-04-10",
                    "debit_account": "2211",
                    "credit_account": "6111",
                    "amount": "192000",
                    "currency_amount": "192000",
                    "financial_reporting_eligible": True,
                    "amount_only_link_used": False,
                },
            )
        )
    return tuple(entities)


def _route_authority(route, document_type, *, document_profile=None):
    contract = HybridReconciliationContract.load()
    profile = document_profile or _document_profile(route, str(document_type))
    return HybridRouteAuthority(
        authority_id="synthetic-route-authority",
        authority_generation=1,
        profile_id=PROFILE_ID,
        profile_generation=profile.profile_generation,
        source_company_code=COMPANY_CODE,
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD",
        base_profile_sha256=profile.base_profile_sha256,
        document_profile_sha256=profile.digest,
        hybrid_contract_sha256=contract.digest,
        sql_mirror_contract_sha256=contract.sql_mirror_contract_sha256,
        profile_admission_receipt_sha256="e" * 64,
        route_bindings=MappingProxyType(
            {
                route: HybridRouteAuthorityBinding(
                    route=route,
                    document_types=(str(document_type),),
                    target_entity_type="outbound_invoice_line",
                    source_table="MTINVOICELIST",
                    evidence_sha256="f" * 64,
                )
            }
        ),
    )


def _reconcile_document(hydration, entities, **kwargs):
    return reconcile_hybrid_document(
        hydration,
        entities,
        document_profile=kwargs.pop(
            "document_profile",
            _document_profile(hydration.route, hydration.document_type),
        ),
        sql_profile_id=kwargs.pop("sql_profile_id", PROFILE_ID),
        sql_source_company_code=kwargs.pop("sql_source_company_code", COMPANY_CODE),
        **kwargs,
    )


def test_hybrid_contract_is_complete_exact_and_nonpublishing():
    contract = HybridReconciliationContract.load()

    assert set(contract.routes) == {
        "invoice",
        "materials_kitting",
        "materials_movement",
        "memorial_order",
        "payment_order",
        "retail_sale",
        "storage_input_order",
        "transfer_invoice",
    }
    assert {route for route, binding in contract.routes.items() if binding.disposition == "exact-hybrid-candidate"} == {
        "invoice",
        "materials_movement",
        "storage_input_order",
    }
    assert {
        route for route, binding in contract.routes.items() if binding.disposition == "profile-certification-required"
    } == {"retail_sale", "transfer_invoice"}
    assert contract.routes["invoice"].target_entity_type == "outbound_invoice_line"
    assert contract.routes["storage_input_order"].target_entity_type == "material_receipt"
    assert contract.routes["storage_input_order"].api_identity_field == "sourceRowId"


def test_exact_hybrid_document_links_rest_rows_to_sql_document_journal_and_lines():
    result = _reconcile_document(_hydration(), _sql_entities())

    assert result.candidate_projection_eligible is True
    assert result.profile_id == PROFILE_ID
    assert result.source_company_code == COMPANY_CODE
    assert result.production_publication_eligible is False
    assert result.native_odoo_accounting_writes is False
    assert result.document_entity_key == f"document:{DOCUMENT_ISN_UPPER}"
    assert result.journal_entity_keys == (f"journal:{DOCUMENT_ISN_UPPER}:7",)
    assert len(result.line_links) == 2
    assert result.issues == ()
    assert all(link.amount_only_link_used is False for link in result.line_links)
    assert result.as_dict()["content_sha256"] == result.content_sha256


def test_hybrid_document_requires_the_exact_customer_identity():
    with pytest.raises(ContractError, match="exact customer identity"):
        _reconcile_document(
            _hydration(),
            _sql_entities(),
            sql_profile_id="other-profile",
        )


def test_hybrid_document_recomputes_source_document_and_line_identity():
    hydration = _hydration()
    rows = list(hydration.source_bundle.rows)
    changed_values = dict(rows[1].values)
    foreign_isn = "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE"
    changed_values["documentIsn"] = foreign_isn
    rows[1] = replace(
        rows[1],
        values=MappingProxyType(changed_values),
        content_sha256=digest(changed_values),
        business_identity_sha256=digest(
            {
                "dataset": hydration.source_bundle.dataset,
                "identity": {
                    "documentIsn": foreign_isn,
                    "lineCollection": changed_values["lineCollection"],
                    "rowId": changed_values["sourceRowId"],
                },
            }
        ),
    )
    changed_bundle = replace(hydration.source_bundle, rows=tuple(rows))

    result = _reconcile_document(replace(hydration, source_bundle=changed_bundle), _sql_entities())

    assert result.candidate_projection_eligible is False
    assert {
        "HYBRID_API_DOCUMENT_IDENTITY_MISMATCH",
        "HYBRID_API_LINE_BUSINESS_IDENTITY_INVALID",
    } <= {issue.rule_code for issue in result.issues}
    assert len(result.line_links) == 1


def test_hybrid_document_rejects_incomplete_or_detached_raw_evidence():
    hydration = _hydration()
    with pytest.raises(ContractError, match="closed API source session"):
        _reconcile_document(
            replace(hydration, source_bundle=replace(hydration.source_bundle, session_closed=False)),
            _sql_entities(),
        )

    page = hydration.source_bundle.pages[0]
    detached_page = replace(page, raw_body=b"detached")
    with pytest.raises(ContractError, match="raw API page evidence"):
        _reconcile_document(
            replace(
                hydration,
                source_bundle=replace(hydration.source_bundle, pages=(detached_page,)),
            ),
            _sql_entities(),
        )


def test_hybrid_document_type_and_journal_source_identity_must_match():
    entities = list(_sql_entities())
    document = entities[0]
    document_payload = dict(document.payload)
    document_payload["document_type"] = 99
    entities[0] = _entity(document.entity_type, document.entity_key, document_payload)
    journal = entities[-1]
    journal_payload = dict(journal.payload)
    journal_payload["source_isn"] = "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE"
    entities[-1] = _entity(journal.entity_type, journal.entity_key, journal_payload)

    result = _reconcile_document(_hydration(), tuple(entities))

    assert result.candidate_projection_eligible is False
    assert {
        "HYBRID_SQL_DOCUMENT_TYPE_MISMATCH",
        "HYBRID_SQL_JOURNAL_IDENTITY_INVALID",
    } <= {issue.rule_code for issue in result.issues}


def test_api_detail_without_exact_sql_journal_remains_nonpublishing():
    result = _reconcile_document(
        _hydration(),
        _sql_entities(include_journal=False),
    )

    assert result.candidate_projection_eligible is False
    assert result.journal_entity_keys == ()
    assert {issue.rule_code for issue in result.issues} == {"HYBRID_SQL_JOURNAL_LINK_MISSING"}


def test_corrected_line_mismatch_emits_multiple_stable_issues_without_amount_linking():
    hydration = _hydration()
    changed = list(_sql_entities(second_amount="31000", second_quantity="2"))

    first = _reconcile_document(hydration, tuple(changed))
    second = _reconcile_document(hydration, tuple(changed))

    line_issues = [
        issue for issue in first.issues if issue.target_identity == f"material_receipt:{DOCUMENT_ISN_UPPER}:92"
    ]
    assert first.candidate_projection_eligible is False
    assert len(line_issues) == 2
    assert {issue.field for issue in line_issues} == {"lineAmount", "quantity"}
    assert [issue.fingerprint for issue in first.issues] == [issue.fingerprint for issue in second.issues]
    assert len(first.line_links) == 1


def test_multiple_missing_and_mismatched_controls_on_one_line_are_all_retained():
    entities = list(_sql_entities())
    target = entities[2]
    payload = dict(target.payload)
    payload.pop("item_key")
    payload["amount"] = "31000"
    entities[2] = _entity(target.entity_type, target.entity_key, payload)

    result = _reconcile_document(_hydration(), tuple(entities))

    issues = [issue for issue in result.issues if issue.target_identity == target.entity_key]
    assert {issue.rule_code for issue in issues} == {
        "HYBRID_LINE_CONTROL_MISMATCH",
        "HYBRID_LINE_TARGET_CONTROL_MISSING",
    }
    assert {issue.field for issue in issues} == {"item_key", "lineAmount"}


def test_duplicate_sql_line_identity_is_rejected_even_when_values_match():
    entities = list(_sql_entities())
    entities.append(entities[1])

    result = _reconcile_document(_hydration(), tuple(entities))

    assert result.candidate_projection_eligible is False
    assert {
        "HYBRID_SQL_ENTITY_IDENTITY_AMBIGUOUS",
        "HYBRID_SQL_LINE_IDENTITY_AMBIGUOUS",
    } <= {issue.rule_code for issue in result.issues}
    assert len(result.line_links) == 1


def test_full_line_cardinality_rejects_extra_sql_line():
    entities = list(_sql_entities())
    document_key = f"document:{DOCUMENT_ISN_UPPER}"
    entities.append(
        _entity(
            "material_receipt",
            f"material_receipt:{DOCUMENT_ISN_UPPER}:93",
            {
                "document_key": document_key,
                "source_row_id": 93,
                "source_row_number": 3,
                "item_key": "material:10015",
                "quantity": "1",
                "unit_cost": "1",
                "amount": "1",
                "amount_only_link_used": False,
            },
        )
    )

    result = _reconcile_document(_hydration(), tuple(entities))

    assert result.candidate_projection_eligible is False
    assert "HYBRID_API_LINE_MISSING" in {issue.rule_code for issue in result.issues}


def test_customer_profile_gated_outbound_invoice_links_exact_zero_row_id():
    result = _reconcile_document(
        _hydration("invoice", response=_invoice_response(), document_type="77"),
        _outbound_invoice_sql_entities(),
    )

    assert result.disposition == "exact-hybrid-candidate"
    assert result.candidate_projection_eligible is True
    assert result.production_publication_eligible is False
    assert result.issues == ()
    assert len(result.line_links) == 1
    assert result.line_links[0].target_entity_key == (f"outbound_invoice_line:{DOCUMENT_ISN_UPPER}:0")


@pytest.mark.parametrize("route,document_type", [("retail_sale", 88), ("transfer_invoice", 89)])
def test_version_bound_route_authority_enables_exact_candidate_without_publication(route, document_type):
    profile = _document_profile(route, str(document_type))
    authority = _route_authority(route, document_type, document_profile=profile)
    result = _reconcile_document(
        _hydration(route, response=_invoice_response(), document_type=str(document_type)),
        _outbound_invoice_sql_entities(document_type=document_type),
        document_profile=profile,
        route_authority=authority,
    )

    assert result.disposition == "profile-certified-hybrid-candidate"
    assert result.route_authority_sha256 == authority.digest
    assert result.candidate_projection_eligible is True
    assert result.production_publication_eligible is False
    assert result.native_odoo_accounting_writes is False
    assert result.as_dict()["schema_version"] == 2
    assert result.issues == ()
    assert [link.target_entity_key for link in result.line_links] == [f"outbound_invoice_line:{DOCUMENT_ISN_UPPER}:0"]


def test_profile_certifiable_route_without_exact_authority_stays_quarantined():
    result = _reconcile_document(
        _hydration("retail_sale", response=_invoice_response(), document_type="88"),
        _outbound_invoice_sql_entities(document_type=88),
    )

    assert result.disposition == "profile-certification-required"
    assert result.route_authority_sha256 is None
    assert result.candidate_projection_eligible is False
    assert result.document_entity_key is None
    assert result.line_links == ()
    assert {issue.rule_code for issue in result.issues} == {"HYBRID_DOCUMENT_ROUTE_AUTHORITY_REQUIRED"}


def test_route_authority_is_customer_version_and_build_bound():
    route = "retail_sale"
    document_type = "88"
    profile = _document_profile(route, document_type)
    authority = _route_authority(route, document_type, document_profile=profile)
    hydration = _hydration(route, response=_invoice_response(), document_type=document_type)
    foreign_source = replace(
        hydration,
        source_bundle=replace(hydration.source_bundle, source_version="9.0.1"),
    )

    with pytest.raises(ContractError, match="source identity drifted"):
        _reconcile_document(
            foreign_source,
            _outbound_invoice_sql_entities(document_type=88),
            document_profile=profile,
            route_authority=authority,
        )


def test_route_authority_loader_requires_owner_only_file_and_exact_table_evidence(tmp_path):
    route = "retail_sale"
    document_type = "88"
    profile = _document_profile(route, document_type)
    contract = HybridReconciliationContract.load()
    authority = _route_authority(route, document_type, document_profile=profile)
    path = tmp_path / "route-authority.json"
    path.write_text(json.dumps(authority.as_dict(), sort_keys=True), encoding="utf-8")
    path.chmod(0o600)

    loaded = HybridRouteAuthority.load(path, document_profile=profile, contract=contract)

    assert loaded.digest == authority.digest
    path.chmod(0o644)
    with pytest.raises(ContractError, match="owner-only mode 0600"):
        HybridRouteAuthority.load(path, document_profile=profile, contract=contract)

    tampered = authority.as_dict()
    tampered["route_bindings"][route]["source_table"] = "MTMOVELIST"
    path.write_text(json.dumps(tampered, sort_keys=True), encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ContractError, match="uncertified route mapping"):
        HybridRouteAuthority.load(path, document_profile=profile, contract=contract)


def test_route_authority_operator_command_validates_exact_synthetic_profile_set(tmp_path):
    base = _online_profile()
    document_contract = AccountantDocumentDetailContract.load(base_profile=base)
    document_profile = AccountantDocumentDetailProfile(
        profile_id=base.profile_id,
        profile_generation=base.profile_generation,
        base_profile_sha256=base.digest,
        document_contract_sha256=document_contract.digest,
        document_type_routes={"88": "retail_sale"},
        maximum_lines_per_document=100,
    )
    authority = _route_authority("retail_sale", "88", document_profile=document_profile)
    profile_path = _owner_json(tmp_path / "profile.json", _profile_payload(base))
    document_profile_path = _owner_json(
        tmp_path / "document-profile.json",
        {
            "schema_version": 1,
            "profile_id": document_profile.profile_id,
            "profile_generation": document_profile.profile_generation,
            "base_profile_sha256": document_profile.base_profile_sha256,
            "document_contract_sha256": document_profile.document_contract_sha256,
            "document_type_routes": dict(document_profile.document_type_routes),
            "maximum_lines_per_document": document_profile.maximum_lines_per_document,
            "approved_read_only": True,
            "native_odoo_accounting_writes": False,
            "production_publication_permitted": False,
            "source_writes": False,
        },
    )
    authority_path = _owner_json(tmp_path / "authority.json", authority.as_dict())

    result = validate_authority(
        profile_path=profile_path,
        document_profile_path=document_profile_path,
        authority_path=authority_path,
    )

    assert result["status"] == "PASS_NONPUBLISHING_ROUTE_AUTHORITY"
    assert result["authority_sha256"] == authority.digest
    assert result["routes"] == ["retail_sale"]
    assert result["route_count"] == 1
    assert result["document_type_count"] == 1
    assert result["production_publication_eligible"] is False


def test_document_profile_digest_and_numeric_type_route_are_fail_closed():
    hydration = _hydration("invoice", response=_invoice_response(), document_type="77")
    wrong_profile = _document_profile("storage_input_order", "77")
    parameters = dict(hydration.source_bundle.request_parameters)
    parameters["documentDetailProfileSha256"] = wrong_profile.digest
    rebound = replace(
        hydration,
        source_bundle=replace(
            hydration.source_bundle,
            request_parameters=MappingProxyType(parameters),
        ),
    )
    with pytest.raises(ContractError, match="document type is not bound"):
        _reconcile_document(
            rebound,
            _outbound_invoice_sql_entities(),
            document_profile=wrong_profile,
        )

    tampered_parameters = dict(hydration.source_bundle.request_parameters)
    tampered_parameters["documentDetailProfileSha256"] = "0" * 64
    detached = replace(
        hydration,
        source_bundle=replace(
            hydration.source_bundle,
            request_parameters=MappingProxyType(tampered_parameters),
        ),
    )
    with pytest.raises(ContractError, match="exact customer profile"):
        _reconcile_document(detached, _outbound_invoice_sql_entities())

    foreign_base_profile = replace(
        _document_profile("invoice", "77"),
        base_profile_sha256="c" * 64,
    )
    foreign_parameters = dict(hydration.source_bundle.request_parameters)
    foreign_parameters["documentDetailProfileSha256"] = foreign_base_profile.digest
    foreign_base = replace(
        hydration,
        source_bundle=replace(
            hydration.source_bundle,
            request_parameters=MappingProxyType(foreign_parameters),
        ),
    )
    with pytest.raises(ContractError, match="exact customer profile"):
        _reconcile_document(
            foreign_base,
            _outbound_invoice_sql_entities(),
            document_profile=foreign_base_profile,
        )

    storage_hydration = _hydration()
    limited_profile = replace(
        _document_profile(),
        maximum_lines_per_document=1,
    )
    limited_parameters = dict(storage_hydration.source_bundle.request_parameters)
    limited_parameters["documentDetailProfileSha256"] = limited_profile.digest
    limited = replace(
        storage_hydration,
        source_bundle=replace(
            storage_hydration.source_bundle,
            request_parameters=MappingProxyType(limited_parameters),
        ),
    )
    with pytest.raises(ContractError, match="line count exceeds"):
        _reconcile_document(
            limited,
            _sql_entities(),
            document_profile=limited_profile,
        )


def test_unsupported_document_route_is_quarantined_without_guessing_a_target():
    payment_order = {
        "isn": DOCUMENT_ISN,
        "date": "2026-04-10",
        "documentNumber": "SYN-PAY-001",
        "state": 2,
        "currency": "AMD",
        "amount": 192000,
        "partnerCode": "SYN-CUSTOMER",
        "receiverName": "Synthetic Customer",
        "paymentAim": "Synthetic payment",
    }

    result = _reconcile_document(
        _hydration("payment_order", response=payment_order, document_type="78"),
        _sql_entities(),
    )

    assert result.disposition == "requires-review"
    assert result.candidate_projection_eligible is False
    assert result.document_entity_key is None
    assert result.line_links == ()
    assert {issue.rule_code for issue in result.issues} == {"HYBRID_DOCUMENT_ROUTE_REQUIRES_REVIEW"}


def _transaction_bundle(*, duplicate=False, filtered=False):
    values = {
        "isn": DOCUMENT_ISN,
        "date": "2026-04-10",
        "documentNumber": "SYN-IN-001",
        "type": 42,
        "debitAccount": "2111",
        "creditAccount": "5211",
        "amount": 224000,
        "currencyAmount": 224000,
    }
    rows = []
    for index in range(2 if duplicate else 1):
        row_values = MappingProxyType(dict(values))
        rows.append(
            ApiProjectedRow(
                source_position=digest({"row": index}),
                business_identity_sha256=None,
                content_sha256=digest(row_values),
                values=row_values,
            )
        )
    parameters = {"startDate": "2026-04-10", "endDate": "2026-04-10", "pageSize": 1000}
    if filtered:
        parameters["creditAccount"] = "5211"
    raw_body = json.dumps(
        {"transactions": [dict(row.values) for row in rows]},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return ApiDatasetBundle(
        extraction_id="synthetic-hybrid-transactions",
        profile_id=PROFILE_ID,
        profile_sha256="c" * 64,
        source_company_code=COMPANY_CODE,
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD",
        contract_sha256=HybridReconciliationContract.load().online_contract_sha256,
        openapi_sha256="d" * 64,
        source_version_response="9.0.0",
        dataset="transactions",
        fetched_at="2026-07-20T05:00:00Z",
        request_parameters=MappingProxyType(parameters),
        pages=(
            ApiPageEvidence(
                page_index=0,
                path="/synthetic/transactions",
                request_sha256=hashlib.sha256(b"synthetic request").hexdigest(),
                response_sha256=hashlib.sha256(raw_body).hexdigest(),
                response_bytes=len(raw_body),
                raw_body=raw_body,
            ),
        ),
        rows=tuple(rows),
        proposed_cursor="2026-04-10T23:59:59Z",
        session_closed=True,
        publication_eligible=False,
    )


def test_transaction_control_multiset_reconciles_without_claiming_row_identity():
    result = reconcile_hybrid_transaction_controls(
        _transaction_bundle(),
        _sql_entities(),
        sql_profile_id=PROFILE_ID,
        sql_source_company_code=COMPANY_CODE,
    )

    assert result.controls_passed is True
    assert result.api_row_count == result.sql_row_count == 1
    assert result.deltas == ()
    assert result.production_publication_eligible is False


def test_transaction_control_preserves_duplicate_multiplicity_and_customer_boundary():
    duplicate = reconcile_hybrid_transaction_controls(
        _transaction_bundle(duplicate=True),
        _sql_entities(),
        sql_profile_id=PROFILE_ID,
        sql_source_company_code=COMPANY_CODE,
    )

    assert duplicate.controls_passed is False
    assert len(duplicate.deltas) == 1
    assert duplicate.deltas[0].api_count == 2
    assert duplicate.deltas[0].sql_count == 1
    with pytest.raises(ContractError, match="customer identity"):
        reconcile_hybrid_transaction_controls(
            _transaction_bundle(),
            _sql_entities(),
            sql_profile_id="other-profile",
            sql_source_company_code=COMPANY_CODE,
        )


def test_invalid_sql_control_is_deterministically_reported_instead_of_crashing():
    entities = list(_sql_entities())
    journal = entities[-1]
    payload = dict(journal.payload)
    payload.pop("amount")
    entities[-1] = _entity(journal.entity_type, journal.entity_key, payload)

    first = reconcile_hybrid_transaction_controls(
        _transaction_bundle(),
        tuple(entities),
        sql_profile_id=PROFILE_ID,
        sql_source_company_code=COMPANY_CODE,
    )
    second = reconcile_hybrid_transaction_controls(
        _transaction_bundle(),
        tuple(entities),
        sql_profile_id=PROFILE_ID,
        sql_source_company_code=COMPANY_CODE,
    )

    assert first.controls_passed is False
    assert len(first.invalid_sql_rows) == 1
    assert first.invalid_sql_rows == second.invalid_sql_rows


def test_tampered_api_row_content_hash_is_quarantined():
    hydration = _hydration()
    rows = list(hydration.source_bundle.rows)
    rows[1] = replace(rows[1], content_sha256="0" * 64)
    tampered_bundle = replace(hydration.source_bundle, rows=tuple(rows))
    tampered = replace(hydration, source_bundle=tampered_bundle)

    result = _reconcile_document(tampered, _sql_entities())

    assert result.candidate_projection_eligible is False
    assert "HYBRID_API_ROW_CONTENT_HASH_INVALID" in {issue.rule_code for issue in result.issues}


def test_filtered_transaction_report_cannot_be_misrepresented_as_full_window_control():
    with pytest.raises(ContractError, match="unfiltered bounded date window"):
        reconcile_hybrid_transaction_controls(
            _transaction_bundle(filtered=True),
            _sql_entities(),
            sql_profile_id=PROFILE_ID,
            sql_source_company_code=COMPANY_CODE,
        )


def test_document_contract_or_publication_claim_drift_is_rejected():
    hydration = _hydration()
    wrong_bundle = replace(hydration.source_bundle, contract_sha256="0" * 64)
    with pytest.raises(ContractError, match="different detail contract"):
        _reconcile_document(replace(hydration, source_bundle=wrong_bundle), _sql_entities())

    publishing_bundle = replace(hydration.source_bundle, publication_eligible=True)
    with pytest.raises(ContractError, match="hydration is invalid"):
        replace(hydration, source_bundle=publishing_bundle)

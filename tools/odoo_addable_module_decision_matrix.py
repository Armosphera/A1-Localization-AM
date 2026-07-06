#!/usr/bin/env python3
"""Build a read-only addable-module decision matrix for Odoo Armenia.

The matrix classifies every scanned upstream Odoo Community module from the
generated module catalog. It is planning evidence only: no Odoo module is
installed or upgraded, no database is queried, and no external/private data is
read.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_addable_module_decision_matrix.v1"
MODULE_CATALOG_PATH = Path("docs/odoo-armenia-module-catalog-latest.json")

REFERENCE_PATTERN_MODULES = {
    "l10n_de",
    "l10n_fr",
    "l10n_gcc_invoice",
    "l10n_sa",
    "l10n_sa_edi",
    "l10n_sa_withholding_tax",
}

CRITICAL_ANCHORS = {
    "account": {
        "area": "accounting_localization",
        "custom_modules": ("l10n_am", "l10n_am_tax", "l10n_am_einvoice", "l10n_am_external_finance"),
        "action": "Keep upstream account intact; load Armenia chart/tax/e-invoice/external-finance behavior from separate l10n_am add-ons.",
    },
    "base_import": {
        "area": "external_source_of_record",
        "custom_modules": ("l10n_am_external_finance",),
        "action": "Use as import infrastructure only; imported TB/GL data remains non-posting review evidence until owner gates clear.",
    },
    "mail": {
        "area": "ai_copilot_and_operator_workflow",
        "custom_modules": ("l10n_am_ai", "l10n_am_oc"),
        "action": "Use chatter/activity surfaces for governed copilot and operator evidence workflows.",
    },
    "point_of_sale": {
        "area": "pos_and_receipt_surface",
        "custom_modules": (),
        "action": "Catalog as upstream app; Armenia fiscalization/receipt obligations require a future statutory review before localized rollout.",
    },
    "purchase": {
        "area": "purchase_procurement",
        "custom_modules": (),
        "action": "Keep upstream for now; Armenia-specific hooks flow through accounting, tax, external-finance, and e-invoice surfaces.",
    },
    "sale_management": {
        "area": "sales_invoicing",
        "custom_modules": (),
        "action": "Keep upstream for now; Armenia-specific hooks flow through accounting, tax, external-finance, and e-invoice surfaces.",
    },
    "stock": {
        "area": "inventory",
        "custom_modules": (),
        "action": "Keep upstream for now; later inventory/accounting reconciliation review can be layered without forking upstream.",
    },
    "mrp": {
        "area": "manufacturing",
        "custom_modules": (),
        "action": "Keep upstream for now; manufacturing statutory/accounting impacts are future review scope.",
    },
    "website": {
        "area": "website",
        "custom_modules": (),
        "action": "Keep upstream for now; no Armenia-specific website module is implemented in the current slice.",
    },
    "website_sale": {
        "area": "ecommerce",
        "custom_modules": (),
        "action": "Keep upstream for now; e-commerce tax/e-invoice localization remains future review scope.",
    },
    "hr": {
        "area": "hr",
        "custom_modules": (),
        "action": "Keep upstream for now; Armenian payroll/statutory HR is outside the implemented slice.",
    },
    "project": {
        "area": "services_project",
        "custom_modules": (),
        "action": "Keep upstream for now; Armenia hooks currently route through finance, tax, AI, and operator modules.",
    },
}

CUSTOM_AREA_ROWS = (
    {
        "custom_module": "l10n_am",
        "area": "accounting_localization",
        "upstream_anchors": ("account",),
        "decision": "Implemented as separate Armenia localization module with numbered chart template and accountant approval gate.",
    },
    {
        "custom_module": "l10n_am_tax",
        "area": "tax_reporting",
        "upstream_anchors": ("account",),
        "decision": "Implemented as separate audit-only tax/reporting module; CPA gate blocks production use.",
    },
    {
        "custom_module": "l10n_am_einvoice",
        "area": "einvoice_and_taxservice_connector",
        "upstream_anchors": ("account",),
        "decision": "Implemented as local XML/operator/MCP-planning module; submission and TaxService calls stay blocked.",
    },
    {
        "custom_module": "l10n_am_external_finance",
        "area": "external_finance_source_of_record",
        "upstream_anchors": ("account", "base_import"),
        "decision": "Implemented as non-posting TB/GL import and analysis lane for external accounting systems.",
    },
    {
        "custom_module": "l10n_am_bank_import",
        "area": "bank_import",
        "upstream_anchors": ("account",),
        "decision": "Implemented as bank-import profile layer that feeds review evidence without posting journals.",
    },
    {
        "custom_module": "l10n_am_ai",
        "area": "community_rag_copilot",
        "upstream_anchors": ("mail",),
        "decision": "Implemented as governed Community RAG/copilot path; crawling/indexing/model calls remain owner/legal gated.",
    },
    {
        "custom_module": "l10n_am_oc",
        "area": "operator_control",
        "upstream_anchors": ("mail",),
        "decision": "Implemented as owner/operator evidence workflow layer with no approval or external-write authority.",
    },
    {
        "custom_module": "l10n_am_release",
        "area": "release_updateability",
        "upstream_anchors": ("base",),
        "decision": "Implemented as release/updateability evidence layer; upstream Odoo remains separately updateable.",
    },
    {
        "custom_module": "l10n_am_demo",
        "area": "demo_cross_module_proof",
        "upstream_anchors": ("base",),
        "decision": "Implemented as cross-module demo/proof surface with no production certification effect.",
    },
)

DECISION_DESCRIPTIONS = {
    "armenia_integrated_anchor": "Upstream module is a direct anchor for implemented Armenia add-ons; keep upstream separate and layer l10n_am modules.",
    "reference_localization_pattern": "Foreign localization used as reference evidence only; do not install as Armenia localization.",
    "foreign_localization_do_not_install_for_armenia": "Other country localization; cataloged for research/updateability, not used for Armenia chart/tax replacement.",
    "payment_provider_review_before_use": "Payment-provider module; enable only after provider, bank, tax, and security review.",
    "statutory_edi_review_before_use": "EDI/statutory integration surface; enable only after Armenia legal/API/schema review.",
    "pos_fiscalization_review_before_use": "POS/receipt surface; enable only after fiscalization and receipt obligations are reviewed.",
    "statutory_hr_payroll_review_before_use": "Payroll/statutory HR surface; outside current implementation and requires Armenian HR/payroll review.",
    "accounting_module_review_with_armenia_chart": "Accounting-related upstream module; usable only with Armenia chart/tax/external-finance compatibility review.",
    "standard_upstream_app_optional": "Regular upstream application; can remain upstream-only unless Armenia-specific requirements emerge.",
    "standard_upstream_support_module_optional": "Regular upstream support module; can remain upstream-only unless Armenia-specific requirements emerge.",
    "technical_or_test_module": "Hidden, technical, or test surface; cataloged for completeness, not a user-facing Armenia add-on target.",
    "not_installable_upstream": "Manifest is not installable in the scanned upstream catalog.",
}

HIGH_RISK_FAMILIES = {
    "accounting_and_tax": {
        "description": "Accounting, tax, report, chart, and fiscal-position surfaces.",
        "matched_decisions": {"accounting_module_review_with_armenia_chart", "armenia_integrated_anchor"},
    },
    "foreign_localizations": {
        "description": "Other country l10n modules that must not replace Armenian localization.",
        "matched_decisions": {"foreign_localization_do_not_install_for_armenia", "reference_localization_pattern"},
    },
    "edi_and_taxservice": {
        "description": "EDI/e-invoice/statutory submission surfaces.",
        "matched_decisions": {"statutory_edi_review_before_use"},
    },
    "payment_providers": {
        "description": "Payment acquirer/provider integrations.",
        "matched_decisions": {"payment_provider_review_before_use"},
    },
    "pos_fiscalization": {
        "description": "Point-of-sale and receipt surfaces.",
        "matched_decisions": {"pos_fiscalization_review_before_use"},
    },
    "hr_payroll": {
        "description": "Payroll and statutory HR surfaces.",
        "matched_decisions": {"statutory_hr_payroll_review_before_use"},
    },
}


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_error": str(exc)}


def category_root(category: str) -> str:
    if not category:
        return "Uncategorized"
    return category.split("/", 1)[0] or "Uncategorized"


def clean_text(value: str, limit: int = 180) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return f"{text[:limit - 3]}..."


def domain_from_record(record: dict) -> str:
    module = record.get("module", "")
    category = record.get("category") or ""
    root = category_root(category)
    lower_category = category.lower()
    if record.get("is_l10n"):
        return "Localizations"
    if "payment" in lower_category or module.startswith("payment_"):
        return "Payments"
    if "point of sale" in lower_category or module.startswith("point_of_sale") or "_pos" in module:
        return "Point of Sale"
    if root == "Supply Chain":
        return "Supply Chain"
    if root == "Human Resources":
        return "Human Resources"
    if root == "Website" or root == "Website Sale" or root == "Theme":
        return "Website"
    if root == "Sales":
        return "Sales"
    if root == "Marketing":
        return "Marketing"
    if root == "Services":
        return "Services"
    if root == "Productivity":
        return "Productivity"
    if root in {"Hidden", "Technical", "Technical Settings", "Tools", "Extra Tools"}:
        return "Technical"
    if root == "Accounting" or module.startswith("account"):
        return "Accounting"
    return root


def mapped_custom_modules(record: dict) -> list[str]:
    module = record.get("module", "")
    category = record.get("category") or ""
    lower_category = category.lower()
    mapped = set()
    if module in CRITICAL_ANCHORS:
        mapped.update(CRITICAL_ANCHORS[module]["custom_modules"])
    if module == "base":
        mapped.update({"l10n_am_release", "l10n_am_demo"})
    if module == "account" or module.startswith("account") or "accounting" in lower_category:
        mapped.update({"l10n_am", "l10n_am_tax", "l10n_am_einvoice", "l10n_am_external_finance"})
    if "bank" in module or "bank" in lower_category:
        mapped.add("l10n_am_bank_import")
    if "edi" in module or "edi" in lower_category or "invoice" in module:
        mapped.add("l10n_am_einvoice")
    if module == "mail" or "discuss" in lower_category:
        mapped.update({"l10n_am_ai", "l10n_am_oc"})
    if "import" in module or module == "base_import":
        mapped.add("l10n_am_external_finance")
    return sorted(mapped)


def decide_module(record: dict) -> tuple[str, str, bool]:
    module = record.get("module", "")
    category = record.get("category") or ""
    lower_category = category.lower()
    if not record.get("installable"):
        return (
            "not_installable_upstream",
            "Catalog for update tracking only; it is not addable in this upstream checkout.",
            False,
        )
    if module in CRITICAL_ANCHORS:
        return ("armenia_integrated_anchor", CRITICAL_ANCHORS[module]["action"], True)
    if module in REFERENCE_PATTERN_MODULES:
        return (
            "reference_localization_pattern",
            "Use as reference localization evidence; Armenia implementation remains in separate l10n_am modules.",
            False,
        )
    if record.get("is_l10n"):
        return (
            "foreign_localization_do_not_install_for_armenia",
            "Keep for upstream research only; it must not replace the Armenian chart/tax localization.",
            False,
        )
    if category_root(category) == "Hidden" or "hidden" in lower_category or "test" in lower_category:
        return (
            "technical_or_test_module",
            "Keep cataloged for completeness and dependency awareness; not a user-facing addable Armenia surface.",
            False,
        )
    if "payment provider" in lower_category or module.startswith("payment_"):
        return (
            "payment_provider_review_before_use",
            "Provider, bank, tax, and credential handling review required before enabling.",
            True,
        )
    if "edi" in lower_category or "_edi" in module or "ubl" in module:
        return (
            "statutory_edi_review_before_use",
            "Schema/API/legal review required before use with Armenian tax or e-invoice workflows.",
            True,
        )
    if "point of sale" in lower_category or module.startswith("point_of_sale") or "_pos" in module:
        return (
            "pos_fiscalization_review_before_use",
            "Future Armenia POS fiscalization and receipt review required before localized rollout.",
            True,
        )
    if "payroll" in lower_category or module.startswith("hr_payroll"):
        return (
            "statutory_hr_payroll_review_before_use",
            "Future Armenian payroll/statutory HR review required; outside current implemented localization scope.",
            True,
        )
    if category_root(category) == "Accounting" or module.startswith("account"):
        return (
            "accounting_module_review_with_armenia_chart",
            "Check compatibility with Armenian chart, tax mappings, e-invoice lane, and external-finance source-of-record mode before rollout.",
            True,
        )
    if record.get("application"):
        return (
            "standard_upstream_app_optional",
            "Keep upstream-only for now; add Armenia hooks later only when a real local requirement appears.",
            False,
        )
    return (
        "standard_upstream_support_module_optional",
        "Keep upstream-only for now; preserve separate updateability unless Armenia-specific behavior is required.",
        False,
    )


def module_decision_row(record: dict) -> dict:
    decision, recommended_action, requires_review = decide_module(record)
    mapped_custom = mapped_custom_modules(record)
    return {
        "module": record.get("module", ""),
        "display_name": record.get("display_name", ""),
        "domain": domain_from_record(record),
        "category": record.get("category", ""),
        "summary": clean_text(record.get("summary", "")),
        "depends": record.get("depends", []),
        "installable": bool(record.get("installable")),
        "application": bool(record.get("application")),
        "auto_install": record.get("auto_install", False),
        "is_l10n": bool(record.get("is_l10n")),
        "is_accounting_localization": bool(record.get("is_accounting_localization")),
        "decision": decision,
        "decision_description": DECISION_DESCRIPTIONS[decision],
        "requires_armenia_review_before_use": bool(requires_review),
        "mapped_custom_modules": mapped_custom,
        "recommended_action": recommended_action,
        "source_path": record.get("path", ""),
    }


def custom_area_decisions(custom_modules: list[dict]) -> list[dict]:
    by_name = {record.get("module"): record for record in custom_modules}
    rows = []
    for row in CUSTOM_AREA_ROWS:
        module = row["custom_module"]
        record = by_name.get(module) or {}
        rows.append({
            "custom_module": module,
            "present": bool(record),
            "area": row["area"],
            "upstream_anchors": list(row["upstream_anchors"]),
            "depends": record.get("depends", []),
            "path": record.get("path", ""),
            "decision": row["decision"],
        })
    return rows


def domain_decision_rows(decisions: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in decisions:
        grouped[row["domain"]].append(row)
    rows = []
    for domain, records in sorted(grouped.items()):
        bucket_counts = Counter(record["decision"] for record in records)
        rows.append({
            "domain": domain,
            "module_count": len(records),
            "installable_count": sum(1 for record in records if record["installable"]),
            "application_count": sum(1 for record in records if record["application"]),
            "review_required_count": sum(1 for record in records if record["requires_armenia_review_before_use"]),
            "decision_counts": dict(sorted(bucket_counts.items())),
            "sample_modules": sorted(record["module"] for record in records)[:12],
        })
    return rows


def high_risk_family_rows(decisions: list[dict]) -> list[dict]:
    rows = []
    for family, config in HIGH_RISK_FAMILIES.items():
        matched = [
            row
            for row in decisions
            if row["decision"] in config["matched_decisions"]
        ]
        rows.append({
            "family": family,
            "description": config["description"],
            "module_count": len(matched),
            "review_required_count": sum(1 for row in matched if row["requires_armenia_review_before_use"]),
            "sample_modules": sorted(row["module"] for row in matched)[:16],
        })
    return rows


def build_matrix(root: Path) -> dict:
    module_catalog_path = root / MODULE_CATALOG_PATH
    module_catalog = read_json(module_catalog_path)
    if module_catalog.get("_error"):
        return {
            "schema": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "root": str(root),
            "module_catalog_path": str(module_catalog_path),
            "matrix_status": "fail",
            "error": module_catalog["_error"],
            "summary": {},
            "gates": {"module_catalog_present": "fail"},
            "safety": {
                "read_only": True,
                "filesystem_only": True,
                "database_mutation": False,
                "module_install_or_upgrade": False,
                "network_call": False,
                "journal_posting": False,
                "model_call": False,
                "source_row_read": False,
                "credential_access": False,
                "private_finance_data_access": False,
            },
        }

    upstream_modules = module_catalog.get("upstream_modules") or []
    custom_modules = module_catalog.get("custom_modules") or []
    upstream_summary = (module_catalog.get("summary") or {}).get("upstream") or {}
    custom_summary = (module_catalog.get("summary") or {}).get("custom") or {}
    module_gates = module_catalog.get("gates") or {}
    decisions = [module_decision_row(record) for record in upstream_modules]
    decision_counts = Counter(row["decision"] for row in decisions)
    application_count = sum(1 for row in decisions if row["application"])
    installable_count = sum(1 for row in decisions if row["installable"])
    localization_count = sum(1 for row in decisions if row["is_l10n"])
    accounting_localization_count = sum(1 for row in decisions if row["is_accounting_localization"])
    review_required_count = sum(1 for row in decisions if row["requires_armenia_review_before_use"])
    custom_rows = custom_area_decisions(custom_modules)
    domain_rows = domain_decision_rows(decisions)
    high_risk_rows = high_risk_family_rows(decisions)
    decision_names = set(decision_counts)
    anchor_names = {row["module"] for row in decisions if row["decision"] == "armenia_integrated_anchor"}
    gates = {
        "module_catalog_present": "pass",
        "module_catalog_gates_pass": "pass" if module_gates and all(status == "pass" for status in module_gates.values()) else "fail",
        "all_upstream_modules_classified": "pass" if len(decisions) == int(upstream_summary.get("module_count", 0)) >= 600 else "fail",
        "installable_count_aligned": "pass" if installable_count == int(upstream_summary.get("installable_count", 0)) >= 640 else "fail",
        "application_count_aligned": "pass" if application_count == int(upstream_summary.get("application_count", 0)) >= 30 else "fail",
        "localization_count_aligned": "pass" if localization_count == int(upstream_summary.get("localization_count", 0)) >= 200 else "fail",
        "accounting_localization_count_aligned": "pass" if accounting_localization_count == int(upstream_summary.get("accounting_localization_count", 0)) >= 150 else "fail",
        "custom_area_rows_present": "pass" if len(custom_rows) == int(custom_summary.get("expected_module_count", 0)) == 9 and all(row["present"] for row in custom_rows) else "fail",
        "required_decision_buckets_present": "pass" if set(DECISION_DESCRIPTIONS).issubset(decision_names) else "fail",
        "critical_anchor_decisions_present": "pass" if set(CRITICAL_ANCHORS).issubset(anchor_names) else "fail",
        "high_risk_families_present": "pass" if all(row["module_count"] > 0 for row in high_risk_rows) else "fail",
        "armenia_chart_replacement_scope_preserved": "pass" if decision_counts.get("foreign_localization_do_not_install_for_armenia", 0) >= 200 and "account" in anchor_names else "fail",
        "community_rag_and_external_finance_anchors_present": "pass" if {"mail", "base_import"}.issubset(anchor_names) else "fail",
    }
    matrix_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "module_catalog_path": str(module_catalog_path),
        "source_module_catalog_generated_at": module_catalog.get("generated_at", ""),
        "source_git": module_catalog.get("git", {}),
        "matrix_status": matrix_status,
        "summary": {
            "upstream_module_count": len(decisions),
            "upstream_installable_count": installable_count,
            "upstream_application_count": application_count,
            "upstream_localization_count": localization_count,
            "upstream_accounting_localization_count": accounting_localization_count,
            "custom_module_count": int(custom_summary.get("module_count", 0)),
            "custom_expected_module_count": int(custom_summary.get("expected_module_count", 0)),
            "decision_bucket_count": len(decision_counts),
            "decision_counts": dict(sorted(decision_counts.items())),
            "review_required_module_count": review_required_count,
            "upstream_only_optional_count": (
                decision_counts.get("standard_upstream_app_optional", 0)
                + decision_counts.get("standard_upstream_support_module_optional", 0)
            ),
            "foreign_localization_not_for_armenia_count": decision_counts.get("foreign_localization_do_not_install_for_armenia", 0),
            "reference_localization_pattern_count": decision_counts.get("reference_localization_pattern", 0),
            "armenia_integrated_anchor_count": decision_counts.get("armenia_integrated_anchor", 0),
            "high_risk_family_count": len(high_risk_rows),
            "domain_count": len(domain_rows),
        },
        "decision_descriptions": DECISION_DESCRIPTIONS,
        "domain_decisions": domain_rows,
        "high_risk_families": high_risk_rows,
        "critical_anchor_decisions": [
            row for row in decisions if row["module"] in CRITICAL_ANCHORS
        ],
        "custom_area_decisions": custom_rows,
        "upstream_module_decisions": decisions,
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "database_mutation": False,
            "module_install_or_upgrade": False,
            "network_call": False,
            "journal_posting": False,
            "model_call": False,
            "source_row_read": False,
            "credential_access": False,
            "private_finance_data_access": False,
        },
    }


def render_markdown(matrix: dict) -> str:
    summary = matrix.get("summary") or {}
    lines = [
        "# Odoo Armenia Addable Module Decision Matrix",
        "",
        f"Generated: `{matrix.get('generated_at')}`",
        f"Schema: `{matrix.get('schema')}`",
        f"Status: `{matrix.get('matrix_status')}`",
        f"Source module catalog generated: `{matrix.get('source_module_catalog_generated_at') or 'missing'}`",
        "",
        "## Summary",
        "",
        f"- Upstream modules classified: `{summary.get('upstream_module_count', 0)}`",
        f"- Installable upstream modules: `{summary.get('upstream_installable_count', 0)}`",
        f"- Application modules: `{summary.get('upstream_application_count', 0)}`",
        f"- Localization modules: `{summary.get('upstream_localization_count', 0)}`",
        f"- Accounting localizations: `{summary.get('upstream_accounting_localization_count', 0)}`",
        f"- Armenia custom modules mapped: `{summary.get('custom_module_count', 0)}` / `{summary.get('custom_expected_module_count', 0)}`",
        f"- Decision buckets: `{summary.get('decision_bucket_count', 0)}`",
        f"- Review-required upstream modules: `{summary.get('review_required_module_count', 0)}`",
        f"- Upstream-only optional modules: `{summary.get('upstream_only_optional_count', 0)}`",
        "",
        "## Decision Buckets",
        "",
        "| Decision | Modules | Meaning |",
        "| --- | ---: | --- |",
    ]
    decision_counts = summary.get("decision_counts") or {}
    for decision, description in matrix.get("decision_descriptions", {}).items():
        lines.append(f"| `{decision}` | {decision_counts.get(decision, 0)} | {description} |")

    lines.extend([
        "",
        "## High-Risk Families",
        "",
        "| Family | Modules | Review Required | Sample Modules |",
        "| --- | ---: | ---: | --- |",
    ])
    for row in matrix.get("high_risk_families") or []:
        samples = ", ".join(f"`{module}`" for module in row["sample_modules"][:8]) or "-"
        lines.append(f"| `{row['family']}` | {row['module_count']} | {row['review_required_count']} | {samples} |")

    lines.extend([
        "",
        "## Domain Decisions",
        "",
        "| Domain | Modules | Installable | Apps | Review Required | Main Decisions | Sample Modules |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- |",
    ])
    for row in sorted(matrix.get("domain_decisions") or [], key=lambda item: (-item["module_count"], item["domain"])):
        decisions = ", ".join(f"`{key}`: {value}" for key, value in sorted(row["decision_counts"].items()))
        samples = ", ".join(f"`{module}`" for module in row["sample_modules"][:8]) or "-"
        lines.append(
            f"| {row['domain']} | {row['module_count']} | {row['installable_count']} | "
            f"{row['application_count']} | {row['review_required_count']} | {decisions} | {samples} |"
        )

    lines.extend([
        "",
        "## Armenia Custom Area Decisions",
        "",
        "| Custom Module | Present | Area | Upstream Anchors | Decision |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in matrix.get("custom_area_decisions") or []:
        anchors = ", ".join(f"`{module}`" for module in row["upstream_anchors"]) or "-"
        lines.append(
            f"| `{row['custom_module']}` | `{str(row['present']).lower()}` | `{row['area']}` | {anchors} | {row['decision']} |"
        )

    lines.extend([
        "",
        "## Critical Upstream Anchors",
        "",
        "| Module | Domain | Decision | Armenia Add-ons | Recommended Action |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in sorted(matrix.get("critical_anchor_decisions") or [], key=lambda item: item["module"]):
        mapped = ", ".join(f"`{module}`" for module in row["mapped_custom_modules"]) or "-"
        lines.append(
            f"| `{row['module']}` | {row['domain']} | `{row['decision']}` | {mapped} | {row['recommended_action']} |"
        )

    lines.extend([
        "",
        "## Full Upstream Module Decision Matrix",
        "",
        "| Module | Domain | Category | App | Installable | Decision | Armenia Add-ons | Review |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for row in matrix.get("upstream_module_decisions") or []:
        mapped = ", ".join(f"`{module}`" for module in row["mapped_custom_modules"]) or "-"
        lines.append(
            f"| `{row['module']}` | {row['domain']} | {row['category'] or '-'} | "
            f"`{str(row['application']).lower()}` | `{str(row['installable']).lower()}` | "
            f"`{row['decision']}` | {mapped} | `{str(row['requires_armenia_review_before_use']).lower()}` |"
        )

    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in (matrix.get("gates") or {}).items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only the generated module catalog JSON.",
        "- Does not install, upgrade, or query Odoo modules.",
        "- Does not mutate the database, post journals, read source rows, crawl websites, access credentials, or call models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    matrix = build_matrix(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(matrix, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(matrix)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if matrix.get("matrix_status") == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Build a read-only Odoo product-surface catalog for Armenia planning.

This catalog turns the raw upstream/custom module manifest inventory into a
reader-facing map of Odoo Community's addable product surface and the Armenia
modules that integrate with it. It does not install modules, query Odoo, or
mutate the database.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_product_surface_catalog.v1"
MODULE_CATALOG_PATH = Path("docs/odoo-armenia-module-catalog-latest.json")

PRODUCT_AREAS = (
    {
        "key": "accounting_localization",
        "label": "Accounting localization and Armenian chart",
        "upstream_modules": ("account",),
        "custom_modules": ("l10n_am",),
        "implementation_state": "development_ready_accountant_blocked",
        "armenia_scope": "Armenian numbered chart template, tax groups, fiscal positions, chart-load proof, and accountant approval packet.",
    },
    {
        "key": "tax_reporting",
        "label": "Tax reporting and audit-only returns",
        "upstream_modules": ("account",),
        "custom_modules": ("l10n_am_tax",),
        "implementation_state": "metadata_ready_cpa_blocked",
        "armenia_scope": "VAT, profit tax, and employee withholding mappings plus blocked audit-only return reports.",
    },
    {
        "key": "einvoice",
        "label": "Local e-invoice generation",
        "upstream_modules": ("account",),
        "custom_modules": ("l10n_am_einvoice",),
        "implementation_state": "local_generator_ready_src_blocked",
        "armenia_scope": "UBL/local XML generator and operator-upload lane with SRC/PKI/provider submission blocked.",
    },
    {
        "key": "external_source_of_record",
        "label": "External finance source of record",
        "upstream_modules": ("account", "base_import"),
        "custom_modules": ("l10n_am_external_finance",),
        "implementation_state": "development_ready_operator_blocked",
        "armenia_scope": "Daily TB/GL imports from Armenian software, 1C, UAE systems, or generic CSV/Excel without Odoo journal posting.",
    },
    {
        "key": "bank_import",
        "label": "Bank statement import lane",
        "upstream_modules": ("account",),
        "custom_modules": ("l10n_am_bank_import",),
        "implementation_state": "starter_profiles_ready",
        "armenia_scope": "CAMT.052, MT940, and CSV starter profiles aligned with the external-finance source-of-record model.",
    },
    {
        "key": "ai_copilot",
        "label": "AI copilot and Armenian RAG fallback",
        "upstream_modules": ("mail",),
        "custom_modules": ("l10n_am_ai",),
        "implementation_state": "metadata_ready_owner_legal_blocked",
        "armenia_scope": "Odoo paid-AI bridge metadata plus Community ATE-2/Tweeties Armenian RAG fallback, source approvals, and guardrail proofs.",
    },
    {
        "key": "operator_readiness",
        "label": "Operator and owner evidence workflow",
        "upstream_modules": ("mail",),
        "custom_modules": ("l10n_am_oc",),
        "implementation_state": "template_ready_operator_evidence_blocked",
        "armenia_scope": "Owner decision board, answer bundles, evidence handoff, and no-body/no-write readiness dashboards.",
    },
    {
        "key": "release_updateability",
        "label": "Release/updateability and demo proof",
        "upstream_modules": ("base",),
        "custom_modules": ("l10n_am_release", "l10n_am_demo"),
        "implementation_state": "snapshot_ready",
        "armenia_scope": "Release manifest snapshots and cross-module demo runner kept separate from upstream Odoo.",
    },
    {
        "key": "sales_pos_inventory_purchase_mrp",
        "label": "Sales, POS, inventory, purchase, and manufacturing",
        "upstream_modules": ("sale_management", "point_of_sale", "stock", "purchase", "mrp"),
        "custom_modules": (),
        "implementation_state": "upstream_cataloged_no_custom_hook",
        "armenia_scope": "Upstream Community apps are cataloged; Armenia hooks currently flow through accounting/tax/external-finance surfaces.",
    },
    {
        "key": "website_ecommerce",
        "label": "Website, eCommerce, events, and eLearning",
        "upstream_modules": ("website", "website_sale", "website_event", "website_slides"),
        "custom_modules": (),
        "implementation_state": "upstream_cataloged_no_custom_hook",
        "armenia_scope": "Upstream Community apps are cataloged for later localization impact review; no Armenia-specific module yet.",
    },
    {
        "key": "hr_productivity",
        "label": "HR and productivity",
        "upstream_modules": ("hr", "hr_expense", "calendar", "project", "mail"),
        "custom_modules": (),
        "implementation_state": "upstream_cataloged_no_custom_hook",
        "armenia_scope": "Upstream Community apps are cataloged; payroll/HR statutory localization is outside the current implemented Odoo slice.",
    },
)


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_error": str(exc)}


def category_root(category: str) -> str:
    if not category:
        return "Uncategorized"
    return category.split("/", 1)[0] or "Uncategorized"


def module_brief(record: dict) -> dict:
    return {
        "module": record["module"],
        "display_name": record.get("display_name", ""),
        "category": record.get("category", ""),
        "summary": record.get("summary", ""),
        "depends": record.get("depends", []),
        "installable": bool(record.get("installable")),
        "application": bool(record.get("application")),
        "is_l10n": bool(record.get("is_l10n")),
        "is_accounting_localization": bool(record.get("is_accounting_localization")),
        "path": record.get("path", ""),
    }


def business_domain_rows(upstream_modules: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in upstream_modules:
        grouped[category_root(record.get("category", ""))].append(record)
    rows = []
    for domain, records in sorted(grouped.items()):
        rows.append({
            "domain": domain,
            "module_count": len(records),
            "installable_count": sum(1 for record in records if record.get("installable")),
            "application_count": sum(1 for record in records if record.get("application")),
            "localization_count": sum(1 for record in records if record.get("is_l10n")),
            "accounting_localization_count": sum(1 for record in records if record.get("is_accounting_localization")),
            "sample_modules": sorted(record["module"] for record in records)[:12],
        })
    return rows


def build_product_areas(upstream_by_name: dict[str, dict], custom_by_name: dict[str, dict]) -> list[dict]:
    rows = []
    for area in PRODUCT_AREAS:
        upstream_modules = [upstream_by_name.get(module) for module in area["upstream_modules"]]
        custom_modules = [custom_by_name.get(module) for module in area["custom_modules"]]
        missing_upstream = [
            module
            for module, record in zip(area["upstream_modules"], upstream_modules, strict=False)
            if record is None
        ]
        missing_custom = [
            module
            for module, record in zip(area["custom_modules"], custom_modules, strict=False)
            if record is None
        ]
        rows.append({
            "key": area["key"],
            "label": area["label"],
            "implementation_state": area["implementation_state"],
            "armenia_scope": area["armenia_scope"],
            "upstream_modules": [module_brief(record) for record in upstream_modules if record],
            "custom_modules": [module_brief(record) for record in custom_modules if record],
            "missing_upstream_modules": missing_upstream,
            "missing_custom_modules": missing_custom,
            "ready": not missing_upstream and not missing_custom,
        })
    return rows


def module_name_has_ai_token(module_name: str) -> bool:
    tokens = [token for token in module_name.lower().replace("-", "_").split("_") if token]
    return any(token in {"ai", "llm", "agent", "copilot"} for token in tokens)


def ai_gap_summary(upstream_by_name: dict[str, dict], custom_by_name: dict[str, dict]) -> dict:
    native_ai_modules = [
        module_brief(record)
        for record in upstream_by_name.values()
        if module_name_has_ai_token(record.get("module", ""))
    ]
    return {
        "community_native_ai_named_module_count": len(native_ai_modules),
        "community_native_ai_named_modules": native_ai_modules,
        "mail_present": "mail" in upstream_by_name,
        "custom_ai_module_present": "l10n_am_ai" in custom_by_name,
        "enterprise_ai_not_in_community_catalog": not native_ai_modules,
        "fallback_required_when_enterprise_ai_unavailable": True,
        "fallback_custom_module": "l10n_am_ai",
        "fallback_embedding_model": "Metric-AI/armenian-text-embeddings-2-base",
        "fallback_generation_model": "Tweeties/tweety-7b-armenian-v24a",
        "rag_source_domains": ["accountant.am", "arlis.am", "datalex.am", "petekamutner.am"],
    }


def build_catalog(root: Path) -> dict:
    module_catalog_path = root / MODULE_CATALOG_PATH
    module_catalog = read_json(module_catalog_path)
    if module_catalog.get("_error"):
        return {
            "schema": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "root": str(root),
            "module_catalog_path": str(module_catalog_path),
            "catalog_status": "fail",
            "error": module_catalog["_error"],
            "summary": {},
            "gates": {"module_catalog_present": "fail"},
            "safety": {
                "read_only": True,
                "database_mutation": False,
                "module_install_or_upgrade": False,
                "network_call": False,
                "journal_posting": False,
            },
        }

    upstream_modules = module_catalog.get("upstream_modules") or []
    custom_modules = module_catalog.get("custom_modules") or []
    upstream_by_name = {record["module"]: record for record in upstream_modules}
    custom_by_name = {record["module"]: record for record in custom_modules}
    applications = sorted(
        [module_brief(record) for record in upstream_modules if record.get("application")],
        key=lambda record: (record["category"], record["module"]),
    )
    business_domains = business_domain_rows(upstream_modules)
    product_areas = build_product_areas(upstream_by_name, custom_by_name)
    module_gates = module_catalog.get("gates") or {}
    upstream_summary = (module_catalog.get("summary") or {}).get("upstream") or {}
    custom_summary = (module_catalog.get("summary") or {}).get("custom") or {}
    domain_counter = Counter(category_root(record.get("category", "")) for record in upstream_modules)
    accounting_anchor_count = sum(
        1
        for area in product_areas
        if area["custom_modules"] and any(module["module"] == "account" for module in area["upstream_modules"])
    )
    ai_gap = ai_gap_summary(upstream_by_name, custom_by_name)
    gates = {
        "module_catalog_present": "pass",
        "module_catalog_gates_pass": "pass" if module_gates and all(status == "pass" for status in module_gates.values()) else "fail",
        "application_inventory_present": "pass" if len(applications) >= 30 else "fail",
        "domain_inventory_present": "pass" if len(domain_counter) >= 8 else "fail",
        "localization_inventory_present": "pass" if int(upstream_summary.get("localization_count", 0)) >= 200 else "fail",
        "accounting_localization_inventory_present": "pass" if int(upstream_summary.get("accounting_localization_count", 0)) >= 150 else "fail",
        "armenia_custom_surface_present": "pass" if int(custom_summary.get("module_count", 0)) == int(custom_summary.get("expected_module_count", 0)) == 9 else "fail",
        "armenia_product_areas_ready": "pass" if all(area["ready"] for area in product_areas if area["custom_modules"]) else "fail",
        "critical_upstream_anchors_present": "pass" if all(module in upstream_by_name for module in ("account", "base_import", "mail", "sale_management", "point_of_sale", "stock", "purchase", "mrp", "website", "website_sale", "hr", "project")) else "fail",
        "accounting_anchor_map_present": "pass" if accounting_anchor_count >= 5 else "fail",
        "ai_community_gap_recorded": "pass" if ai_gap["enterprise_ai_not_in_community_catalog"] and ai_gap["custom_ai_module_present"] else "fail",
    }
    catalog_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "module_catalog_path": str(module_catalog_path),
        "source_module_catalog_generated_at": module_catalog.get("generated_at", ""),
        "source_git": module_catalog.get("git", {}),
        "catalog_status": catalog_status,
        "summary": {
            "upstream_module_count": int(upstream_summary.get("module_count", 0)),
            "upstream_installable_count": int(upstream_summary.get("installable_count", 0)),
            "upstream_application_count": len(applications),
            "business_domain_count": len(domain_counter),
            "upstream_localization_count": int(upstream_summary.get("localization_count", 0)),
            "upstream_accounting_localization_count": int(upstream_summary.get("accounting_localization_count", 0)),
            "upstream_account_template_csv_count": int(upstream_summary.get("account_template_csv_count", 0)),
            "upstream_tax_report_data_count": int(upstream_summary.get("tax_report_data_count", 0)),
            "custom_module_count": int(custom_summary.get("module_count", 0)),
            "custom_expected_module_count": int(custom_summary.get("expected_module_count", 0)),
            "product_area_count": len(product_areas),
            "custom_product_area_count": sum(1 for area in product_areas if area["custom_modules"]),
            "ready_custom_product_area_count": sum(1 for area in product_areas if area["custom_modules"] and area["ready"]),
            "accounting_anchor_area_count": accounting_anchor_count,
            "community_native_ai_named_module_count": ai_gap["community_native_ai_named_module_count"],
        },
        "business_domains": business_domains,
        "application_modules": applications,
        "product_areas": product_areas,
        "ai_gap": ai_gap,
        "gates": gates,
        "safety": {
            "read_only": True,
            "database_mutation": False,
            "module_install_or_upgrade": False,
            "network_call": False,
            "journal_posting": False,
            "source_row_read": False,
            "model_call": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog.get("summary") or {}
    lines = [
        "# Odoo Armenia Product Surface Catalog",
        "",
        f"Generated: `{catalog.get('generated_at')}`",
        f"Schema: `{catalog.get('schema')}`",
        f"Status: `{catalog.get('catalog_status')}`",
        f"Source module catalog generated: `{catalog.get('source_module_catalog_generated_at') or 'missing'}`",
        "",
        "## Summary",
        "",
        f"- Upstream modules scanned: `{summary.get('upstream_module_count', 0)}`",
        f"- Installable upstream modules: `{summary.get('upstream_installable_count', 0)}`",
        f"- Application modules: `{summary.get('upstream_application_count', 0)}`",
        f"- Product domains: `{summary.get('business_domain_count', 0)}`",
        f"- Localization modules: `{summary.get('upstream_localization_count', 0)}`",
        f"- Accounting localizations: `{summary.get('upstream_accounting_localization_count', 0)}`",
        f"- Armenia custom modules: `{summary.get('custom_module_count', 0)}` / `{summary.get('custom_expected_module_count', 0)}`",
        f"- Armenia custom product areas ready: `{summary.get('ready_custom_product_area_count', 0)}` / `{summary.get('custom_product_area_count', 0)}`",
        "",
        "## Product Domains",
        "",
        "| Domain | Modules | Installable | Apps | Localizations | Accounting Localizations | Sample Modules |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in sorted(catalog.get("business_domains") or [], key=lambda item: (-item["module_count"], item["domain"])):
        samples = ", ".join(f"`{module}`" for module in row["sample_modules"][:6])
        lines.append(
            f"| {row['domain']} | {row['module_count']} | {row['installable_count']} | "
            f"{row['application_count']} | {row['localization_count']} | "
            f"{row['accounting_localization_count']} | {samples} |"
        )

    lines.extend([
        "",
        "## Application Modules",
        "",
        "| Module | App | Domain | Depends |",
        "| --- | --- | --- | --- |",
    ])
    for record in catalog.get("application_modules") or []:
        lines.append(
            f"| `{record['module']}` | {record['display_name']} | {record['category'] or '-'} | "
            f"{', '.join(record['depends']) or '-'} |"
        )

    lines.extend([
        "",
        "## Armenia Product-Area Map",
        "",
        "| Area | State | Upstream Anchors | Armenia Add-ons | Ready | Scope |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for area in catalog.get("product_areas") or []:
        upstream = ", ".join(f"`{record['module']}`" for record in area["upstream_modules"]) or "-"
        custom = ", ".join(f"`{record['module']}`" for record in area["custom_modules"]) or "-"
        lines.append(
            f"| {area['label']} | `{area['implementation_state']}` | {upstream} | {custom} | "
            f"`{str(area['ready']).lower()}` | {area['armenia_scope']} |"
        )

    ai_gap = catalog.get("ai_gap") or {}
    lines.extend([
        "",
        "## AI Gap",
        "",
        f"- Community native AI-named modules in the scanned upstream catalog: `{ai_gap.get('community_native_ai_named_module_count', 0)}`",
        f"- `mail` anchor present: `{str(ai_gap.get('mail_present')).lower()}`",
        f"- Custom fallback module present: `{str(ai_gap.get('custom_ai_module_present')).lower()}`",
        f"- Fallback embedding model: `{ai_gap.get('fallback_embedding_model')}`",
        f"- Fallback generation model: `{ai_gap.get('fallback_generation_model')}`",
        f"- RAG domains: `{', '.join(ai_gap.get('rag_source_domains') or [])}`",
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in (catalog.get("gates") or {}).items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only the generated module catalog JSON.",
        "- Does not install, upgrade, or query Odoo modules.",
        "- Does not mutate the database, post journals, read source rows, crawl websites, or call models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    catalog = build_catalog(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(catalog), encoding="utf-8")
    print(render_markdown(catalog))
    return 0 if catalog.get("catalog_status") == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

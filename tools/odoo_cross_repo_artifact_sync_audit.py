#!/usr/bin/env python3
"""Audit Odoo Armenia generated artifacts and cross-repo sync evidence.

This is the read-only implementation of the GitHub product-research backlog
item `cross_repo_sync_and_artifact_sweeps`. It checks that the public generated
artifact set is paired, parseable, and wired to the sync checker, and that the
localization remains split into separate add-ons next to upstream Odoo.
"""

from __future__ import annotations

import argparse
import ast
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_cross_repo_artifact_sync_audit.v1"
SELF_JSON_NAME = "odoo-armenia-cross-repo-artifact-sync-audit-latest.json"
PRODUCT_RESEARCH_RECOMMENDATION_ID = "cross_repo_sync_and_artifact_sweeps"

EXPECTED_CUSTOM_MODULES = (
    "l10n_am",
    "l10n_am_tax",
    "l10n_am_einvoice",
    "l10n_am_external_finance",
    "l10n_am_bank_import",
    "l10n_am_ai",
    "l10n_am_oc",
    "l10n_am_release",
    "l10n_am_demo",
)

REQUIRED_ARTIFACTS = (
    ("upstream", "odoo-armenia-upstream-release-channel-latest", "tools/odoo_upstream_release_channel.py", "odoo_release_channel_gate"),
    ("upstream", "odoo-armenia-module-catalog-latest", "tools/odoo_module_catalog.py", "odoo_module_catalog_gate"),
    ("upstream", "odoo-armenia-product-surface-catalog-latest", "tools/odoo_product_surface_catalog.py", "odoo_product_surface_catalog_gate"),
    ("upstream", "odoo-armenia-addable-module-decision-matrix-latest", "tools/odoo_addable_module_decision_matrix.py", "odoo_addable_module_decision_matrix_gate"),
    ("localization_patterns", "odoo-armenia-reference-localization-catalog-latest", "tools/odoo_reference_localization_catalog.py", "reference_localization_catalog_gate"),
    ("github_product_research", "odoo-armenia-github-product-research-catalog-latest", "tools/odoo_github_product_research_catalog.py", "github_product_research_catalog_gate"),
    ("github_product_research", "odoo-armenia-hayhashvapah-github-live-discovery-latest", "tools/odoo_hayhashvapah_github_live_discovery.py", "hayhashvapah_github_live_discovery_gate"),
    ("chart", "odoo-armenia-chart-replacement-review-package-latest", "tools/odoo_chart_replacement_review_package.py", "chart_replacement_review_package_gate"),
    ("tax_einvoice", "odoo-armenia-tax-einvoice-review-package-latest", "tools/odoo_tax_einvoice_review_package.py", "tax_einvoice_review_package_gate"),
    ("tax_einvoice", "odoo-armenia-hayhashvapah-mcp-connector-catalog-latest", "tools/odoo_hayhashvapah_mcp_connector_catalog.py", "hayhashvapah_mcp_connector_catalog_gate"),
    ("tax_einvoice", "odoo-armenia-hayhashvapah-contract-review-request-latest", "tools/odoo_hayhashvapah_contract_review_request_packet.py", "hayhashvapah_contract_review_request_gate"),
    ("ai", "odoo-armenia-ai-hf-model-catalog-latest", "tools/odoo_ai_hf_model_catalog.py", "ai_hf_model_catalog_gate"),
    ("ai", "odoo-armenia-ai-bridge-fallback-catalog-latest", "tools/odoo_ai_bridge_fallback_catalog.py", "ai_bridge_fallback_catalog_gate"),
    ("external_finance", "odoo-armenia-external-source-adapter-catalog-latest", "tools/odoo_external_source_adapter_catalog.py", "external_finance_source_adapter_catalog_gate"),
    ("external_finance", "odoo-armenia-external-source-of-record-catalog-latest", "tools/odoo_external_source_of_record_catalog.py", "external_finance_source_of_record_catalog_gate"),
    ("external_finance", "odoo-armenia-external-finance-reporting-blueprint-latest", "tools/odoo_external_finance_reporting_blueprint.py", "external_finance_reporting_blueprint_gate"),
    ("private_evidence", "odoo-armenia-private-evidence-workspace-manifest-latest", "tools/odoo_private_evidence_workspace_manifest.py", "private_evidence_workspace_manifest_gate"),
    ("private_evidence", "odoo-armenia-remaining-blocker-resolution-packet-latest", "tools/odoo_remaining_blocker_resolution_packet.py", "remaining_blocker_resolution_packet_gate"),
    ("completion", "odoo-armenia-goal-readiness-audit-packet-latest", "tools/odoo_goal_readiness_audit_packet.py", "goal_readiness_audit_packet_gate"),
    ("completion", "odoo-armenia-objective-completion-gap-audit-latest", "tools/odoo_objective_completion_gap_audit.py", "objective_completion_gap_audit_gate"),
    ("completion", "odoo-armenia-production-cutover-rehearsal-latest", "tools/odoo_production_cutover_rehearsal_packet.py", "production_cutover_rehearsal_packet_gate"),
    ("completion", "odoo-armenia-goal-recommended-answer-synthesis-latest", "tools/odoo_goal_recommended_answer_synthesis.py", "goal_recommended_answer_synthesis_gate"),
)

SAFETY = {
    "filesystem_only": True,
    "metadata_only": True,
    "network_required": False,
    "reads_private_source": False,
    "reads_private_tb_gl": False,
    "stores_source_rows": False,
    "stores_amounts": False,
    "stores_credentials": False,
    "clones_repositories": False,
    "copies_external_code": False,
    "mutates_odoo_records": False,
    "loads_chart": False,
    "imports_files": False,
    "posts_journals": False,
    "connects_to_mcp": False,
    "connects_to_taxservice": False,
    "crawls_sources": False,
    "indexes_sources": False,
    "calls_ai_models": False,
    "clears_owner_gates": False,
}


def read_json(path: Path) -> tuple[dict, str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except Exception as exc:  # pragma: no cover - surfaced in generated packet
        return {}, str(exc)


def payload_schema(payload: dict) -> str:
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, dict) and data.get("schema"):
        return str(data.get("schema") or "")
    if isinstance(payload, dict) and payload.get("schema"):
        return str(payload.get("schema") or "")
    return ""


def parse_manifest(path: Path) -> tuple[dict, str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        value = ast.literal_eval(tree.body[0].value)
        if isinstance(value, dict):
            return value, ""
        return {}, "manifest is not a dictionary"
    except Exception as exc:  # pragma: no cover - surfaced in generated packet
        return {}, str(exc)


def collect_custom_modules(root: Path) -> list[dict]:
    rows = []
    for module in EXPECTED_CUSTOM_MODULES:
        manifest_path = root / "custom-addons" / module / "__manifest__.py"
        manifest, error = parse_manifest(manifest_path)
        version = str(manifest.get("version") or "")
        depends = list(manifest.get("depends") or [])
        rows.append({
            "module": module,
            "manifest": str(manifest_path.relative_to(root)),
            "exists": manifest_path.exists(),
            "parse_ok": not error,
            "error": error,
            "version": version,
            "manifest_version_present": bool(version),
            "depends": depends,
            "depends_count": len(depends),
        })
    return rows


def collect_latest_artifacts(root: Path, sync_code: str) -> list[dict]:
    rows = []
    for json_path in sorted((root / "docs").glob("odoo-armenia-*-latest.json")):
        if json_path.name == SELF_JSON_NAME:
            continue
        md_path = json_path.with_suffix(".md")
        payload, error = read_json(json_path)
        rows.append({
            "artifact": json_path.name,
            "markdown": md_path.name,
            "json_exists": json_path.exists(),
            "markdown_exists": md_path.exists(),
            "json_parse_ok": not error,
            "json_error": error,
            "schema": payload_schema(payload),
            "declared_in_sync_checker": json_path.name in sync_code,
        })
    return rows


def collect_required_artifacts(root: Path, sync_code: str) -> list[dict]:
    rows = []
    docs_dir = root / "docs"
    for area, stem, tool, gate in REQUIRED_ARTIFACTS:
        json_path = docs_dir / f"{stem}.json"
        md_path = docs_dir / f"{stem}.md"
        tool_path = root / tool
        payload, error = read_json(json_path)
        rows.append({
            "area": area,
            "artifact": json_path.name,
            "markdown": md_path.name,
            "tool": tool,
            "gate": gate,
            "json_exists": json_path.exists(),
            "markdown_exists": md_path.exists(),
            "tool_exists": tool_path.exists(),
            "json_parse_ok": not error,
            "json_error": error,
            "schema": payload_schema(payload),
            "gate_declared": gate in sync_code,
            "artifact_declared": json_path.name in sync_code,
            "ready": (
                json_path.exists()
                and md_path.exists()
                and tool_path.exists()
                and not error
                and gate in sync_code
                and json_path.name in sync_code
            ),
        })
    return rows


def collect_product_research(root: Path, sync_code: str) -> dict:
    catalog_path = root / "docs" / "odoo-armenia-github-product-research-catalog-latest.json"
    catalog, catalog_error = read_json(catalog_path)
    catalog_data = catalog.get("data") or catalog
    recommendations = catalog_data.get("fine_tuning_recommendations") or []
    catalog_row = next(
        (row for row in recommendations if row.get("id") == PRODUCT_RESEARCH_RECOMMENDATION_ID),
        {},
    )

    backlog_path = root / "custom-addons" / "l10n_am_oc" / "data" / "github_product_research_backlog.xml"
    backlog_row = {}
    backlog_error = ""
    try:
        tree = ET.parse(backlog_path)
        for record in tree.findall(".//record"):
            fields = {
                field.attrib.get("name", ""): field.text or ""
                for field in record.findall("field")
            }
            if fields.get("key") == PRODUCT_RESEARCH_RECOMMENDATION_ID:
                backlog_row = {
                    "record_id": record.attrib.get("id") or "",
                    "key": fields.get("key", ""),
                    "research_status": fields.get("research_status", ""),
                    "implementation_lane": fields.get("implementation_lane", ""),
                    "target_module_text": fields.get("target_module_text", ""),
                    "metadata_only": fields.get("metadata_only", "") == "1",
                    "review_only": fields.get("review_only", "") == "1",
                    "development_candidate": fields.get("development_candidate", "") == "1",
                }
                break
    except Exception as exc:  # pragma: no cover - surfaced in generated packet
        backlog_error = str(exc)

    return {
        "recommendation_id": PRODUCT_RESEARCH_RECOMMENDATION_ID,
        "catalog_path": str(catalog_path.relative_to(root)),
        "catalog_parse_ok": not catalog_error,
        "catalog_error": catalog_error,
        "catalog_row_present": bool(catalog_row),
        "catalog_status": catalog_row.get("status", ""),
        "catalog_priority": catalog_row.get("priority", ""),
        "catalog_target_modules": catalog_row.get("target_modules", []),
        "catalog_safe_next_action": catalog_row.get("safe_next_action", ""),
        "backlog_path": str(backlog_path.relative_to(root)),
        "backlog_parse_ok": not backlog_error,
        "backlog_error": backlog_error,
        "backlog_row_present": bool(backlog_row),
        "backlog_record_id": backlog_row.get("record_id", ""),
        "backlog_research_status": backlog_row.get("research_status", ""),
        "backlog_implementation_lane": backlog_row.get("implementation_lane", ""),
        "backlog_target_module_text": backlog_row.get("target_module_text", ""),
        "backlog_metadata_only": bool(backlog_row.get("metadata_only")),
        "backlog_review_only": bool(backlog_row.get("review_only")),
        "backlog_development_candidate": bool(backlog_row.get("development_candidate")),
        "sync_checker_declares_self_gate": "cross_repo_artifact_sync_audit_gate" in sync_code,
    }


def build_audit(root: Path | None = None) -> dict:
    root = (root or Path(__file__).resolve().parents[1]).resolve()
    sync_checker_path = root / "tools" / "odoo_armenia_sync_check.py"
    sync_code = sync_checker_path.read_text(encoding="utf-8") if sync_checker_path.exists() else ""

    custom_modules = collect_custom_modules(root)
    latest_artifacts = collect_latest_artifacts(root, sync_code)
    required_artifacts = collect_required_artifacts(root, sync_code)
    product_research = collect_product_research(root, sync_code)

    latest_json_count = len(latest_artifacts)
    latest_markdown_pair_count = sum(1 for row in latest_artifacts if row["markdown_exists"])
    latest_parse_ok_count = sum(1 for row in latest_artifacts if row["json_parse_ok"])
    latest_sync_declared_count = sum(1 for row in latest_artifacts if row["declared_in_sync_checker"])
    required_artifact_count = len(required_artifacts)
    required_ready_count = sum(1 for row in required_artifacts if row["ready"])
    custom_ready_count = sum(
        1
        for row in custom_modules
        if row["exists"] and row["parse_ok"] and row["manifest_version_present"]
    )
    safety_matches = (
        SAFETY["filesystem_only"]
        and SAFETY["metadata_only"]
        and not any(bool(value) for key, value in SAFETY.items() if key not in {"filesystem_only", "metadata_only"})
    )
    product_research_ready = (
        product_research["catalog_parse_ok"]
        and product_research["catalog_row_present"]
        and product_research["catalog_status"] == "development_candidate"
        and {"l10n_am_release", "tools"}.issubset(set(product_research["catalog_target_modules"]))
        and product_research["backlog_parse_ok"]
        and product_research["backlog_row_present"]
        and product_research["backlog_research_status"] == "development_candidate"
        and product_research["backlog_metadata_only"]
        and product_research["backlog_review_only"]
        and product_research["backlog_development_candidate"]
        and product_research["sync_checker_declares_self_gate"]
    )
    audit_status = "pass" if (
        latest_json_count >= 80
        and latest_json_count == latest_markdown_pair_count
        and latest_json_count == latest_parse_ok_count
        and latest_sync_declared_count >= latest_json_count - 1
        and required_ready_count == required_artifact_count
        and custom_ready_count == len(EXPECTED_CUSTOM_MODULES)
        and product_research_ready
        and safety_matches
    ) else "fail"

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "audit_status": audit_status,
        "source": "filesystem-only generated artifact, sync-checker, manifest, and product-research backlog audit",
        "summary": {
            "latest_json_artifact_count": latest_json_count,
            "latest_markdown_pair_count": latest_markdown_pair_count,
            "latest_json_parse_ok_count": latest_parse_ok_count,
            "latest_sync_checker_declared_count": latest_sync_declared_count,
            "required_artifact_count": required_artifact_count,
            "required_artifact_ready_count": required_ready_count,
            "custom_module_count": len(custom_modules),
            "custom_module_ready_count": custom_ready_count,
            "product_research_catalog_row_present": product_research["catalog_row_present"],
            "product_research_backlog_row_present": product_research["backlog_row_present"],
            "product_research_ready": product_research_ready,
            "sync_checker_self_gate_declared": product_research["sync_checker_declares_self_gate"],
            "safety_matches": safety_matches,
        },
        "custom_modules": custom_modules,
        "latest_artifacts": latest_artifacts,
        "required_artifacts": required_artifacts,
        "product_research": product_research,
        "safety": SAFETY,
    }


def render_markdown(audit: dict) -> str:
    summary = audit["summary"]
    lines = [
        "# Odoo Armenia Cross-Repo Artifact Sync Audit",
        "",
        f"Generated: `{audit['generated_at']}`",
        f"Status: `{audit['audit_status']}`",
        "",
        "## Summary",
        "",
        f"- Latest JSON artifacts: `{summary['latest_json_artifact_count']}`.",
        f"- Markdown pairs: `{summary['latest_markdown_pair_count']}` / `{summary['latest_json_artifact_count']}`.",
        f"- Parseable JSON artifacts: `{summary['latest_json_parse_ok_count']}` / `{summary['latest_json_artifact_count']}`.",
        f"- Sync-checker-declared latest artifacts: `{summary['latest_sync_checker_declared_count']}` / `{summary['latest_json_artifact_count']}`.",
        f"- Required artifacts ready: `{summary['required_artifact_ready_count']}` / `{summary['required_artifact_count']}`.",
        f"- Custom modules ready: `{summary['custom_module_ready_count']}` / `{summary['custom_module_count']}`.",
        f"- Product-research sweep row ready: `{summary['product_research_ready']}`.",
        f"- Safety matches: `{summary['safety_matches']}`.",
        "",
        "## Required Artifacts",
        "",
        "| Area | Artifact | Tool | Gate | Ready |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in audit["required_artifacts"]:
        lines.append(
            f"| `{row['area']}` | `{row['artifact']}` | `{row['tool']}` | `{row['gate']}` | `{row['ready']}` |"
        )
    lines.extend([
        "",
        "## Custom Modules",
        "",
        "| Module | Version | Depends | Ready |",
        "| --- | --- | --- | --- |",
    ])
    for row in audit["custom_modules"]:
        ready = row["exists"] and row["parse_ok"] and row["manifest_version_present"]
        lines.append(f"| `{row['module']}` | `{row['version']}` | `{row['depends_count']}` | `{ready}` |")
    product = audit["product_research"]
    lines.extend([
        "",
        "## Product Research Bridge",
        "",
        f"- Recommendation: `{product['recommendation_id']}`.",
        f"- Catalog row present: `{product['catalog_row_present']}` with status `{product['catalog_status'] or 'none'}`.",
        f"- Backlog row present: `{product['backlog_row_present']}` with status `{product['backlog_research_status'] or 'none'}`.",
        f"- Sync checker declares this gate: `{product['sync_checker_declares_self_gate']}`.",
        "",
        "## Safety",
        "",
    ])
    for key, value in audit["safety"].items():
        lines.append(f"- `{key}`: `{value}`")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    audit = build_audit(args.root)
    markdown = render_markdown(audit)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if audit["audit_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

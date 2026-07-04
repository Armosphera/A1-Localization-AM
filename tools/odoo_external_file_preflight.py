#!/usr/bin/env python3
"""Build a metadata-only preflight for external TB/GL source-file headers.

This tool mirrors the header matching contract used by the Odoo import
wizards. It does not read source rows, create Odoo records, import batches, or
post journals. Its purpose is to prove that the starter headers generated for
each supported source family remain structurally compatible with the parser.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


MODEL_PY = "custom-addons/l10n_am_external_finance/models/external_finance.py"
ONBOARDING_PACKAGE_XML = "custom-addons/l10n_am_external_finance/data/source_onboarding_packages.xml"
SCHEMA_VERSION = "odoo_armenia_external_file_header_preflight.v1"
IMPORT_KINDS = ("trial_balance", "general_ledger")
TB_AMOUNT_FIELDS = ("period_debit", "period_credit", "closing_debit", "closing_credit")
GL_AMOUNT_FIELDS = ("debit", "credit")


def normalize_header(header: str) -> str:
    normalized = re.sub(r"[^\w]+", "_", str(header or "").strip().casefold(), flags=re.UNICODE)
    return normalized.strip("_")


def load_literal_constant(path: Path, name: str):
    module = ast.parse(path.read_text(encoding="utf-8"))
    for node in module.body:
        if not isinstance(node, ast.Assign):
            continue
        if any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(f"Could not find literal constant {name!r} in {path}")


def xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    return (field.text or "").strip() if field is not None and field.text else ""


def load_onboarding_packages(path: Path) -> list[dict]:
    tree = ET.parse(path)
    packages = []
    for record in tree.findall(".//record[@model='l10n_am.external.onboarding.package']"):
        packages.append({
            "xml_id": record.attrib.get("id", ""),
            "name": xml_field(record, "name"),
            "source_family": xml_field(record, "source_family"),
            "import_mode": xml_field(record, "import_mode"),
        })
    return sorted(packages, key=lambda package: package["source_family"])


def merged_aliases(base_aliases: dict, family_aliases: dict, source_family: str, import_kind: str) -> dict:
    aliases_by_field = {}
    sources = [
        base_aliases.get(import_kind, {}),
        family_aliases.get(source_family, {}).get(import_kind, {}),
    ]
    for source in sources:
        for field, aliases in source.items():
            target = aliases_by_field.setdefault(field, [])
            seen = {normalize_header(alias) for alias in target}
            for alias in aliases:
                normalized = normalize_header(alias)
                if normalized and normalized not in seen:
                    target.append(alias)
                    seen.add(normalized)
    return aliases_by_field


def starter_headers(base_aliases: dict, family_aliases: dict, source_family: str, import_kind: str) -> list[str]:
    headers = []
    family_kind_aliases = family_aliases.get(source_family, {}).get(import_kind, {})
    for field in base_aliases.get(import_kind, {}):
        candidates = family_kind_aliases.get(field) or base_aliases[import_kind].get(field, [])
        if candidates:
            headers.append(candidates[0])
    return headers


def analyze_headers(
    headers: list[str],
    base_aliases: dict,
    family_aliases: dict,
    source_family: str,
    import_kind: str,
) -> dict:
    aliases = merged_aliases(base_aliases, family_aliases, source_family, import_kind)
    expected_fields = list(base_aliases.get(import_kind, {}))
    alias_to_field = {}
    for field, field_aliases in aliases.items():
        for alias in field_aliases:
            normalized = normalize_header(alias)
            alias_to_field.setdefault(normalized, set()).add(field)

    normalized_headers = {}
    for header in headers:
        normalized_headers.setdefault(normalize_header(header), []).append(header)

    field_matches = {field: [] for field in expected_fields}
    for field in expected_fields:
        for alias in aliases.get(field, []):
            normalized_alias = normalize_header(alias)
            if normalized_alias in normalized_headers:
                field_matches[field].append(normalized_headers[normalized_alias][0])
                break

    selected_header_to_fields = {}
    for field, matched_headers in field_matches.items():
        for matched_header in matched_headers:
            selected_header_to_fields.setdefault(matched_header, []).append(field)

    header_matches = []
    unknown_headers = []
    alias_ambiguous_headers = []
    for header in headers:
        normalized = normalize_header(header)
        fields = sorted(alias_to_field.get(normalized, set()))
        if not fields:
            unknown_headers.append(header)
        if len(fields) > 1:
            alias_ambiguous_headers.append({"header": header, "matched_fields": fields})
        header_matches.append({
            "header": header,
            "normalized": normalized,
            "matched_fields": fields,
        })

    ambiguous_headers = [
        {"header": header, "matched_fields": sorted(fields)}
        for header, fields in selected_header_to_fields.items()
        if len(fields) > 1
    ]
    missing_fields = [field for field in expected_fields if not field_matches.get(field)]
    if import_kind == "trial_balance":
        required_fields = ("account_code",)
        amount_group = TB_AMOUNT_FIELDS
    else:
        required_fields = ("posting_date", "account_code", "document_ref")
        amount_group = GL_AMOUNT_FIELDS

    missing_required_fields = [field for field in required_fields if not field_matches.get(field)]
    amount_group_matched = any(field_matches.get(field) for field in amount_group)
    wizard_parse_ready = (
        not missing_required_fields
        and amount_group_matched
        and not ambiguous_headers
    )
    full_statement_ready = not missing_fields and not ambiguous_headers
    status = "pass" if full_statement_ready else "blocked"
    return {
        "source_family": source_family,
        "import_kind": import_kind,
        "header_count": len(headers),
        "expected_field_count": len(expected_fields),
        "matched_field_count": len(expected_fields) - len(missing_fields),
        "missing_fields": missing_fields,
        "missing_required_fields": missing_required_fields,
        "amount_group_fields": list(amount_group),
        "amount_group_matched": amount_group_matched,
        "unknown_headers": unknown_headers,
        "alias_ambiguous_headers": alias_ambiguous_headers,
        "ambiguous_headers": ambiguous_headers,
        "header_matches": header_matches,
        "wizard_parse_ready": wizard_parse_ready,
        "full_statement_ready": full_statement_ready,
        "status": status,
    }


def build_report(root: Path) -> dict:
    model_path = root / MODEL_PY
    package_path = root / ONBOARDING_PACKAGE_XML
    base_aliases = load_literal_constant(model_path, "BASE_COLUMN_ALIASES")
    family_aliases = load_literal_constant(model_path, "SOURCE_FAMILY_COLUMN_ALIASES")
    packages = load_onboarding_packages(package_path)

    starter_cases = []
    for package in packages:
        for import_kind in IMPORT_KINDS:
            headers = starter_headers(base_aliases, family_aliases, package["source_family"], import_kind)
            analysis = analyze_headers(headers, base_aliases, family_aliases, package["source_family"], import_kind)
            analysis.update({
                "case_id": f"{package['source_family']}_{import_kind}_starter",
                "sample_kind": "starter_header",
                "package_xml_id": package["xml_id"],
                "headers": headers,
            })
            starter_cases.append(analysis)

    negative_cases = []
    for import_kind, missing_field in (
        ("trial_balance", "account_code"),
        ("general_ledger", "posting_date"),
    ):
        headers = starter_headers(base_aliases, family_aliases, "generic", import_kind)
        aliases = merged_aliases(base_aliases, family_aliases, "generic", import_kind)
        missing_aliases = {normalize_header(alias) for alias in aliases[missing_field]}
        broken_headers = [header for header in headers if normalize_header(header) not in missing_aliases]
        analysis = analyze_headers(broken_headers, base_aliases, family_aliases, "generic", import_kind)
        analysis.update({
            "case_id": f"generic_{import_kind}_missing_{missing_field}",
            "sample_kind": "negative_missing_required_header",
            "removed_field": missing_field,
            "headers": broken_headers,
        })
        negative_cases.append(analysis)

    ambiguous_headers = [
        "posting_date",
        "entry_ref",
        "journal_ref",
        "document_ref",
        "partner_ref",
        "account_code",
        "description",
        "debit",
        "credit",
    ]
    ambiguous_analysis = analyze_headers(
        ambiguous_headers,
        base_aliases,
        family_aliases,
        "generic",
        "general_ledger",
    )
    ambiguous_analysis.update({
        "case_id": "generic_general_ledger_ambiguous_description",
        "sample_kind": "negative_ambiguous_selected_header",
        "scenario": "single_description_header_selected_for_account_name_and_line_label",
        "removed_field": "",
        "headers": ambiguous_headers,
    })
    negative_cases.append(ambiguous_analysis)

    cases = starter_cases + negative_cases
    starter_pass = [case for case in starter_cases if case["status"] == "pass"]
    negative_blocked = [case for case in negative_cases if case["status"] == "blocked"]
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "model_py": MODEL_PY,
            "onboarding_package_xml": ONBOARDING_PACKAGE_XML,
        },
        "summary": {
            "package_count": len(packages),
            "source_families": sorted({package["source_family"] for package in packages}),
            "starter_case_count": len(starter_cases),
            "starter_pass_count": len(starter_pass),
            "negative_case_count": len(negative_cases),
            "negative_blocked_count": len(negative_blocked),
            "all_starter_headers_ready": len(starter_cases) == len(starter_pass),
            "negative_controls_blocked": len(negative_cases) == len(negative_blocked),
        },
        "packages": packages,
        "cases": cases,
        "safety": {
            "metadata_only": True,
            "reads_source_rows": False,
            "stores_source_rows": False,
            "creates_import_runs": False,
            "creates_import_batches": False,
            "creates_import_lines": False,
            "creates_source_profiles": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Odoo Armenia External File Header Preflight",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Schema: `{report['schema']}`",
        f"Packages: `{summary['package_count']}`",
        (
            f"Starter cases ready: `{summary['starter_pass_count']}` / "
            f"`{summary['starter_case_count']}`"
        ),
        (
            f"Negative controls blocked: `{summary['negative_blocked_count']}` / "
            f"`{summary['negative_case_count']}`"
        ),
        f"All starter headers ready: `{str(summary['all_starter_headers_ready']).lower()}`",
        "",
        "## Starter Header Cases",
        "",
        "| Case | Family | Kind | Matched | Wizard-ready | Statement-ready | Missing |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in report["cases"]:
        if case["sample_kind"] != "starter_header":
            continue
        missing = ", ".join(case["missing_fields"]) or "-"
        lines.append(
            f"| `{case['case_id']}` | `{case['source_family']}` | `{case['import_kind']}` | "
            f"`{case['matched_field_count']}/{case['expected_field_count']}` | "
            f"`{str(case['wizard_parse_ready']).lower()}` | "
            f"`{str(case['full_statement_ready']).lower()}` | {missing} |"
        )

    lines.extend([
        "",
        "## Negative Controls",
        "",
        "| Case | Kind | Scenario | Status | Missing required | Ambiguous selected headers |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for case in report["cases"]:
        if not case["sample_kind"].startswith("negative_"):
            continue
        missing = ", ".join(case["missing_required_fields"]) or "-"
        ambiguous = "; ".join(
            "%s -> %s" % (row["header"], ", ".join(row["matched_fields"]))
            for row in case.get("ambiguous_headers") or []
        ) or "-"
        scenario = case.get("removed_field") or case.get("scenario") or case["sample_kind"]
        lines.append(
            f"| `{case['case_id']}` | `{case['import_kind']}` | "
            f"`{scenario}` | `{case['status']}` | {missing} | {ambiguous} |"
        )

    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata-only header analysis.",
        "- Does not read, store, or render source data rows.",
        "- Does not create source profiles, import runs, batches, or lines.",
        "- Does not call external services or AI models.",
        "- Does not post journals or file returns.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    report = build_report(root)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(report)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Build the external-finance source adapter contract catalog.

This proof is metadata-only. It checks that each supported source family has a
starter source profile, answer template, onboarding package, TB/GL alias
coverage, daily source-of-record defaults, and no Odoo journal posting enabled.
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
SOURCE_PROFILES_XML = "custom-addons/l10n_am_external_finance/data/source_profiles.xml"
SOURCE_ANSWER_TEMPLATES_XML = "custom-addons/l10n_am_external_finance/data/source_answer_templates.xml"
SOURCE_ONBOARDING_PACKAGES_XML = "custom-addons/l10n_am_external_finance/data/source_onboarding_packages.xml"
SCHEMA_VERSION = "odoo_armenia_external_source_adapter_catalog.v1"
SOURCE_FAMILIES = ("armenian_software", "one_c", "uae", "generic")
IMPORT_KINDS = ("trial_balance", "general_ledger")
EXPECTED_IMPORT_MODE = "both"
EXPECTED_SOURCE_ROLE = "primary_external"
EXPECTED_FREQUENCY = "daily"
EXPECTED_FRESHNESS_TOLERANCE_DAYS = "1"
REQUIRED_FIELDS = {
    "trial_balance": (
        "account_code",
        "account_name",
        "opening_debit",
        "opening_credit",
        "period_debit",
        "period_credit",
        "closing_debit",
        "closing_credit",
    ),
    "general_ledger": (
        "posting_date",
        "entry_ref",
        "journal_ref",
        "document_ref",
        "partner_ref",
        "account_code",
        "account_name",
        "line_label",
        "debit",
        "credit",
    ),
}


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
    if field is None:
        return ""
    if "ref" in field.attrib:
        return field.attrib["ref"]
    if "eval" in field.attrib:
        return field.attrib["eval"]
    return (field.text or "").strip()


def load_records(path: Path, model: str) -> list[dict]:
    tree = ET.parse(path)
    records = []
    for record in tree.findall(f".//record[@model='{model}']"):
        fields = {
            field.attrib.get("name", ""): xml_field(record, field.attrib.get("name", ""))
            for field in record.findall("./field")
        }
        fields["xml_id"] = record.attrib.get("id", "")
        records.append(fields)
    return records


def merged_aliases(base_aliases: dict, family_aliases: dict, source_family: str, import_kind: str) -> dict:
    aliases_by_field = {}
    for source in (
        base_aliases.get(import_kind, {}),
        family_aliases.get(source_family, {}).get(import_kind, {}),
    ):
        for field_name, aliases in source.items():
            field_aliases = aliases_by_field.setdefault(field_name, [])
            seen = {normalize_header(alias) for alias in field_aliases}
            for alias in aliases:
                normalized = normalize_header(alias)
                if normalized and normalized not in seen:
                    field_aliases.append(alias)
                    seen.add(normalized)
    return aliases_by_field


def index_by_family(records: list[dict]) -> dict:
    indexed = {}
    for record in records:
        family = record.get("source_family") or ""
        if family:
            indexed.setdefault(family, []).append(record)
    return indexed


def bool_eval_text(value: str) -> bool:
    return str(value or "").strip() in {"True", "true", "1"}


def profile_contract(profile: dict | None) -> dict:
    if not profile:
        return {
            "exists": False,
            "safe_defaults": False,
            "issues": ["missing starter profile"],
        }
    issues = []
    if profile.get("import_mode") != EXPECTED_IMPORT_MODE:
        issues.append("profile import_mode is not both")
    if profile.get("source_of_record_role") != EXPECTED_SOURCE_ROLE:
        issues.append("profile is not primary_external")
    if profile.get("expected_import_frequency") != EXPECTED_FREQUENCY:
        issues.append("profile is not daily")
    if str(profile.get("freshness_tolerance_days") or "") != EXPECTED_FRESHNESS_TOLERANCE_DAYS:
        issues.append("profile freshness_tolerance_days is not 1")
    if bool_eval_text(profile.get("allow_odoo_journal_posting")):
        issues.append("profile allows Odoo journal posting")
    return {
        "exists": True,
        "xml_id": profile.get("xml_id"),
        "name": profile.get("name"),
        "import_mode": profile.get("import_mode"),
        "source_of_record_role": profile.get("source_of_record_role"),
        "expected_import_frequency": profile.get("expected_import_frequency"),
        "freshness_tolerance_days": profile.get("freshness_tolerance_days"),
        "allow_odoo_journal_posting": bool_eval_text(profile.get("allow_odoo_journal_posting")),
        "safe_defaults": not issues,
        "issues": issues,
    }


def template_contract(template: dict | None) -> dict:
    if not template:
        return {
            "exists": False,
            "ready": False,
            "issues": ["missing answer template"],
        }
    issues = []
    if template.get("import_mode") != EXPECTED_IMPORT_MODE:
        issues.append("template import_mode is not both")
    return {
        "exists": True,
        "xml_id": template.get("xml_id"),
        "name": template.get("name"),
        "import_mode": template.get("import_mode"),
        "ready": not issues,
        "issues": issues,
    }


def onboarding_contract(package: dict | None, template: dict | None) -> dict:
    if not package:
        return {
            "exists": False,
            "ready": False,
            "issues": ["missing onboarding package"],
        }
    issues = []
    if package.get("import_mode") != EXPECTED_IMPORT_MODE:
        issues.append("package import_mode is not both")
    expected_ref = template.get("xml_id") if template else ""
    actual_ref = package.get("answer_template_id") or ""
    if expected_ref and actual_ref != expected_ref:
        issues.append("package does not reference the family answer template")
    if not actual_ref:
        issues.append("package is missing answer_template_id")
    return {
        "exists": True,
        "xml_id": package.get("xml_id"),
        "name": package.get("name"),
        "import_mode": package.get("import_mode"),
        "answer_template_id": actual_ref,
        "ready": not issues,
        "issues": issues,
    }


def alias_contract(base_aliases: dict, family_aliases: dict, source_family: str, import_kind: str) -> dict:
    aliases = merged_aliases(base_aliases, family_aliases, source_family, import_kind)
    family_specific = family_aliases.get(source_family, {}).get(import_kind, {})
    required = REQUIRED_FIELDS[import_kind]
    missing = [field_name for field_name in required if not aliases.get(field_name)]
    field_alias_counts = {field_name: len(aliases.get(field_name, [])) for field_name in required}
    family_specific_counts = {
        field_name: len(family_specific.get(field_name, []))
        for field_name in required
    }
    return {
        "import_kind": import_kind,
        "required_field_count": len(required),
        "covered_field_count": len(required) - len(missing),
        "missing_fields": missing,
        "field_alias_counts": field_alias_counts,
        "family_specific_alias_count": sum(family_specific_counts.values()),
        "family_specific_field_count": sum(1 for count in family_specific_counts.values() if count),
        "ready": not missing,
    }


def select_single(records_by_family: dict, family: str) -> dict | None:
    records = records_by_family.get(family) or []
    return records[0] if records else None


def build_report(root: Path) -> dict:
    model_path = root / MODEL_PY
    profile_path = root / SOURCE_PROFILES_XML
    template_path = root / SOURCE_ANSWER_TEMPLATES_XML
    package_path = root / SOURCE_ONBOARDING_PACKAGES_XML
    base_aliases = load_literal_constant(model_path, "BASE_COLUMN_ALIASES")
    family_aliases = load_literal_constant(model_path, "SOURCE_FAMILY_COLUMN_ALIASES")
    profiles = index_by_family(load_records(profile_path, "l10n_am.external.source.profile"))
    templates = index_by_family(load_records(template_path, "l10n_am.external.source.answer.template"))
    packages = index_by_family(load_records(package_path, "l10n_am.external.onboarding.package"))

    family_rows = []
    for family in SOURCE_FAMILIES:
        profile = select_single(profiles, family)
        template = select_single(templates, family)
        package = select_single(packages, family)
        profile_status = profile_contract(profile)
        template_status = template_contract(template)
        onboarding_status = onboarding_contract(package, template)
        alias_statuses = [
            alias_contract(base_aliases, family_aliases, family, import_kind)
            for import_kind in IMPORT_KINDS
        ]
        issues = (
            profile_status.get("issues", [])
            + template_status.get("issues", [])
            + onboarding_status.get("issues", [])
            + [
                f"{alias_status['import_kind']} missing aliases: {', '.join(alias_status['missing_fields'])}"
                for alias_status in alias_statuses
                if alias_status["missing_fields"]
            ]
        )
        family_rows.append({
            "source_family": family,
            "profile": profile_status,
            "answer_template": template_status,
            "onboarding_package": onboarding_status,
            "aliases": alias_statuses,
            "supports_trial_balance": any(
                alias_status["import_kind"] == "trial_balance" and alias_status["ready"]
                for alias_status in alias_statuses
            ),
            "supports_general_ledger": any(
                alias_status["import_kind"] == "general_ledger" and alias_status["ready"]
                for alias_status in alias_statuses
            ),
            "ready": not issues,
            "issues": issues,
        })

    ready_families = [row for row in family_rows if row["ready"]]
    tb_ready = [row for row in family_rows if row["supports_trial_balance"]]
    gl_ready = [row for row in family_rows if row["supports_general_ledger"]]
    unsafe_profiles = [
        row["source_family"]
        for row in family_rows
        if row["profile"].get("allow_odoo_journal_posting")
    ]
    all_family_issues = [
        {"source_family": row["source_family"], "issues": row["issues"]}
        for row in family_rows
        if row["issues"]
    ]
    ready = (
        len(ready_families) == len(SOURCE_FAMILIES)
        and len(tb_ready) == len(SOURCE_FAMILIES)
        and len(gl_ready) == len(SOURCE_FAMILIES)
        and not unsafe_profiles
    )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "model_py": MODEL_PY,
            "source_profiles_xml": SOURCE_PROFILES_XML,
            "source_answer_templates_xml": SOURCE_ANSWER_TEMPLATES_XML,
            "source_onboarding_packages_xml": SOURCE_ONBOARDING_PACKAGES_XML,
        },
        "summary": {
            "source_family_count": len(SOURCE_FAMILIES),
            "ready_source_family_count": len(ready_families),
            "trial_balance_ready_family_count": len(tb_ready),
            "general_ledger_ready_family_count": len(gl_ready),
            "unsafe_profile_count": len(unsafe_profiles),
            "families": list(SOURCE_FAMILIES),
            "ready_families": [row["source_family"] for row in ready_families],
            "unsafe_profiles": unsafe_profiles,
            "all_source_families_ready": ready,
        },
        "families": family_rows,
        "issues": all_family_issues,
        "safety": {
            "metadata_only": True,
            "reads_source_rows": False,
            "stores_source_rows": False,
            "creates_source_profiles": False,
            "creates_column_maps": False,
            "creates_import_runs": False,
            "creates_import_batches": False,
            "creates_import_lines": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Odoo Armenia External Source Adapter Catalog",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Schema: `{report['schema']}`",
        (
            f"Ready source families: `{summary['ready_source_family_count']}` / "
            f"`{summary['source_family_count']}`"
        ),
        (
            f"Trial-balance coverage: `{summary['trial_balance_ready_family_count']}` / "
            f"`{summary['source_family_count']}`"
        ),
        (
            f"General-ledger coverage: `{summary['general_ledger_ready_family_count']}` / "
            f"`{summary['source_family_count']}`"
        ),
        f"Unsafe profiles: `{summary['unsafe_profile_count']}`",
        f"All source families ready: `{str(summary['all_source_families_ready']).lower()}`",
        "",
        "## Families",
        "",
        "| Family | Profile | Template | Package | TB | GL | Unsafe Posting | Issues |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in report["families"]:
        issues = "; ".join(row["issues"]) or "-"
        lines.append(
            f"| `{row['source_family']}` | "
            f"`{str(row['profile'].get('safe_defaults')).lower()}` | "
            f"`{str(row['answer_template'].get('ready')).lower()}` | "
            f"`{str(row['onboarding_package'].get('ready')).lower()}` | "
            f"`{str(row['supports_trial_balance']).lower()}` | "
            f"`{str(row['supports_general_ledger']).lower()}` | "
            f"`{str(row['profile'].get('allow_odoo_journal_posting', False)).lower()}` | "
            f"{issues} |"
        )

    lines.extend([
        "",
        "## Alias Coverage",
        "",
        "| Family | Kind | Covered Fields | Family-Specific Fields | Family-Specific Aliases | Missing |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for row in report["families"]:
        for alias_status in row["aliases"]:
            missing = ", ".join(alias_status["missing_fields"]) or "-"
            lines.append(
                f"| `{row['source_family']}` | `{alias_status['import_kind']}` | "
                f"`{alias_status['covered_field_count']}/{alias_status['required_field_count']}` | "
                f"`{alias_status['family_specific_field_count']}` | "
                f"`{alias_status['family_specific_alias_count']}` | {missing} |"
            )

    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata-only adapter contract proof.",
        "- Does not read, store, or render source rows.",
        "- Does not create source profiles, mappings, imports, batches, lines, or reports.",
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

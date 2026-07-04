#!/usr/bin/env python3
"""Build a read-only Armenian chart replacement review package.

The package renders the current ``l10n_am`` chart-template CSV files as a
compact accountant/CPA review artifact. It validates the development chart
shape and records production blockers, but it does not approve, import, or
apply chart rows.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_chart_replacement_review_package.v1"

REQUIRED_ACCOUNT_XMLIDS = (
    "am_account_1110",
    "am_account_1120",
    "am_account_1210",
    "am_account_1310",
    "am_account_1630",
    "am_account_3110",
    "am_account_6110",
    "am_account_6310",
    "am_account_7110",
    "am_account_7310",
)
REQUIRED_TAX_XMLIDS = ("am_vat_20_sale", "am_vat_20_purchase")
REQUIRED_ACCOUNT_TYPES = (
    "asset_cash",
    "asset_receivable",
    "liability_payable",
    "income",
    "expense",
    "equity",
)
ACCOUNT_CLASS_LABELS = {
    "1": "Assets and current assets",
    "2": "Non-current assets",
    "3": "Current liabilities",
    "4": "Non-current liabilities",
    "5": "Equity",
    "6": "Revenue and other income",
    "7": "Expenses and direct costs",
    "8": "Reserved",
    "9": "Off-balance sheet",
}
APPROVAL_ANSWER_KEYS = (
    "accountant_name",
    "approval_status",
    "approval_date",
    "approved_chart_version",
    "source_references",
    "exceptions_or_required_changes",
    "approval_phrase",
)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def template_paths(root: Path) -> dict[str, Path]:
    base = root / "custom-addons" / "l10n_am" / "data" / "template"
    return {
        "accounts": base / "account.account-am.csv",
        "groups": base / "account.group-am.csv",
        "tax_groups": base / "account.tax.group-am.csv",
        "taxes": base / "account.tax-am.csv",
        "fiscal_positions": base / "account.fiscal.position-am.csv",
    }


def has_text(value) -> bool:
    return bool(str(value or "").strip())


def account_class_rows(accounts: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in accounts:
        code = str(row.get("code") or "")
        grouped[code[:1] or "?"].append(row)
    rows = []
    for code_class in sorted(grouped):
        class_accounts = grouped[code_class]
        rows.append({
            "class": code_class,
            "label": ACCOUNT_CLASS_LABELS.get(code_class, "Unclassified"),
            "account_count": len(class_accounts),
            "first_code": min(str(row.get("code") or "") for row in class_accounts),
            "last_code": max(str(row.get("code") or "") for row in class_accounts),
            "sample_accounts": [
                {
                    "code": row.get("code", ""),
                    "name": row.get("name", ""),
                    "account_type": row.get("account_type", ""),
                }
                for row in sorted(class_accounts, key=lambda item: str(item.get("code") or ""))[:5]
            ],
        })
    return rows


def duplicate_codes(accounts: list[dict]) -> list[str]:
    counts = Counter(str(row.get("code") or "") for row in accounts if row.get("code"))
    return sorted(code for code, count in counts.items() if count > 1)


def group_overlap_count(groups: list[dict]) -> int:
    ranges = []
    for row in groups:
        start = str(row.get("code_prefix_start") or "")
        end = str(row.get("code_prefix_end") or "")
        if start and end:
            ranges.append((start, end, row.get("id", "")))
    overlaps = 0
    for index, (start, end, _group_id) in enumerate(ranges):
        for other_start, other_end, _other_group_id in ranges[index + 1:]:
            if start <= other_end and other_start <= end:
                overlaps += 1
    return overlaps


def build_package(root: Path) -> dict:
    paths = template_paths(root)
    accounts = read_csv(paths["accounts"])
    groups = read_csv(paths["groups"])
    tax_groups = read_csv(paths["tax_groups"])
    taxes = read_csv(paths["taxes"])
    fiscal_positions = read_csv(paths["fiscal_positions"])
    account_ids = {row.get("id", "") for row in accounts}
    tax_ids = {row.get("id", "") for row in taxes}
    account_types = {row.get("account_type", "") for row in accounts}
    codes = [str(row.get("code") or "") for row in accounts if row.get("code")]
    duplicate_code_values = duplicate_codes(accounts)
    missing_required_accounts = [xmlid for xmlid in REQUIRED_ACCOUNT_XMLIDS if xmlid not in account_ids]
    missing_required_taxes = [xmlid for xmlid in REQUIRED_TAX_XMLIDS if xmlid not in tax_ids]
    missing_required_types = [account_type for account_type in REQUIRED_ACCOUNT_TYPES if account_type not in account_types]
    accounts_with_hy = sum(1 for row in accounts if has_text(row.get("name@hy")))
    taxes_with_hy = sum(1 for row in taxes if has_text(row.get("description@hy")))
    tax_groups_with_hy = sum(1 for row in tax_groups if has_text(row.get("name@hy")))
    groups_with_hy = sum(1 for row in groups if has_text(row.get("name@hy")))
    production_blockers = [
        "accountant_approval_missing",
        "source_references_missing",
    ]
    if accounts and accounts_with_hy < len(accounts):
        production_blockers.append("armenian_account_name_translation_review_needed")
    if tax_groups and tax_groups_with_hy < len(tax_groups):
        production_blockers.append("armenian_tax_group_translation_review_needed")
    if groups and groups_with_hy < len(groups):
        production_blockers.append("armenian_group_name_translation_review_needed")

    gates = {
        "template_files_present": "pass" if all(path.exists() for path in paths.values()) else "fail",
        "account_rows_present": "pass" if accounts else "fail",
        "account_codes_numeric": "pass" if all(code.isdigit() for code in codes) else "fail",
        "account_codes_four_digit": "pass" if all(len(code) == 4 for code in codes) else "fail",
        "duplicate_codes_absent": "pass" if not duplicate_code_values else "fail",
        "required_accounts_present": "pass" if not missing_required_accounts else "fail",
        "required_taxes_present": "pass" if not missing_required_taxes else "fail",
        "required_account_types_present": "pass" if not missing_required_types else "fail",
        "groups_present": "pass" if groups else "fail",
        "group_overlaps_absent": "pass" if group_overlap_count(groups) == 0 else "fail",
        "tax_groups_present": "pass" if tax_groups else "fail",
        "taxes_present": "pass" if taxes else "fail",
        "fiscal_positions_present": "pass" if fiscal_positions else "fail",
    }
    review_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "chart_template_code": "am",
        "review_status": review_status,
        "production_status": "blocked_pending_accountant_review",
        "template_paths": {key: str(path) for key, path in paths.items()},
        "summary": {
            "account_count": len(accounts),
            "group_count": len(groups),
            "tax_group_count": len(tax_groups),
            "tax_count": len(taxes),
            "fiscal_position_count": len(fiscal_positions),
            "numeric_code_count": sum(1 for code in codes if code.isdigit()),
            "four_digit_code_count": sum(1 for code in codes if code.isdigit() and len(code) == 4),
            "duplicate_code_count": len(duplicate_code_values),
            "required_account_count": len(REQUIRED_ACCOUNT_XMLIDS),
            "required_account_present_count": len(REQUIRED_ACCOUNT_XMLIDS) - len(missing_required_accounts),
            "required_tax_count": len(REQUIRED_TAX_XMLIDS),
            "required_tax_present_count": len(REQUIRED_TAX_XMLIDS) - len(missing_required_taxes),
            "required_account_type_count": len(REQUIRED_ACCOUNT_TYPES),
            "required_account_type_present_count": len(REQUIRED_ACCOUNT_TYPES) - len(missing_required_types),
            "account_name_hy_count": accounts_with_hy,
            "account_name_hy_missing_count": len(accounts) - accounts_with_hy,
            "group_name_hy_count": groups_with_hy,
            "group_name_hy_missing_count": len(groups) - groups_with_hy,
            "tax_description_hy_count": taxes_with_hy,
            "tax_description_hy_missing_count": len(taxes) - taxes_with_hy,
            "tax_group_name_hy_count": tax_groups_with_hy,
            "tax_group_name_hy_missing_count": len(tax_groups) - tax_groups_with_hy,
            "production_blocker_count": len(production_blockers),
            "approval_answer_key_count": len(APPROVAL_ANSWER_KEYS),
        },
        "account_classes": account_class_rows(accounts),
        "account_type_counts": [
            {"account_type": account_type, "count": count}
            for account_type, count in sorted(Counter(row.get("account_type", "") for row in accounts).items())
        ],
        "required_coverage": {
            "missing_required_accounts": missing_required_accounts,
            "missing_required_taxes": missing_required_taxes,
            "missing_required_account_types": missing_required_types,
            "duplicate_codes": duplicate_code_values,
            "group_overlap_count": group_overlap_count(groups),
        },
        "taxes": [
            {
                "id": row.get("id", ""),
                "name": row.get("name", ""),
                "type_tax_use": row.get("type_tax_use", ""),
                "amount": row.get("amount", ""),
                "tax_group_id": row.get("tax_group_id", ""),
                "country_id": row.get("country_id", ""),
            }
            for row in taxes
        ],
        "fiscal_positions": [
            {
                "id": row.get("id", ""),
                "name": row.get("name", ""),
                "auto_apply": row.get("auto_apply", ""),
                "country_id": row.get("country_id", ""),
            }
            for row in fiscal_positions
        ],
        "approval_questions": [
            {
                "key": key,
                "required": True,
                "stored_in_git": False,
            }
            for key in APPROVAL_ANSWER_KEYS
        ],
        "production_blockers": production_blockers,
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "database_mutation": False,
            "creates_odoo_records": False,
            "approves_chart": False,
            "applies_chart_source": False,
            "loads_chart": False,
            "creates_accounts": False,
            "creates_taxes": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    lines = [
        "# Odoo Armenia Chart Replacement Review Package",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Chart template: `{package['chart_template_code']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Accounts: `{summary['account_count']}`",
        f"- Account groups: `{summary['group_count']}`",
        f"- Tax groups: `{summary['tax_group_count']}`",
        f"- Taxes: `{summary['tax_count']}`",
        f"- Fiscal positions: `{summary['fiscal_position_count']}`",
        f"- Four-digit numeric account codes: `{summary['four_digit_code_count']}` / `{summary['account_count']}`",
        f"- Required account XML IDs present: `{summary['required_account_present_count']}` / `{summary['required_account_count']}`",
        f"- Required tax XML IDs present: `{summary['required_tax_present_count']}` / `{summary['required_tax_count']}`",
        f"- Required account types present: `{summary['required_account_type_present_count']}` / `{summary['required_account_type_count']}`",
        f"- Armenian account names present: `{summary['account_name_hy_count']}` / `{summary['account_count']}`",
        "",
        "## Account Classes",
        "",
        "| Class | Label | Accounts | Code Range | Sample Accounts |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for row in package["account_classes"]:
        samples = ", ".join(f"`{item['code']}` {item['name']}" for item in row["sample_accounts"][:3])
        lines.append(
            f"| `{row['class']}` | {row['label']} | {row['account_count']} | "
            f"`{row['first_code']}`-`{row['last_code']}` | {samples} |"
        )

    lines.extend([
        "",
        "## Account Types",
        "",
        "| Account Type | Accounts |",
        "| --- | ---: |",
    ])
    for row in package["account_type_counts"]:
        lines.append(f"| `{row['account_type']}` | {row['count']} |")

    lines.extend([
        "",
        "## Taxes And Fiscal Positions",
        "",
        "| Tax | Use | Amount | Group | Country |",
        "| --- | --- | ---: | --- | --- |",
    ])
    for row in package["taxes"]:
        lines.append(
            f"| `{row['id']}` {row['name']} | `{row['type_tax_use']}` | "
            f"{row['amount']} | `{row['tax_group_id']}` | `{row['country_id']}` |"
        )
    lines.extend([
        "",
        "| Fiscal Position | Auto Apply | Country |",
        "| --- | --- | --- |",
    ])
    for row in package["fiscal_positions"]:
        lines.append(f"| `{row['id']}` {row['name']} | `{row['auto_apply']}` | `{row['country_id'] or '-'}` |")

    coverage = package["required_coverage"]
    lines.extend([
        "",
        "## Review Findings",
        "",
        f"- Missing required accounts: `{', '.join(coverage['missing_required_accounts']) or 'none'}`",
        f"- Missing required taxes: `{', '.join(coverage['missing_required_taxes']) or 'none'}`",
        f"- Missing required account types: `{', '.join(coverage['missing_required_account_types']) or 'none'}`",
        f"- Duplicate account codes: `{', '.join(coverage['duplicate_codes']) or 'none'}`",
        f"- Group overlap count: `{coverage['group_overlap_count']}`",
        f"- Production blockers: `{', '.join(package['production_blockers'])}`",
        "",
        "## Approval Questions",
        "",
        "| Key | Required | Stored In Git |",
        "| --- | --- | --- |",
    ])
    for row in package["approval_questions"]:
        lines.append(f"| `{row['key']}` | `{str(row['required']).lower()}` | `{str(row['stored_in_git']).lower()}` |")

    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in package["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only chart-template CSV files.",
        "- Does not create Odoo records, approve the chart, apply source rows, load charts, create accounts, create taxes, post journals, call services, or call AI models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    package = build_package(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(package), encoding="utf-8")
    print(render_markdown(package))
    return 0 if package["review_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Build a read-only catalog of Odoo localization reference patterns.

The catalog compares the Armenia add-on shape with upstream Odoo 19.0
localizations used as design references: France, Germany, Saudi Arabia, Saudi
EDI, and GCC invoice. It is filesystem-only and does not run Odoo.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_reference_localization_catalog.v1"
REFERENCE_MODULES = (
    "l10n_fr",
    "l10n_de",
    "l10n_sa",
    "l10n_sa_edi",
    "l10n_sa_withholding_tax",
    "l10n_gcc_invoice",
)
ARMENIA_MODULES = (
    "l10n_am",
    "l10n_am_tax",
    "l10n_am_einvoice",
    "l10n_am_external_finance",
    "l10n_am_ai",
)
ACCOUNT_REQUIRED_HEADERS = ("id", "code", "name", "account_type")
TAX_REQUIRED_HEADERS = ("id", "name", "type_tax_use", "amount", "amount_type", "tax_group_id")
TAX_GROUP_REQUIRED_HEADERS = ("id", "name", "country_id", "tax_receivable_account_id", "tax_payable_account_id")
FISCAL_POSITION_REQUIRED_HEADERS = ("id", "name", "auto_apply", "sequence", "country_id", "country_group_id")
GROUP_REQUIRED_HEADERS = ("id", "code_prefix_start", "code_prefix_end", "name")


def load_manifest(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "manifest missing"}
    try:
        data = ast.literal_eval(path.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - defensive for hand-edited manifests.
        return {"exists": True, "error": str(exc)}
    data["exists"] = True
    data.setdefault("error", "")
    return data


def csv_info(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "row_count": 0, "headers": []}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [row for row in reader if any((value or "").strip() for value in row.values())]
    return {
        "exists": True,
        "row_count": len(rows),
        "headers": reader.fieldnames or [],
    }


def template_csv_files(module_path: Path) -> dict:
    template_dir = module_path / "data" / "template"
    if not template_dir.exists():
        return {}
    return {
        path.name: csv_info(path)
        for path in sorted(template_dir.glob("*.csv"))
    }


def decorator_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return decorator_name(node.func)
    return ""


def const_arg(node: ast.AST) -> str:
    if isinstance(node, ast.Constant):
        return str(node.value)
    return ""


def extract_template_methods(module_path: Path) -> list[dict]:
    methods = []
    for path in sorted((module_path / "models").glob("*.py")):
        try:
            module = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for node in ast.walk(module):
            if not isinstance(node, ast.FunctionDef):
                continue
            for decorator in node.decorator_list:
                if decorator_name(decorator) != "template" or not isinstance(decorator, ast.Call):
                    continue
                args = [const_arg(arg) for arg in decorator.args]
                methods.append({
                    "file": str(path.relative_to(module_path)),
                    "method": node.name,
                    "template_code": args[0] if args else "",
                    "target_model": args[1] if len(args) > 1 else "template_data",
                })
    return methods


def module_path(root: Path, module: str) -> Path:
    custom = root / "custom-addons" / module
    if custom.exists():
        return custom
    return root / "upstream" / "odoo" / "addons" / module


def summarize_module(root: Path, module: str) -> dict:
    path = module_path(root, module)
    manifest = load_manifest(path / "__manifest__.py")
    csv_files = template_csv_files(path)
    return {
        "module": module,
        "path": str(path.relative_to(root)),
        "exists": path.exists(),
        "source": "custom" if str(path).startswith(str(root / "custom-addons")) else "upstream",
        "manifest": {
            "exists": manifest.get("exists", False),
            "error": manifest.get("error", ""),
            "name": manifest.get("name", ""),
            "countries": manifest.get("countries", []),
            "version": manifest.get("version", ""),
            "category": manifest.get("category", ""),
            "depends": manifest.get("depends", []),
            "auto_install": manifest.get("auto_install", False),
            "data": manifest.get("data", []),
            "post_init_hook": manifest.get("post_init_hook", ""),
            "license": manifest.get("license", ""),
        },
        "template_csv_files": csv_files,
        "template_csv_count": len(csv_files),
        "template_methods": extract_template_methods(path) if path.exists() else [],
        "test_file_count": len(list((path / "tests").glob("test_*.py"))) if (path / "tests").exists() else 0,
    }


def find_csv(module: dict, prefix: str) -> dict:
    for name, info in module.get("template_csv_files", {}).items():
        if name.startswith(prefix):
            return info
    return {"exists": False, "row_count": 0, "headers": []}


def missing_headers(info: dict, required: tuple[str, ...]) -> list[str]:
    headers = set(info.get("headers") or [])
    return [header for header in required if header not in headers]


def bool_check(name: str, passed: bool, detail: str) -> dict:
    return {
        "name": name,
        "status": "pass" if passed else "blocked",
        "passed": bool(passed),
        "detail": detail,
    }


def build_alignment(root: Path, modules: dict) -> dict:
    am = modules["l10n_am"]
    manifest = am["manifest"]
    upstream_am_exists = (root / "upstream" / "odoo" / "addons" / "l10n_am").exists()
    account_csv = find_csv(am, "account.account-")
    tax_csv = find_csv(am, "account.tax-")
    tax_group_csv = find_csv(am, "account.tax.group-")
    fiscal_position_csv = find_csv(am, "account.fiscal.position-")
    group_csv = find_csv(am, "account.group-")
    template_codes = sorted({method["template_code"] for method in am["template_methods"]})
    template_targets = sorted({method["target_model"] for method in am["template_methods"]})
    checks = [
        bool_check(
            "separate_custom_addon",
            am["exists"] and am["source"] == "custom" and not upstream_am_exists,
            "Armenia localization lives in custom-addons and upstream Odoo has no l10n_am module.",
        ),
        bool_check(
            "country_metadata",
            manifest.get("countries") == ["am"],
            f"countries={manifest.get('countries')}",
        ),
        bool_check(
            "account_chart_category",
            manifest.get("category") == "Accounting/Localizations/Account Charts",
            f"category={manifest.get('category')}",
        ),
        bool_check(
            "account_dependency",
            "account" in (manifest.get("depends") or []),
            f"depends={manifest.get('depends')}",
        ),
        bool_check(
            "account_auto_install",
            manifest.get("auto_install") == ["account"],
            f"auto_install={manifest.get('auto_install')}",
        ),
        bool_check(
            "chart_template_decorator",
            "am" in template_codes and "template_data" in template_targets and "res.company" in template_targets,
            f"template_codes={template_codes}, template_targets={template_targets}",
        ),
        bool_check(
            "account_csv_shape",
            account_csv["exists"] and not missing_headers(account_csv, ACCOUNT_REQUIRED_HEADERS) and account_csv["row_count"] > 0,
            f"rows={account_csv['row_count']}, missing={missing_headers(account_csv, ACCOUNT_REQUIRED_HEADERS)}",
        ),
        bool_check(
            "tax_csv_shape",
            tax_csv["exists"] and not missing_headers(tax_csv, TAX_REQUIRED_HEADERS) and tax_csv["row_count"] > 0,
            f"rows={tax_csv['row_count']}, missing={missing_headers(tax_csv, TAX_REQUIRED_HEADERS)}",
        ),
        bool_check(
            "tax_group_csv_shape",
            tax_group_csv["exists"] and not missing_headers(tax_group_csv, TAX_GROUP_REQUIRED_HEADERS) and tax_group_csv["row_count"] > 0,
            f"rows={tax_group_csv['row_count']}, missing={missing_headers(tax_group_csv, TAX_GROUP_REQUIRED_HEADERS)}",
        ),
        bool_check(
            "fiscal_position_csv_shape",
            fiscal_position_csv["exists"] and not missing_headers(fiscal_position_csv, FISCAL_POSITION_REQUIRED_HEADERS),
            f"rows={fiscal_position_csv['row_count']}, missing={missing_headers(fiscal_position_csv, FISCAL_POSITION_REQUIRED_HEADERS)}",
        ),
        bool_check(
            "account_group_csv_shape",
            group_csv["exists"] and not missing_headers(group_csv, GROUP_REQUIRED_HEADERS) and group_csv["row_count"] > 0,
            f"rows={group_csv['row_count']}, missing={missing_headers(group_csv, GROUP_REQUIRED_HEADERS)}",
        ),
        bool_check(
            "edi_split_from_accounting",
            modules["l10n_am_einvoice"]["exists"] and "l10n_am_einvoice" not in (manifest.get("depends") or []),
            "Armenian e-invoice lane is separate from base accounting localization.",
        ),
        bool_check(
            "external_finance_split_from_accounting",
            modules["l10n_am_external_finance"]["exists"]
            and "l10n_am_external_finance" not in (manifest.get("depends") or []),
            "External source-of-record import lane is separate from base accounting localization.",
        ),
        bool_check(
            "ai_split_from_accounting",
            modules["l10n_am_ai"]["exists"] and "l10n_am_ai" not in (manifest.get("depends") or []),
            "AI/RAG copilot lane is separate from base accounting localization.",
        ),
    ]
    return {
        "checks": checks,
        "passed_check_count": sum(1 for check in checks if check["passed"]),
        "check_count": len(checks),
        "ready": all(check["passed"] for check in checks),
    }


def build_report(root: Path) -> dict:
    reference = {module: summarize_module(root, module) for module in REFERENCE_MODULES}
    armenia = {module: summarize_module(root, module) for module in ARMENIA_MODULES}
    modules = {**reference, **armenia}
    reference_present = all(row["exists"] and row["manifest"]["exists"] for row in reference.values())
    accounting_references = [
        module
        for module, row in reference.items()
        if row["manifest"]["category"] == "Accounting/Localizations/Account Charts"
    ]
    reference_template_modules = [
        module
        for module, row in reference.items()
        if row["template_csv_count"] > 0 or row["template_methods"]
    ]
    alignment = build_alignment(root, modules)
    ready = reference_present and alignment["ready"]
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "reference_module_count": len(reference),
            "reference_modules_present": sum(1 for row in reference.values() if row["exists"]),
            "reference_manifests_present": sum(1 for row in reference.values() if row["manifest"]["exists"]),
            "accounting_reference_count": len(accounting_references),
            "reference_template_module_count": len(reference_template_modules),
            "armenia_module_count": len(armenia),
            "armenia_modules_present": sum(1 for row in armenia.values() if row["exists"]),
            "alignment_passed_check_count": alignment["passed_check_count"],
            "alignment_check_count": alignment["check_count"],
            "ready": ready,
        },
        "reference_modules": reference,
        "armenia_modules": armenia,
        "alignment": alignment,
        "safety": {
            "filesystem_only": True,
            "mutates_upstream": False,
            "mutates_custom_addons": False,
            "loads_charts": False,
            "creates_accounts": False,
            "creates_taxes": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Odoo Armenia Reference Localization Catalog",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Schema: `{report['schema']}`",
        (
            f"Reference modules present: `{summary['reference_modules_present']}` / "
            f"`{summary['reference_module_count']}`"
        ),
        (
            f"Armenia modules present: `{summary['armenia_modules_present']}` / "
            f"`{summary['armenia_module_count']}`"
        ),
        (
            f"Armenia alignment checks: `{summary['alignment_passed_check_count']}` / "
            f"`{summary['alignment_check_count']}`"
        ),
        f"Ready: `{str(summary['ready']).lower()}`",
        "",
        "## Reference Modules",
        "",
        "| Module | Source | Countries | Category | Depends | Auto Install | Template CSVs | Template Methods | Tests |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for module, row in report["reference_modules"].items():
        manifest = row["manifest"]
        lines.append(
            f"| `{module}` | `{row['source']}` | `{', '.join(manifest.get('countries') or []) or '-'}` | "
            f"`{manifest.get('category') or '-'}` | `{len(manifest.get('depends') or [])}` | "
            f"`{manifest.get('auto_install') or '-'}` | `{row['template_csv_count']}` | "
            f"`{len(row['template_methods'])}` | `{row['test_file_count']}` |"
        )

    lines.extend([
        "",
        "## Armenia Alignment",
        "",
        "| Check | Status | Detail |",
        "| --- | --- | --- |",
    ])
    for check in report["alignment"]["checks"]:
        lines.append(f"| `{check['name']}` | `{check['status']}` | {check['detail']} |")

    lines.extend([
        "",
        "## Armenia Modules",
        "",
        "| Module | Source | Countries | Category | Template CSVs | Template Methods | Tests |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for module, row in report["armenia_modules"].items():
        manifest = row["manifest"]
        lines.append(
            f"| `{module}` | `{row['source']}` | `{', '.join(manifest.get('countries') or []) or '-'}` | "
            f"`{manifest.get('category') or '-'}` | `{row['template_csv_count']}` | "
            f"`{len(row['template_methods'])}` | `{row['test_file_count']}` |"
        )

    lines.extend([
        "",
        "## Safety",
        "",
        "- Filesystem-only reference catalog.",
        "- Does not mutate upstream or custom add-ons.",
        "- Does not load charts, create accounts, create taxes, post journals, call services, or call AI models.",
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

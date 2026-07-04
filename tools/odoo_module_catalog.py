#!/usr/bin/env python3
"""Build a read-only Odoo/Armenia module catalog.

The catalog is evidence for the updateability design: upstream Odoo modules are
scanned from the local 19.0 checkout, Armenia modules are scanned separately
from custom-addons, and dependencies are checked without installing, upgrading,
or mutating the Odoo database.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


CUSTOM_MODULES = (
    "l10n_am",
    "l10n_am_ai",
    "l10n_am_external_finance",
    "l10n_am_bank_import",
    "l10n_am_tax",
    "l10n_am_einvoice",
    "l10n_am_oc",
    "l10n_am_release",
    "l10n_am_demo",
)

REFERENCE_MODULES = (
    "l10n_de",
    "l10n_fr",
    "l10n_sa",
    "l10n_sa_edi",
    "l10n_sa_withholding_tax",
    "l10n_gcc_invoice",
)


def run(cmd: list[str], cwd: Path, timeout: int = 60) -> dict:
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(cwd),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except Exception as exc:  # pragma: no cover - local defensive path.
        return {
            "ok": False,
            "returncode": None,
            "stdout": "",
            "stderr": str(exc),
        }
    return {
        "ok": completed.returncode == 0,
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def read_manifest(manifest_path: Path) -> dict:
    try:
        raw = manifest_path.read_text(encoding="utf-8")
        data = ast.literal_eval(raw)
    except Exception as exc:
        return {"_error": str(exc)}
    if not isinstance(data, dict):
        return {"_error": "manifest is not a dict literal"}
    return data


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def manifest_data_files(data: dict) -> list[str]:
    files = []
    for key in ("data", "demo", "qweb"):
        files.extend(str(item) for item in as_list(data.get(key)))
    assets = data.get("assets") or {}
    if isinstance(assets, dict):
        for asset_files in assets.values():
            files.extend(str(item) for item in as_list(asset_files))
    return files


def module_record(manifest_path: Path, addon_root: Path, root: Path, source: str) -> dict:
    module_dir = manifest_path.parent
    name = module_dir.name
    data = read_manifest(manifest_path)
    error = data.get("_error")
    depends = [str(item) for item in as_list(data.get("depends"))]
    countries = [str(item).lower() for item in as_list(data.get("countries"))]
    files = manifest_data_files(data)
    template_dir = module_dir / "data" / "template"
    template_files = sorted(path.name for path in template_dir.glob("*") if path.is_file()) if template_dir.exists() else []
    test_files = sorted((module_dir / "tests").glob("test_*.py")) if (module_dir / "tests").exists() else []
    category = str(data.get("category") or "")
    module_name = str(data.get("name") or name)
    is_l10n = name.startswith("l10n_")
    is_accounting_localization = is_l10n and (
        "account" in depends
        or "Accounting/Localizations" in category
        or "Account Charts" in category
        or any("account." in item or "account_" in item for item in files)
    )
    return {
        "module": name,
        "source": source,
        "path": rel(module_dir, root),
        "addon_root": rel(addon_root, root),
        "manifest": rel(manifest_path, root),
        "manifest_error": error or "",
        "display_name": module_name,
        "version": str(data.get("version") or ""),
        "category": category,
        "summary": str(data.get("summary") or ""),
        "countries": countries,
        "depends": depends,
        "auto_install": data.get("auto_install", False),
        "installable": data.get("installable", True) is not False,
        "application": bool(data.get("application")),
        "data_file_count": len(as_list(data.get("data"))),
        "demo_file_count": len(as_list(data.get("demo"))),
        "asset_bundle_count": len((data.get("assets") or {}).keys()) if isinstance(data.get("assets"), dict) else 0,
        "is_l10n": is_l10n,
        "is_accounting_localization": is_accounting_localization,
        "has_country_metadata": bool(countries),
        "has_template_dir": bool(template_files),
        "template_file_count": len(template_files),
        "has_account_template_csv": any(item.startswith("account.account-") and item.endswith(".csv") for item in template_files),
        "has_tax_template_csv": any(item.startswith("account.tax-") and item.endswith(".csv") for item in template_files),
        "has_tax_report_data": any("tax_report" in item for item in files),
        "has_report_files": any("report" in item for item in files) or (module_dir / "reports").exists(),
        "has_wizard_dir": (module_dir / "wizard").exists(),
        "has_tests": bool(test_files),
        "test_file_count": len(test_files),
    }


def scan_modules(paths: list[Path], root: Path, source: str) -> list[dict]:
    records = []
    for addon_root in paths:
        if not addon_root.exists():
            continue
        for manifest_path in sorted(addon_root.glob("*/__manifest__.py")):
            records.append(module_record(manifest_path, addon_root, root, source))
    return records


def collect_git(root: Path) -> dict:
    odoo_path = root / "upstream" / "odoo"
    local_head = run(["git", "rev-parse", "HEAD"], odoo_path)
    local_branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], odoo_path)
    local_commit = run(["git", "show", "-s", "--format=%H\t%cI\t%s", "HEAD"], odoo_path)
    remote_head = run(["git", "ls-remote", "--heads", "origin", "19.0"], odoo_path, timeout=90)
    dirty = run(["git", "status", "--porcelain"], odoo_path)
    remote_sha = remote_head["stdout"].split()[0] if remote_head["ok"] and remote_head["stdout"] else ""
    local_sha = local_head["stdout"] if local_head["ok"] else ""
    return {
        "local_branch": local_branch["stdout"] if local_branch["ok"] else "",
        "local_head": local_sha,
        "local_commit": local_commit["stdout"] if local_commit["ok"] else "",
        "remote_19_head": remote_sha,
        "remote_check_ok": remote_head["ok"],
        "synchronized_with_remote_19": bool(local_sha and remote_sha and local_sha == remote_sha),
        "upstream_worktree_clean": dirty["ok"] and not dirty["stdout"],
        "upstream_dirty_paths": dirty["stdout"].splitlines() if dirty["stdout"] else [],
        "errors": {
            "local_head": local_head["stderr"],
            "remote_head": remote_head["stderr"],
            "dirty": dirty["stderr"],
        },
    }


def summarize_modules(upstream: list[dict], custom: list[dict]) -> dict:
    all_upstream_names = {record["module"] for record in upstream}
    custom_names = {record["module"] for record in custom}
    category_counts = Counter(record["category"] or "Uncategorized" for record in upstream)
    source_counts = Counter(record["source"] for record in upstream)
    localization = [record for record in upstream if record["is_l10n"]]
    accounting_localization = [record for record in upstream if record["is_accounting_localization"]]
    country_modules = defaultdict(list)
    for record in localization:
        for country in record["countries"]:
            country_modules[country].append(record["module"])
    country_samples = {
        country: sorted(modules)[:10]
        for country, modules in sorted(country_modules.items())
    }

    custom_dependency_rows = []
    missing_dependencies = []
    for record in sorted(custom, key=lambda item: item["module"]):
        resolved = []
        missing = []
        for dependency in record["depends"]:
            if dependency in custom_names:
                resolved.append({"module": dependency, "source": "custom"})
            elif dependency in all_upstream_names:
                resolved.append({"module": dependency, "source": "upstream"})
            else:
                missing.append(dependency)
                missing_dependencies.append(f"{record['module']}:{dependency}")
        custom_dependency_rows.append({
            "module": record["module"],
            "depends": record["depends"],
            "resolved": resolved,
            "missing": missing,
        })

    return {
        "upstream": {
            "module_count": len(upstream),
            "installable_count": sum(1 for record in upstream if record["installable"]),
            "application_count": sum(1 for record in upstream if record["application"]),
            "localization_count": len(localization),
            "accounting_localization_count": len(accounting_localization),
            "country_metadata_count": sum(1 for record in localization if record["has_country_metadata"]),
            "template_dir_count": sum(1 for record in localization if record["has_template_dir"]),
            "account_template_csv_count": sum(1 for record in localization if record["has_account_template_csv"]),
            "tax_report_data_count": sum(1 for record in localization if record["has_tax_report_data"]),
            "test_count": sum(1 for record in upstream if record["has_tests"]),
            "category_counts": dict(category_counts.most_common()),
            "source_counts": dict(source_counts),
            "country_samples": country_samples,
        },
        "custom": {
            "module_count": len(custom),
            "expected_module_count": len(CUSTOM_MODULES),
            "missing_expected_modules": sorted(set(CUSTOM_MODULES) - custom_names),
            "dependency_rows": custom_dependency_rows,
            "missing_dependencies": sorted(missing_dependencies),
            "all_dependencies_resolved": not missing_dependencies,
        },
    }


def reference_summary(upstream_by_name: dict[str, dict]) -> list[dict]:
    rows = []
    for module in REFERENCE_MODULES:
        record = upstream_by_name.get(module)
        if not record:
            rows.append({"module": module, "present": False})
            continue
        rows.append({
            "module": module,
            "present": True,
            "display_name": record["display_name"],
            "version": record["version"],
            "countries": record["countries"],
            "depends": record["depends"],
            "auto_install": record["auto_install"],
            "data_file_count": record["data_file_count"],
            "has_template_dir": record["has_template_dir"],
            "has_account_template_csv": record["has_account_template_csv"],
            "has_tax_report_data": record["has_tax_report_data"],
            "has_report_files": record["has_report_files"],
            "has_wizard_dir": record["has_wizard_dir"],
            "has_tests": record["has_tests"],
            "path": record["path"],
        })
    return rows


def build_report(root: Path) -> dict:
    upstream_paths = [
        root / "upstream" / "odoo" / "addons",
        root / "upstream" / "odoo" / "odoo" / "addons",
    ]
    custom_paths = [root / "custom-addons"]
    upstream = scan_modules(upstream_paths, root, "upstream")
    custom = [
        record
        for record in scan_modules(custom_paths, root, "custom")
        if record["module"] in CUSTOM_MODULES
    ]
    upstream_by_name = {record["module"]: record for record in upstream}
    custom_by_name = {record["module"]: record for record in custom}
    summary = summarize_modules(upstream, custom)
    git = collect_git(root)
    gates = {
        "upstream_checkout_current": "pass" if git["synchronized_with_remote_19"] else "fail",
        "upstream_worktree_clean": "pass" if git["upstream_worktree_clean"] else "fail",
        "upstream_module_inventory": "pass" if summary["upstream"]["module_count"] > 0 else "fail",
        "upstream_localization_inventory": "pass" if summary["upstream"]["localization_count"] > 0 else "fail",
        "custom_modules_separate": "pass" if all(record["path"].startswith("custom-addons/") for record in custom) else "fail",
        "custom_dependencies_resolved": "pass" if summary["custom"]["all_dependencies_resolved"] else "fail",
        "reference_localizations_present": "pass" if all(
            upstream_by_name.get(module) for module in ("l10n_de", "l10n_fr", "l10n_sa")
        ) else "fail",
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "git": git,
        "summary": summary,
        "gates": gates,
        "upstream_modules": sorted(upstream, key=lambda record: record["module"]),
        "custom_modules": [custom_by_name[module] for module in CUSTOM_MODULES if module in custom_by_name],
        "reference_localizations": reference_summary(upstream_by_name),
        "design_implications": [
            "Keep Armenia as custom-addons modules next to upstream Odoo, not inside upstream/odoo.",
            "Register the Armenia chart through Odoo's localization template mechanism and auto_install with account, matching accounting-localization patterns.",
            "Split optional surfaces into add-ons, as Saudi Arabia does for EDI/POS/withholding and as the Armenia project does for tax, e-invoice, external finance, bank import, and AI.",
            "Use this catalog after every upstream fetch to verify module counts, dependencies, and reference localization structure before upgrading Armenia modules.",
        ],
        "safety": {
            "read_only": True,
            "database_mutation": False,
            "module_install_or_upgrade": False,
            "network_model_call": False,
            "journal_posting": False,
        },
    }


def render_markdown(report: dict) -> str:
    upstream_summary = report["summary"]["upstream"]
    custom_summary = report["summary"]["custom"]
    lines = [
        "# Odoo Armenia Module Catalog",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## Upstream Snapshot",
        "",
        f"- Branch: `{report['git']['local_branch']}`",
        f"- Local head: `{report['git']['local_head']}`",
        f"- Remote `origin/19.0`: `{report['git']['remote_19_head']}`",
        f"- Synchronized with remote 19.0: `{str(report['git']['synchronized_with_remote_19']).lower()}`",
        f"- Upstream worktree clean: `{str(report['git']['upstream_worktree_clean']).lower()}`",
        "",
        "## Odoo Open-Source Add-On Inventory",
        "",
        f"- Total upstream modules scanned: `{upstream_summary['module_count']}`",
        f"- Installable upstream modules: `{upstream_summary['installable_count']}`",
        f"- Application modules: `{upstream_summary['application_count']}`",
        f"- `l10n_*` localization modules: `{upstream_summary['localization_count']}`",
        f"- Accounting localization modules: `{upstream_summary['accounting_localization_count']}`",
        f"- Localizations with country metadata: `{upstream_summary['country_metadata_count']}`",
        f"- Localizations with `data/template`: `{upstream_summary['template_dir_count']}`",
        f"- Localizations with account template CSVs: `{upstream_summary['account_template_csv_count']}`",
        f"- Localizations with tax-report data: `{upstream_summary['tax_report_data_count']}`",
        "",
        "## Top Categories",
        "",
        "| Category | Upstream Modules |",
        "| --- | ---: |",
    ]
    for category, count in list(upstream_summary["category_counts"].items())[:20]:
        lines.append(f"| {category or 'Uncategorized'} | {count} |")

    lines.extend([
        "",
        "## Reference Localizations",
        "",
        "| Module | Present | Countries | Depends | Auto Install | Template | Tax Reports | Reports | Wizards |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for row in report["reference_localizations"]:
        if not row.get("present"):
            lines.append(f"| `{row['module']}` | no |  |  |  |  |  |  |  |")
            continue
        countries = ", ".join(row["countries"]) or "-"
        depends = ", ".join(row["depends"]) or "-"
        lines.append(
            f"| `{row['module']}` | yes | {countries} | {depends} | "
            f"`{row['auto_install']}` | `{str(row['has_template_dir']).lower()}` | "
            f"`{str(row['has_tax_report_data']).lower()}` | `{str(row['has_report_files']).lower()}` | "
            f"`{str(row['has_wizard_dir']).lower()}` |"
        )

    lines.extend([
        "",
        "## Armenia Custom Modules",
        "",
        "| Module | Version | Depends | Dependency Status | Tests | Path |",
        "| --- | --- | --- | --- | ---: | --- |",
    ])
    dependency_by_module = {
        row["module"]: row
        for row in custom_summary["dependency_rows"]
    }
    for record in report["custom_modules"]:
        dependency_row = dependency_by_module.get(record["module"], {})
        status = "resolved" if not dependency_row.get("missing") else "missing: " + ", ".join(dependency_row["missing"])
        lines.append(
            f"| `{record['module']}` | `{record['version']}` | {', '.join(record['depends']) or '-'} | "
            f"{status} | {record['test_file_count']} | `{record['path']}` |"
        )

    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in report["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Design Implications",
        "",
    ])
    for item in report["design_implications"]:
        lines.append(f"- {item}")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Read-only filesystem and manifest scan.",
        "- No module install or upgrade.",
        "- No Odoo database mutation.",
        "- No crawling, indexing, model calls, filings, or journal posting.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    report = build_report(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(report), encoding="utf-8")
    print(render_markdown(report))
    return 1 if any(status == "fail" for status in report["gates"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Build a review-only parity packet against the public A1 Armenia chart.

The packet compares the local Odoo Armenia chart-template codes with the
public A1 chart source as lineage evidence. It stores hashes, counts, and
bounded code examples only; it does not store the public source body, copy
external code, approve the chart, or mutate Odoo.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_chart_a1_public_parity.v1"
DEFAULT_REPO = "SamStep74/A1-Localization-AM"
DEFAULT_REPO_URL = f"https://github.com/{DEFAULT_REPO}"
DEFAULT_REF = "main"
DEFAULT_SOURCE_PATH = "src/armeniaChartOfAccounts.data.js"
MIN_PUBLIC_CODE_COUNT = 600
MIN_LOCAL_ROWS_WITH_PUBLIC_PARENT = 70
MIN_LOCAL_PARENT_OVERLAP = 60
REQUIRED_LOCAL_CLASSES = ("1", "2", "3", "4", "5", "6", "7", "9")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def template_account_path(root: Path) -> Path:
    return root / "custom-addons" / "l10n_am" / "data" / "template" / "account.account-am.csv"


def read_local_accounts(root: Path) -> list[dict]:
    path = template_account_path(root)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def counter_rows(counter: Counter) -> list[dict]:
    return [
        {"class": key, "count": int(counter[key])}
        for key in sorted(counter)
    ]


def duplicate_values(values: list[str]) -> list[str]:
    counts = Counter(values)
    return sorted(value for value, count in counts.items() if count > 1)


def build_local_profile(root: Path) -> dict:
    path = template_account_path(root)
    accounts = read_local_accounts(root)
    codes = [str(row.get("code") or "").strip() for row in accounts if str(row.get("code") or "").strip()]
    numeric_codes = [code for code in codes if code.isdigit()]
    four_digit_codes = [code for code in numeric_codes if len(code) == 4]
    parent_codes = sorted({code[:3] for code in numeric_codes if len(code) >= 3})
    class_counter = Counter(code[:1] for code in numeric_codes if code)
    parent_class_counter = Counter(code[:1] for code in parent_codes if code)
    return {
        "path": str(path),
        "exists": path.exists(),
        "sha256": sha256_file(path) if path.exists() else "",
        "summary": {
            "account_count": len(accounts),
            "code_count": len(codes),
            "numeric_code_count": len(numeric_codes),
            "four_digit_code_count": len(four_digit_codes),
            "duplicate_code_count": len(duplicate_values(codes)),
            "parent_code_count": len(parent_codes),
            "class_count": len(class_counter),
            "required_class_present_count": sum(1 for klass in REQUIRED_LOCAL_CLASSES if class_counter.get(klass, 0) > 0),
            "required_class_count": len(REQUIRED_LOCAL_CLASSES),
        },
        "class_counts": counter_rows(class_counter),
        "parent_class_counts": counter_rows(parent_class_counter),
        "code_samples": {
            "first_codes": sorted(codes)[:20],
            "last_codes": sorted(codes)[-20:],
            "duplicate_codes": duplicate_values(codes)[:20],
        },
        "codes": codes,
        "parent_codes": parent_codes,
    }


def extract_public_codes(source_text: str) -> list[str]:
    return re.findall(r'\bcode:\s*"(\d+)"', source_text)


def build_public_profile(source_text: str, metadata: dict) -> dict:
    codes = extract_public_codes(source_text)
    numeric_codes = [code for code in codes if code.isdigit()]
    three_digit_codes = [code for code in numeric_codes if len(code) == 3]
    four_digit_codes = [code for code in numeric_codes if len(code) == 4]
    unique_codes = sorted(set(numeric_codes))
    class_counter = Counter(code[:1] for code in unique_codes if code)
    return {
        "metadata": metadata,
        "source_text_sha256": sha256_text(source_text),
        "summary": {
            "code_count": len(codes),
            "unique_code_count": len(unique_codes),
            "numeric_code_count": len(numeric_codes),
            "three_digit_code_count": len(three_digit_codes),
            "four_digit_code_count": len(four_digit_codes),
            "duplicate_code_count": len(duplicate_values(codes)),
            "class_count": len(class_counter),
            "mentions_arlis": "arlis.am" in source_text.lower(),
            "mentions_accountant_am": "accountant.am" in source_text.lower(),
        },
        "class_counts": counter_rows(class_counter),
        "code_samples": {
            "first_codes": unique_codes[:20],
            "last_codes": unique_codes[-20:],
            "duplicate_codes": duplicate_values(codes)[:20],
        },
        "codes": unique_codes,
    }


def ratio(numerator: int, denominator: int) -> float:
    if not denominator:
        return 0.0
    return round(numerator / denominator, 4)


def class_coverage_rows(local_profile: dict, public_profile: dict) -> list[dict]:
    local_codes = local_profile["codes"]
    local_parent_codes = local_profile["parent_codes"]
    public_codes = set(public_profile["codes"])
    rows = []
    for klass in "123456789":
        local_count = sum(1 for code in local_codes if code.startswith(klass))
        local_parent_count = sum(1 for code in local_parent_codes if code.startswith(klass))
        public_count = sum(1 for code in public_codes if code.startswith(klass))
        parent_overlap = sum(1 for code in local_parent_codes if code.startswith(klass) and code in public_codes)
        rows.append({
            "class": klass,
            "local_account_count": local_count,
            "local_parent_code_count": local_parent_count,
            "public_code_count": public_count,
            "parent_overlap_count": parent_overlap,
            "local_parent_overlap_ratio": ratio(parent_overlap, local_parent_count),
        })
    return rows


def build_comparison(local_profile: dict, public_profile: dict) -> dict:
    local_codes = local_profile["codes"]
    local_code_set = set(local_codes)
    local_parent_codes = set(local_profile["parent_codes"])
    public_codes = set(public_profile["codes"])
    exact_overlap = sorted(local_code_set & public_codes)
    parent_overlap = sorted(local_parent_codes & public_codes)
    local_parent_missing = sorted(local_parent_codes - public_codes)
    local_rows_with_public_parent = sorted(code for code in local_codes if code[:3] in public_codes)
    public_missing_from_local_parent = sorted(public_codes - local_parent_codes)
    class_rows = class_coverage_rows(local_profile, public_profile)
    covered_public_classes = [
        row["class"]
        for row in class_rows
        if row["public_code_count"] > 0 and row["parent_overlap_count"] > 0
    ]
    return {
        "summary": {
            "exact_code_overlap_count": len(exact_overlap),
            "local_parent_code_count": len(local_parent_codes),
            "parent_code_overlap_count": len(parent_overlap),
            "local_parent_missing_from_public_count": len(local_parent_missing),
            "local_rows_with_public_parent_count": len(local_rows_with_public_parent),
            "public_codes_not_represented_by_local_parent_count": len(public_missing_from_local_parent),
            "local_parent_overlap_ratio": ratio(len(parent_overlap), len(local_parent_codes)),
            "local_row_public_parent_ratio": ratio(len(local_rows_with_public_parent), len(local_codes)),
            "covered_public_class_count": len(covered_public_classes),
            "public_class_count": public_profile["summary"]["class_count"],
        },
        "class_coverage": class_rows,
        "samples": {
            "exact_code_overlap_codes": exact_overlap[:20],
            "parent_code_overlap_codes": parent_overlap[:40],
            "local_parent_missing_from_public_codes": local_parent_missing[:40],
            "local_rows_with_public_parent_codes": local_rows_with_public_parent[:40],
            "public_codes_not_represented_by_local_parent_codes": public_missing_from_local_parent[:40],
        },
    }


def fetch_github_source(repo: str, path: str, ref: str) -> tuple[str, dict]:
    api_path = f"repos/{repo}/contents/{path}?ref={ref}"
    completed = subprocess.run(
        ["gh", "api", api_path],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or "gh api failed")
    payload = json.loads(completed.stdout)
    encoded = str(payload.get("content") or "")
    source_text = base64.b64decode(encoded).decode("utf-8")
    metadata = {
        "source_kind": "github_public_content_api",
        "repo": repo,
        "repo_url": f"https://github.com/{repo}",
        "ref": ref,
        "path": path,
        "blob_sha": payload.get("sha", ""),
        "size": payload.get("size", 0),
        "html_url": payload.get("html_url", ""),
        "download_url": payload.get("download_url", ""),
        "api_path": api_path,
    }
    return source_text, metadata


def read_source_file(source_file: Path, repo: str, path: str, ref: str) -> tuple[str, dict]:
    source_text = source_file.read_text(encoding="utf-8")
    metadata = {
        "source_kind": "local_public_source_snapshot",
        "repo": repo,
        "repo_url": f"https://github.com/{repo}",
        "ref": ref,
        "path": path,
        "source_file": str(source_file),
        "blob_sha": "",
        "size": len(source_text.encode("utf-8")),
        "html_url": f"https://github.com/{repo}/blob/{ref}/{path}",
        "download_url": "",
        "api_path": "",
    }
    return source_text, metadata


def build_package(root: Path, source_text: str, source_metadata: dict) -> dict:
    local_profile = build_local_profile(root)
    public_profile = build_public_profile(source_text, source_metadata)
    comparison = build_comparison(local_profile, public_profile)
    local_summary = local_profile["summary"]
    public_summary = public_profile["summary"]
    comparison_summary = comparison["summary"]
    gates = {
        "local_chart_file_present": "pass" if local_profile["exists"] else "fail",
        "local_account_codes_four_digit_numeric": (
            "pass"
            if local_summary["account_count"]
            and local_summary["four_digit_code_count"] == local_summary["account_count"]
            and local_summary["numeric_code_count"] == local_summary["account_count"]
            else "fail"
        ),
        "local_duplicate_codes_absent": "pass" if local_summary["duplicate_code_count"] == 0 else "fail",
        "public_a1_source_metadata_present": (
            "pass"
            if source_metadata.get("repo") == DEFAULT_REPO
            and source_metadata.get("path") == DEFAULT_SOURCE_PATH
            and source_metadata.get("ref") == DEFAULT_REF
            else "fail"
        ),
        "public_a1_codes_present": "pass" if public_summary["unique_code_count"] >= MIN_PUBLIC_CODE_COUNT else "fail",
        "public_a1_source_hash_present": "pass" if len(public_profile["source_text_sha256"]) == 64 else "fail",
        "local_parent_overlap_review_ready": (
            "pass"
            if comparison_summary["parent_code_overlap_count"] >= MIN_LOCAL_PARENT_OVERLAP
            and comparison_summary["local_rows_with_public_parent_count"] >= MIN_LOCAL_ROWS_WITH_PUBLIC_PARENT
            else "fail"
        ),
        "required_local_classes_present": (
            "pass"
            if local_summary["required_class_present_count"] == local_summary["required_class_count"]
            else "fail"
        ),
        "public_body_not_stored": "pass",
    }
    review_status = "review_ready_not_accountant_approved"
    if any(status != "pass" for status in gates.values()):
        review_status = "needs_regeneration_or_review"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "review_status": review_status,
        "production_status": "blocked_pending_accountant_review",
        "local_chart": {
            key: value
            for key, value in local_profile.items()
            if key not in {"codes", "parent_codes"}
        },
        "public_a1_chart": {
            key: value
            for key, value in public_profile.items()
            if key != "codes"
        },
        "comparison": comparison,
        "summary": {
            "local_account_count": local_summary["account_count"],
            "local_four_digit_code_count": local_summary["four_digit_code_count"],
            "public_code_count": public_summary["unique_code_count"],
            "public_three_digit_code_count": public_summary["three_digit_code_count"],
            "public_four_digit_code_count": public_summary["four_digit_code_count"],
            "exact_code_overlap_count": comparison_summary["exact_code_overlap_count"],
            "local_parent_code_count": comparison_summary["local_parent_code_count"],
            "parent_code_overlap_count": comparison_summary["parent_code_overlap_count"],
            "local_rows_with_public_parent_count": comparison_summary["local_rows_with_public_parent_count"],
            "local_parent_missing_from_public_count": comparison_summary["local_parent_missing_from_public_count"],
            "covered_public_class_count": comparison_summary["covered_public_class_count"],
            "public_class_count": comparison_summary["public_class_count"],
            "production_blocker_count": 2,
        },
        "review_notes": [
            "Public A1 chart lineage is useful for code-family parity review, not production approval.",
            "The Odoo draft uses four-digit operational accounts, while the public source includes a broader statutory code list.",
            "Local parent-code gaps must be reviewed by an accountant before any production chart-source substitution.",
        ],
        "production_blockers": [
            "accountant_approval_missing",
            "public_lineage_is_not_a_signed_chart_approval",
        ],
        "gates": gates,
        "safety": {
            "read_only": True,
            "metadata_only_artifact": True,
            "github_public_file_fetch": source_metadata.get("source_kind") == "github_public_content_api",
            "stores_public_source_body": False,
            "stores_public_account_names": False,
            "copies_external_code": False,
            "clones_repositories": False,
            "database_mutation": False,
            "creates_odoo_records": False,
            "approves_chart": False,
            "applies_chart_source": False,
            "loads_chart": False,
            "creates_accounts": False,
            "creates_taxes": False,
            "posts_journals": False,
            "calls_ai_models": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    metadata = package["public_a1_chart"]["metadata"]
    public_summary = package["public_a1_chart"]["summary"]
    local_summary = package["local_chart"]["summary"]
    comparison = package["comparison"]
    lines = [
        "# Odoo Armenia A1 Public Chart Parity Packet",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Source Metadata",
        "",
        f"- Public repository: `{metadata.get('repo')}`",
        f"- Ref/path: `{metadata.get('ref')}` / `{metadata.get('path')}`",
        f"- GitHub blob SHA: `{metadata.get('blob_sha') or 'not recorded'}`",
        f"- Public source body SHA-256: `{package['public_a1_chart']['source_text_sha256']}`",
        f"- Local chart CSV SHA-256: `{package['local_chart']['sha256']}`",
        "",
        "## Summary",
        "",
        f"- Local Odoo accounts: `{summary['local_account_count']}`",
        f"- Local four-digit numeric accounts: `{summary['local_four_digit_code_count']}` / `{summary['local_account_count']}`",
        f"- Public A1 unique codes: `{summary['public_code_count']}`",
        f"- Public A1 3-digit / 4-digit codes: `{summary['public_three_digit_code_count']}` / `{summary['public_four_digit_code_count']}`",
        f"- Exact local/public code overlaps: `{summary['exact_code_overlap_count']}`",
        f"- Local parent-code overlaps with A1: `{summary['parent_code_overlap_count']}` / `{summary['local_parent_code_count']}`",
        f"- Local rows with an A1 public parent code: `{summary['local_rows_with_public_parent_count']}` / `{summary['local_account_count']}`",
        f"- Local parent codes missing from A1 public source: `{summary['local_parent_missing_from_public_count']}`",
        f"- Covered public classes: `{summary['covered_public_class_count']}` / `{summary['public_class_count']}`",
        "",
        "## Class Coverage",
        "",
        "| Class | Local Accounts | Local Parents | Public Codes | Parent Overlap |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in comparison["class_coverage"]:
        lines.append(
            f"| `{row['class']}` | `{row['local_account_count']}` | "
            f"`{row['local_parent_code_count']}` | `{row['public_code_count']}` | "
            f"`{row['parent_overlap_count']}` |"
        )
    samples = comparison["samples"]
    lines.extend([
        "",
        "## Bounded Code Samples",
        "",
        f"- Exact overlap codes: `{', '.join(samples['exact_code_overlap_codes']) or 'none'}`",
        f"- Parent overlap codes: `{', '.join(samples['parent_code_overlap_codes'][:20]) or 'none'}`",
        f"- Local parent codes needing review: `{', '.join(samples['local_parent_missing_from_public_codes']) or 'none'}`",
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
        "- Stores hashes, counts, and bounded code examples only.",
        "- Does not store the public source body or public account names.",
        "- Does not copy external code, clone repositories, create Odoo records, approve/apply/load charts, create accounts/taxes, post journals, or call AI models.",
        "",
    ])
    # Keep local/public summaries referenced so schema reviewers see the counts
    # without adding source names or bodies to the Markdown.
    assert local_summary["account_count"] == summary["local_account_count"]
    assert public_summary["unique_code_count"] == summary["public_code_count"]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--ref", default=DEFAULT_REF)
    parser.add_argument("--source-path", default=DEFAULT_SOURCE_PATH)
    parser.add_argument("--source-file", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    if args.source_file:
        source_text, metadata = read_source_file(args.source_file, args.repo, args.source_path, args.ref)
    else:
        source_text, metadata = fetch_github_source(args.repo, args.source_path, args.ref)
    package = build_package(root, source_text, metadata)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(package)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if package["review_status"] == "review_ready_not_accountant_approved" else 1


if __name__ == "__main__":
    raise SystemExit(main())

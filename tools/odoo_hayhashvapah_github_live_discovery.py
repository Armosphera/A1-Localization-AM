#!/usr/bin/env python3
"""Refresh live HayHashvapah GitHub discovery metadata.

This tool uses the authenticated GitHub CLI session to refresh repository and
path metadata for the SamStep74/Armosphera HayHashvapah search. It is designed
as a no-clone, no-source-body evidence artifact: it stores repository counts,
direct repo probe outcomes, tree path counters, and bounded path-name samples
only. It never stores credentials, file bodies, source rows, API responses from
Tax Service, or runnable connector secrets.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote


SCHEMA_VERSION = "odoo_armenia_hayhashvapah_github_live_discovery.v1"

OWNERS = ("SamStep74", "Armosphera")

DIRECT_MCP_REPO_PROBES = (
    "SamStep74/hayhashvapah-mcp",
    "SamStep74/hayhashvapah_mcp",
    "SamStep74/hayhashvapah",
    "Armosphera/hayhashvapah-mcp",
    "Armosphera/hayhashvapah_mcp",
    "Armosphera/hayhashvapah",
)

REPO_SEARCH_QUERIES = (
    "mcp user:SamStep74",
    "mcp user:Armosphera",
    "hayhashvapah user:SamStep74",
    "hayhashvapah user:Armosphera",
)

PATH_PROBE_REPOS = (
    "SamStep74/A1-Platform",
    "SamStep74/A1-Suite-Local-ANT",
    "Armosphera/A1-SMB-HH-HY-MAX",
    "Armosphera/A1-Suite-Local-MAX",
    "Armosphera/A1-Platform-MAX",
    "Armosphera/A1-SMB-CRM-HY-MAX",
)

PATH_PATTERNS = {
    "mcp_path_count": re.compile(r"mcp", re.IGNORECASE),
    "hayhashvapah_path_count": re.compile(r"hayhashvapah", re.IGNORECASE),
    "taxservice_or_invoice_path_count": re.compile(r"taxservice|einvoice|invoice", re.IGNORECASE),
    "integration_or_adapter_path_count": re.compile(
        r"integration|adapter|provider|oauth|config-vault",
        re.IGNORECASE,
    ),
}
SAMPLE_PATH_PATTERN = re.compile(
    r"hayhashvapah|einvoice|taxservice|invoice|integration|adapter|provider|oauth|config-vault|mcp",
    re.IGNORECASE,
)


def run_gh(args: list[str]) -> tuple[int, str, str]:
    command = ["gh", *args]
    completed = subprocess.run(command, text=True, capture_output=True, check=False)
    return completed.returncode, completed.stdout, completed.stderr


def parse_json(stdout: str) -> object:
    if not stdout.strip():
        return {}
    return json.loads(stdout)


def gh_user() -> str:
    rc, stdout, _stderr = run_gh(["api", "user", "--jq", ".login"])
    return stdout.strip() if rc == 0 else ""


def classify_error(stderr: str) -> str:
    text = stderr.lower()
    if "not found" in text or "could not resolve" in text:
        return "repository_not_resolved"
    if "authentication" in text or "login" in text or "bad credentials" in text:
        return "authentication_failed"
    if "rate limit" in text:
        return "github_rate_limited"
    return "gh_error"


def repo_list(owner: str) -> dict:
    rc, stdout, stderr = run_gh([
        "repo",
        "list",
        owner,
        "--limit",
        "200",
        "--json",
        "name,visibility,isPrivate,url,updatedAt,defaultBranchRef,primaryLanguage",
    ])
    if rc != 0:
        return {
            "owner": owner,
            "status": classify_error(stderr),
            "visible_repository_count": 0,
            "public_repository_count": 0,
            "private_repository_count": 0,
            "hayhashvapah_or_mcp_name_count": 0,
            "repositories": [],
        }
    repositories = parse_json(stdout)
    rows = []
    for row in repositories:
        language = row.get("primaryLanguage") or {}
        branch = row.get("defaultBranchRef") or {}
        rows.append({
            "name": row.get("name", ""),
            "url": row.get("url", ""),
            "visibility": "private" if row.get("isPrivate") else "public",
            "default_branch": branch.get("name", ""),
            "language": language.get("name", ""),
            "updated_at": row.get("updatedAt", ""),
        })
    return {
        "owner": owner,
        "status": "ok",
        "visible_repository_count": len(rows),
        "public_repository_count": sum(1 for row in repositories if not row.get("isPrivate")),
        "private_repository_count": sum(1 for row in repositories if row.get("isPrivate")),
        "hayhashvapah_or_mcp_name_count": sum(
            1
            for row in rows
            if "mcp" in row["name"].lower() or "hayhashvapah" in row["name"].lower()
        ),
        "repositories": rows,
    }


def repo_search(query: str) -> dict:
    rc, stdout, stderr = run_gh([
        "search",
        "repos",
        query,
        "--json",
        "fullName,visibility,url",
        "--limit",
        "20",
    ])
    if rc != 0:
        return {
            "query": query,
            "status": classify_error(stderr),
            "result_count": 0,
            "repositories": [],
        }
    rows = parse_json(stdout)
    repositories = [
        {
            "full_name": row.get("fullName", ""),
            "url": row.get("url", ""),
            "visibility": row.get("visibility", ""),
        }
        for row in rows
    ]
    return {
        "query": query,
        "status": "ok",
        "result_count": len(repositories),
        "repositories": repositories,
    }


def direct_probe(repo: str) -> dict:
    rc, stdout, stderr = run_gh(["api", f"repos/{repo}"])
    if rc != 0:
        return {
            "repo": repo,
            "status": classify_error(stderr),
            "resolved_by_current_auth": False,
        }
    data = parse_json(stdout)
    return {
        "repo": repo,
        "status": "resolved",
        "resolved_by_current_auth": True,
        "url": data.get("html_url", ""),
        "visibility": "private" if data.get("private") else "public",
        "default_branch": data.get("default_branch", ""),
        "pushed_at": data.get("pushed_at", ""),
        "updated_at": data.get("updated_at", ""),
        "language": data.get("language", ""),
    }


def path_probe(repo: str) -> dict:
    meta_rc, meta_stdout, meta_stderr = run_gh(["api", f"repos/{repo}"])
    if meta_rc != 0:
        return {
            "repo": repo,
            "status": classify_error(meta_stderr),
            "resolved_by_current_auth": False,
            "total_path_count": 0,
        }
    meta = parse_json(meta_stdout)
    branch = meta.get("default_branch") or "HEAD"
    encoded_branch = quote(branch, safe="")
    branch_sha = ""
    branch_committed_at = ""
    branch_rc, branch_stdout, _branch_stderr = run_gh([
        "api",
        f"repos/{repo}/branches/{encoded_branch}",
    ])
    if branch_rc == 0:
        branch_data = parse_json(branch_stdout)
        branch_commit = branch_data.get("commit") or {}
        branch_sha = branch_commit.get("sha", "")
        commit_detail = branch_commit.get("commit") or {}
        committer = commit_detail.get("committer") or {}
        branch_committed_at = committer.get("date", "")
    tree_rc, tree_stdout, tree_stderr = run_gh([
        "api",
        f"repos/{repo}/git/trees/{encoded_branch}?recursive=1",
    ])
    if tree_rc != 0:
        return {
            "repo": repo,
            "status": classify_error(tree_stderr),
            "resolved_by_current_auth": True,
            "url": meta.get("html_url", ""),
            "visibility": "private" if meta.get("private") else "public",
            "default_branch": branch,
            "head_sha": branch_sha,
            "head_committed_at": branch_committed_at,
            "total_path_count": 0,
        }
    tree = parse_json(tree_stdout)
    paths = [
        row.get("path", "")
        for row in tree.get("tree", [])
        if row.get("path") and row.get("type") in {"blob", "tree"}
    ]
    samples = [path for path in paths if SAMPLE_PATH_PATTERN.search(path)][:10]
    counts = {
        key: sum(1 for path in paths if pattern.search(path))
        for key, pattern in PATH_PATTERNS.items()
    }
    return {
        "repo": repo,
        "status": "ok",
        "resolved_by_current_auth": True,
        "url": meta.get("html_url", ""),
        "visibility": "private" if meta.get("private") else "public",
        "default_branch": branch,
        "head_ref": branch_sha or meta.get("pushed_at", ""),
        "head_sha": branch_sha,
        "head_committed_at": branch_committed_at,
        "updated_at": meta.get("updated_at", ""),
        "language": meta.get("language", ""),
        "tree_truncated": bool(tree.get("truncated")),
        "total_path_count": len(paths),
        **counts,
        "sample_paths": samples,
    }


def build_snapshot() -> dict:
    generated_at = datetime.now(timezone.utc).isoformat()
    gh_available = bool(shutil.which("gh"))
    if not gh_available:
        return {
            "schema": SCHEMA_VERSION,
            "generated_at": generated_at,
            "discovery_status": "gh_unavailable",
            "summary": {
                "auth_account": "",
                "owner_count": len(OWNERS),
                "visible_repository_count": 0,
                "public_repository_count": 0,
                "private_repository_count": 0,
                "direct_mcp_repo_probe_count": len(DIRECT_MCP_REPO_PROBES),
                "direct_mcp_repo_resolved_count": 0,
                "repo_search_query_count": len(REPO_SEARCH_QUERIES),
                "repo_search_mcp_hit_count": 0,
                "path_probe_count": len(PATH_PROBE_REPOS),
                "path_probe_resolved_count": 0,
                "path_probe_mcp_hit_count": 0,
                "path_probe_hayhash_or_invoice_hit_count": 0,
                "standalone_hayhashvapah_mcp_repo_discovered": False,
                "private_hayhashvapah_app_repo_discovered": False,
                "github_metadata_refresh_performed": False,
            },
            "owners": {},
            "repo_searches": [],
            "direct_mcp_repo_probes": [],
            "path_probes": [],
            "recommended_answer": "Install/authenticate GitHub CLI before refreshing private discovery.",
            "safety": safety(github_metadata_refresh_performed=False),
        }

    owners = {owner: repo_list(owner) for owner in OWNERS}
    searches = [repo_search(query) for query in REPO_SEARCH_QUERIES]
    direct_probes = [direct_probe(repo) for repo in DIRECT_MCP_REPO_PROBES]
    path_probes = [path_probe(repo) for repo in PATH_PROBE_REPOS]
    standalone_mcp_resolved = [
        row for row in direct_probes if row.get("resolved_by_current_auth")
    ]
    mcp_repo_search_hits = [
        result
        for search in searches
        if search.get("query", "").startswith("mcp ")
        for result in search.get("repositories", [])
    ]
    hayhash_or_invoice_path_hits = sum(
        int(row.get("hayhashvapah_path_count") or 0)
        + int(row.get("taxservice_or_invoice_path_count") or 0)
        for row in path_probes
    )
    private_app = next(
        (row for row in path_probes if row.get("repo") == "Armosphera/A1-SMB-HH-HY-MAX"),
        {},
    )
    suite_app = next(
        (row for row in path_probes if row.get("repo") == "Armosphera/A1-Suite-Local-MAX"),
        {},
    )
    visible_count = sum(int(row.get("visible_repository_count") or 0) for row in owners.values())
    public_count = sum(int(row.get("public_repository_count") or 0) for row in owners.values())
    private_count = sum(int(row.get("private_repository_count") or 0) for row in owners.values())
    path_mcp_hits = sum(int(row.get("mcp_path_count") or 0) for row in path_probes)
    auth_account = gh_user()
    mcp_discovered = bool(standalone_mcp_resolved or mcp_repo_search_hits or path_mcp_hits)
    recommended_answer = (
        "Keep Odoo runtime blocked: current GitHub auth found HayHashvapah product/API "
        "surfaces but no standalone MCP repository or MCP path. Treat the private MAX app "
        "as API-adapter review evidence until an exact MCP repo/path or approved API "
        "adapter contract is supplied."
    )
    if mcp_discovered:
        recommended_answer = (
            "Do not enable runtime yet: the live refresh found a possible MCP signal, "
            "so pin the exact repo/ref/path and complete connector, credential, sandbox, "
            "and SRC review before any Odoo call is allowed."
        )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": generated_at,
        "discovery_status": "metadata_refresh_complete",
        "source": "GitHub CLI live metadata refresh; no repository clone and no source-body storage",
        "summary": {
            "auth_account": auth_account,
            "owner_count": len(owners),
            "visible_repository_count": visible_count,
            "public_repository_count": public_count,
            "private_repository_count": private_count,
            "samstep74_visible_repository_count": owners.get("SamStep74", {}).get("visible_repository_count", 0),
            "armosphera_visible_repository_count": owners.get("Armosphera", {}).get("visible_repository_count", 0),
            "armosphera_private_repository_count": owners.get("Armosphera", {}).get("private_repository_count", 0),
            "direct_mcp_repo_probe_count": len(direct_probes),
            "direct_mcp_repo_resolved_count": len(standalone_mcp_resolved),
            "repo_search_query_count": len(searches),
            "repo_search_mcp_hit_count": len(mcp_repo_search_hits),
            "path_probe_count": len(path_probes),
            "path_probe_resolved_count": sum(1 for row in path_probes if row.get("resolved_by_current_auth")),
            "path_probe_mcp_hit_count": path_mcp_hits,
            "path_probe_hayhash_or_invoice_hit_count": hayhash_or_invoice_path_hits,
            "standalone_hayhashvapah_mcp_repo_discovered": bool(standalone_mcp_resolved or mcp_repo_search_hits),
            "mcp_path_discovered": bool(path_mcp_hits),
            "private_hayhashvapah_app_repo_discovered": bool(private_app.get("resolved_by_current_auth")),
            "private_hayhashvapah_app_repo_url": private_app.get("url", ""),
            "private_hayhashvapah_app_total_path_count": private_app.get("total_path_count", 0),
            "private_hayhashvapah_app_mcp_path_count": private_app.get("mcp_path_count", 0),
            "private_hayhashvapah_app_invoice_path_count": private_app.get("taxservice_or_invoice_path_count", 0),
            "private_suite_hayhashvapah_path_count": suite_app.get("hayhashvapah_path_count", 0),
            "github_metadata_refresh_performed": True,
        },
        "owners": owners,
        "repo_searches": searches,
        "direct_mcp_repo_probes": direct_probes,
        "path_probes": path_probes,
        "recommended_answer": recommended_answer,
        "next_actions": [
            "Use the live snapshot as discovery evidence in the HayHashvapah connector review.",
            "Keep Odoo MCP, private API, and taxservice.am calls disabled until the exact runtime contract is approved.",
            "If a separate MCP server exists, provide its exact GitHub URL, ref, server path, transport, and reviewed tool schemas.",
            "If the private HayHashvapah MAX app is the intended runtime, approve the HTTP/API adapter contract instead of treating it as MCP.",
        ],
        "safety": safety(github_metadata_refresh_performed=True),
    }


def safety(github_metadata_refresh_performed: bool) -> dict:
    return {
        "metadata_only": True,
        "github_metadata_refresh_performed": github_metadata_refresh_performed,
        "uses_authenticated_github_cli": github_metadata_refresh_performed,
        "stores_repo_names_and_path_names_only": True,
        "clones_repositories": False,
        "reads_file_bodies": False,
        "stores_file_bodies": False,
        "copies_external_code": False,
        "stores_credentials": False,
        "stores_private_keys": False,
        "starts_mcp_server": False,
        "connects_to_mcp": False,
        "connects_to_taxservice": False,
        "calls_private_product_api": False,
        "creates_odoo_records": False,
        "mutates_odoo_records": False,
        "approves_connector_contract": False,
        "clears_owner_gates": False,
        "posts_journals": False,
        "files_tax_returns": False,
    }


def render_markdown(snapshot: dict) -> str:
    summary = snapshot.get("summary") or {}
    lines = [
        "# Odoo Armenia HayHashvapah GitHub Live Discovery",
        "",
        f"Generated: `{snapshot.get('generated_at', '')}`",
        f"Schema: `{snapshot.get('schema', '')}`",
        f"Status: `{snapshot.get('discovery_status', '')}`",
        "",
        "## Summary",
        "",
        f"- GitHub auth account: `{summary.get('auth_account') or 'unknown'}`.",
        f"- Visible repositories: `{summary.get('visible_repository_count', 0)}` total, `{summary.get('public_repository_count', 0)}` public, `{summary.get('private_repository_count', 0)}` private.",
        f"- SamStep74 visible repositories: `{summary.get('samstep74_visible_repository_count', 0)}`.",
        f"- Armosphera visible repositories: `{summary.get('armosphera_visible_repository_count', 0)}`, private `{summary.get('armosphera_private_repository_count', 0)}`.",
        f"- Direct MCP repo probes: `{summary.get('direct_mcp_repo_resolved_count', 0)}` resolved / `{summary.get('direct_mcp_repo_probe_count', 0)}` checked.",
        f"- Repo-search MCP hits: `{summary.get('repo_search_mcp_hit_count', 0)}`.",
        f"- Path probes: `{summary.get('path_probe_resolved_count', 0)}` resolved / `{summary.get('path_probe_count', 0)}` checked.",
        f"- MCP path hits: `{summary.get('path_probe_mcp_hit_count', 0)}`.",
        f"- HayHashvapah/invoice path hits: `{summary.get('path_probe_hayhash_or_invoice_hit_count', 0)}`.",
        f"- Private HayHashvapah MAX app discovered: `{str(summary.get('private_hayhashvapah_app_repo_discovered')).lower()}`.",
        f"- Private suite HayHashvapah path count: `{summary.get('private_suite_hayhashvapah_path_count', 0)}`.",
        f"- Standalone HayHashvapah MCP repo discovered: `{str(summary.get('standalone_hayhashvapah_mcp_repo_discovered')).lower()}`.",
        "",
        "## Direct MCP Repo Probes",
        "",
        "| Repo | Resolved | Status |",
        "| --- | --- | --- |",
    ]
    for row in snapshot.get("direct_mcp_repo_probes") or []:
        lines.append(
            f"| `{row.get('repo', '')}` | `{str(row.get('resolved_by_current_auth')).lower()}` | `{row.get('status', '')}` |"
        )
    lines.extend([
        "",
        "## Path Probes",
        "",
        "| Repo | Paths | MCP | HayHashvapah | Tax/Invoice | Integration/Adapter |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in snapshot.get("path_probes") or []:
        lines.append(
            f"| `{row.get('repo', '')}` | `{row.get('total_path_count', 0)}` | "
            f"`{row.get('mcp_path_count', 0)}` | `{row.get('hayhashvapah_path_count', 0)}` | "
            f"`{row.get('taxservice_or_invoice_path_count', 0)}` | "
            f"`{row.get('integration_or_adapter_path_count', 0)}` |"
        )
    lines.extend([
        "",
        "## Recommended Answer",
        "",
        snapshot.get("recommended_answer", ""),
        "",
        "## Safety",
        "",
        "- Metadata-only GitHub refresh: repository names, counts, and bounded path-name samples only.",
        "- Does not clone repositories, store file bodies, store credentials, start MCP, call Tax Service, create Odoo records, clear owner gates, post journals, or file returns.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    snapshot = build_snapshot()
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(snapshot)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

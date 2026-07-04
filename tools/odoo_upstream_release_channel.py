#!/usr/bin/env python3
"""Build a read-only Odoo upstream release-channel proof.

Odoo Community source installs track the public Community repository, whose
stable branch for the current major release is `19.0`. Odoo also publishes
SaaS minor release notes and `saas-19.x` branches. This proof makes that split
explicit so the Armenia localization can stay synchronized with the open-source
Community branch while watching SaaS release drift for follow-up review.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_upstream_release_channel.v1"
ODOO_RELEASE_NOTES_URL = "https://www.odoo.com/page/release-notes"
ODOO_SOURCE_INSTALL_URL = "https://www.odoo.com/documentation/19.0/administration/on_premise/source.html"
ODOO_RELEASE_NOTE_PAGE_TEMPLATE = "https://www.odoo.com/odoo-{slug}-release-notes"
ODOO_GITHUB_BRANCHES_URL = "https://github.com/odoo/odoo/branches/all?query=19"
TRACKED_COMMUNITY_BRANCH = "19.0"
PROBED_RELEASE_NOTE_SLUGS = ("19", "19-1", "19-2", "19-3", "19-4", "19-5")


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
        return {"ok": False, "returncode": None, "stdout": "", "stderr": str(exc)}
    return {
        "ok": completed.returncode == 0,
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def fetch_url(url: str, timeout: float = 20.0) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "odoo-armenia-release-channel-proof/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            return {
                "ok": True,
                "status": int(response.status),
                "url": url,
                "text": body,
                "error": "",
            }
    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "status": int(exc.code),
            "url": url,
            "text": "",
            "error": str(exc),
        }
    except Exception as exc:  # pragma: no cover - network depends on operator environment.
        return {
            "ok": False,
            "status": 0,
            "url": url,
            "text": "",
            "error": str(exc),
        }


def html_to_text(html: str) -> str:
    without_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", without_scripts)
    return re.sub(r"\s+", " ", text).strip()


def parse_release_notes(text: str) -> list[dict]:
    releases = []
    pattern = re.compile(
        r"Version\s+(?P<version>19(?:\.[0-9]+)?)\s+Released\s+(?P<released>[A-Za-z]+\s+[0-9]{4})"
    )
    for match in pattern.finditer(text):
        version = match.group("version")
        if version == "19":
            version = "19.0"
        releases.append({
            "version": version,
            "released": match.group("released"),
        })
    unique = {}
    for release in releases:
        unique[release["version"]] = release
    return sorted(unique.values(), key=lambda release: version_tuple(release["version"]))


def version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.replace("saas-", "").split(".") if part.isdigit())


def slug_to_version(slug: str) -> str:
    if slug == "19":
        return "19.0"
    return slug.replace("-", ".")


def probe_release_note_pages(timeout: float) -> list[dict]:
    rows = []
    for slug in PROBED_RELEASE_NOTE_SLUGS:
        url = ODOO_RELEASE_NOTE_PAGE_TEMPLATE.format(slug=slug)
        fetched = fetch_url(url, timeout=timeout)
        rows.append({
            "version": slug_to_version(slug),
            "url": url,
            "status": fetched["status"],
            "exists": fetched["status"] == 200,
            "error": fetched["error"],
        })
    return rows


def collect_git(root: Path) -> dict:
    odoo_path = root / "upstream" / "odoo"
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], odoo_path)
    head = run(["git", "rev-parse", "HEAD"], odoo_path)
    remote_19 = run(["git", "ls-remote", "--heads", "origin", TRACKED_COMMUNITY_BRANCH], odoo_path, timeout=90)
    remote_channels = run(
        ["git", "ls-remote", "--heads", "origin", TRACKED_COMMUNITY_BRANCH, "saas-19.*"],
        odoo_path,
        timeout=90,
    )
    dirty = run(["git", "status", "--porcelain"], odoo_path)
    remote_19_head = ""
    if remote_19["ok"] and remote_19["stdout"]:
        remote_19_head = remote_19["stdout"].split()[0]
    branches = []
    if remote_channels["ok"] and remote_channels["stdout"]:
        for line in remote_channels["stdout"].splitlines():
            parts = line.split()
            if len(parts) != 2:
                continue
            branches.append({
                "sha": parts[0],
                "ref": parts[1],
                "name": parts[1].removeprefix("refs/heads/"),
            })
    return {
        "local_branch": branch["stdout"] if branch["ok"] else "",
        "local_head": head["stdout"] if head["ok"] else "",
        "remote_19_head": remote_19_head,
        "synchronized_with_remote_19": bool(head["ok"] and head["stdout"] and remote_19_head and head["stdout"] == remote_19_head),
        "upstream_worktree_clean": dirty["ok"] and not dirty["stdout"],
        "upstream_dirty_paths": dirty["stdout"].splitlines() if dirty["stdout"] else [],
        "channel_branches": branches,
        "channel_branch_count": len(branches),
        "saas_branches": [branch for branch in branches if branch["name"].startswith("saas-19.")],
        "errors": {
            "branch": branch["stderr"],
            "head": head["stderr"],
            "remote_19": remote_19["stderr"],
            "remote_channels": remote_channels["stderr"],
            "dirty": dirty["stderr"],
        },
    }


def source_doc_flags(text: str) -> dict:
    return {
        "community_edition_listed": "Community edition" in text,
        "github_community_repository_listed": "GitHub Community repository" in text,
        "community_git_clone_listed": "github.com/odoo/odoo.git" in text,
        "enterprise_extra_addons_note_present": (
            "The Enterprise git repository does not contain the full Odoo source code" in text
        ),
        "python_310_or_later_present": "Python 3.10 or later" in text,
        "postgres_13_or_above_present": "PostgreSQL 13" in text or "13.0 or above" in text,
    }


def latest_existing_version(rows: list[dict]) -> str:
    existing = [row["version"] for row in rows if row.get("exists")]
    if not existing:
        return ""
    return sorted(existing, key=version_tuple)[-1]


def latest_saas_branch(branches: list[dict]) -> str:
    names = [branch["name"] for branch in branches if re.fullmatch(r"saas-19\.[0-9]+", branch["name"])]
    if not names:
        return ""
    return sorted(names, key=lambda name: version_tuple(name.removeprefix("saas-")))[-1]


def build_report(root: Path, *, live_check: bool = True, timeout: float = 20.0) -> dict:
    git = collect_git(root)
    release_notes_fetch = fetch_url(ODOO_RELEASE_NOTES_URL, timeout=timeout) if live_check else {
        "ok": False,
        "status": 0,
        "url": ODOO_RELEASE_NOTES_URL,
        "text": "",
        "error": "live_check_disabled",
    }
    source_doc_fetch = fetch_url(ODOO_SOURCE_INSTALL_URL, timeout=timeout) if live_check else {
        "ok": False,
        "status": 0,
        "url": ODOO_SOURCE_INSTALL_URL,
        "text": "",
        "error": "live_check_disabled",
    }
    release_text = html_to_text(release_notes_fetch.get("text") or "")
    source_text = html_to_text(source_doc_fetch.get("text") or "")
    releases = parse_release_notes(release_text)
    probed_pages = probe_release_note_pages(timeout) if live_check else []
    latest_release_note_version = latest_existing_version(probed_pages) or (
        sorted([release["version"] for release in releases], key=version_tuple)[-1] if releases else ""
    )
    latest_saas = latest_saas_branch(git.get("saas_branches") or [])
    source_flags = source_doc_flags(source_text)
    status = "pass" if (
        git["synchronized_with_remote_19"]
        and any(branch["name"] == TRACKED_COMMUNITY_BRANCH for branch in git["channel_branches"])
        and source_flags["community_edition_listed"]
        and source_flags["community_git_clone_listed"]
        and bool(latest_release_note_version)
    ) else "blocked"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "release_channel_status": status,
        "sources": {
            "odoo_release_notes": ODOO_RELEASE_NOTES_URL,
            "odoo_source_install_docs": ODOO_SOURCE_INSTALL_URL,
            "odoo_github_branches": ODOO_GITHUB_BRANCHES_URL,
            "git_remote": "https://github.com/odoo/odoo.git",
        },
        "summary": {
            "tracked_community_branch": TRACKED_COMMUNITY_BRANCH,
            "tracked_branch_present": any(branch["name"] == TRACKED_COMMUNITY_BRANCH for branch in git["channel_branches"]),
            "tracked_branch_synced": git["synchronized_with_remote_19"],
            "latest_release_note_version": latest_release_note_version,
            "latest_saas_branch": latest_saas,
            "saas_branch_count": len(git.get("saas_branches") or []),
            "release_note_page_latest_existing": latest_existing_version(probed_pages),
            "release_note_probe_count": len(probed_pages),
            "release_note_probe_200_count": len([row for row in probed_pages if row.get("exists")]),
            "source_docs_confirm_community_source": bool(
                source_flags["community_edition_listed"]
                and source_flags["github_community_repository_listed"]
                and source_flags["community_git_clone_listed"]
            ),
            "source_docs_confirm_enterprise_is_extra_addons": source_flags["enterprise_extra_addons_note_present"],
            "live_check_performed": bool(live_check),
            "saas_watch_required": bool(latest_saas and latest_saas != f"saas-{TRACKED_COMMUNITY_BRANCH}"),
        },
        "git": git,
        "release_notes": {
            "fetch_status": release_notes_fetch.get("status", 0),
            "fetch_ok": release_notes_fetch.get("ok", False),
            "parsed_releases": releases,
            "probed_pages": probed_pages,
        },
        "source_install_docs": {
            "fetch_status": source_doc_fetch.get("status", 0),
            "fetch_ok": source_doc_fetch.get("ok", False),
            "flags": source_flags,
        },
        "safety": {
            "read_only": True,
            "fetches_public_metadata_only": bool(live_check),
            "mutates_upstream_odoo": False,
            "checks_out_branches": False,
            "installs_modules": False,
            "updates_database": False,
            "posts_journals": False,
            "calls_ai_models": False,
            "stores_credentials": False,
            "stages_files": False,
            "commits": False,
        },
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Odoo Armenia Upstream Release Channel Proof",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Schema: `{report['schema']}`",
        f"Status: `{report['release_channel_status']}`",
        f"Tracked Community branch: `{summary['tracked_community_branch']}`",
        f"Tracked branch present: `{str(summary['tracked_branch_present']).lower()}`",
        f"Tracked branch synced: `{str(summary['tracked_branch_synced']).lower()}`",
        f"Latest public release-note page: `{summary['latest_release_note_version'] or 'unknown'}`",
        f"Latest upstream SaaS branch: `{summary['latest_saas_branch'] or 'none'}`",
        f"SaaS watch required: `{str(summary['saas_watch_required']).lower()}`",
        "",
        "## Release Notes",
        "",
        "| Version | Released |",
        "| --- | --- |",
    ]
    for release in report["release_notes"]["parsed_releases"]:
        lines.append(f"| `{release['version']}` | `{release['released']}` |")
    if not report["release_notes"]["parsed_releases"]:
        lines.append("| `none` | `not parsed` |")

    lines.extend([
        "",
        "## Release Page Probes",
        "",
        "| Version | HTTP | Exists | URL |",
        "| --- | --- | --- | --- |",
    ])
    for row in report["release_notes"]["probed_pages"]:
        lines.append(
            f"| `{row['version']}` | `{row['status']}` | `{str(row['exists']).lower()}` | "
            f"[link]({row['url']}) |"
        )
    if not report["release_notes"]["probed_pages"]:
        lines.append("| `none` | `0` | `false` | - |")

    lines.extend([
        "",
        "## Git Branches",
        "",
        "| Branch | SHA | Channel |",
        "| --- | --- | --- |",
    ])
    for branch in report["git"]["channel_branches"]:
        channel = "community_stable" if branch["name"] == TRACKED_COMMUNITY_BRANCH else "saas_watch"
        lines.append(f"| `{branch['name']}` | `{branch['sha']}` | `{channel}` |")

    flags = report["source_install_docs"]["flags"]
    lines.extend([
        "",
        "## Source Install Docs",
        "",
        f"- Community source listed: `{str(flags['community_edition_listed']).lower()}`",
        f"- GitHub Community repository listed: `{str(flags['github_community_repository_listed']).lower()}`",
        f"- Community git clone listed: `{str(flags['community_git_clone_listed']).lower()}`",
        f"- Enterprise documented as extra add-ons: `{str(flags['enterprise_extra_addons_note_present']).lower()}`",
        "",
        "## Safety",
        "",
        "- Read-only public metadata and local git reference proof.",
        "- Does not check out SaaS branches, install modules, update the database, post journals, stage files, or commit.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    parser.add_argument("--no-live-check", action="store_true")
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    root = args.root.resolve()
    report = build_report(root, live_check=not args.no_live_check, timeout=args.timeout)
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

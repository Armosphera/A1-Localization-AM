#!/usr/bin/env python3
"""Build a metadata-only live discovery catalog for Armenia RAG sources.

This tool verifies the four seeded Armenian accounting/tax source domains at
the URL/robots metadata layer only. It fetches each seeded homepage, safe
homepage URL variants, and robots.txt, extracts bounded headers/title/robots
signals, and discards response bodies. It does not crawl pages, follow links,
store source text, index content, call models, write Odoo records, approve
sources, post journals, or file anything.
"""

from __future__ import annotations

import argparse
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_rag_source_discovery_catalog.v1"
AI_SOURCES_XML = "custom-addons/l10n_am_ai/data/ai_sources.xml"
REQUIRED_SOURCE_DOMAINS = (
    "arlis.am",
    "petekamutner.am",
    "datalex.am",
    "accountant.am",
)
DEFAULT_TIMEOUT_SECONDS = 12
DEFAULT_VARIANT_TIMEOUT_SECONDS = 6
DEFAULT_MAX_READ_BYTES = 64 * 1024
USER_AGENT = (
    "OdooArmeniaMetadataDiscovery/1.0 "
    "(metadata-only; homepage-and-robots; no-crawl)"
)
HEADER_ALLOWLIST = {
    "content-type",
    "content-language",
    "last-modified",
    "etag",
    "cache-control",
    "expires",
    "x-robots-tag",
}


class TitleAndRobotsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._title_parts: list[str] = []
        self.meta_robots = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self._in_title = True
            return
        if tag.lower() != "meta":
            return
        attr_map = {name.lower(): value or "" for name, value in attrs}
        if attr_map.get("name", "").lower() == "robots" and not self.meta_robots:
            self.meta_robots = normalize_space(attr_map.get("content", ""))[:180]

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and len(" ".join(self._title_parts)) < 300:
            self._title_parts.append(data)

    @property
    def title(self) -> str:
        return normalize_space(" ".join(self._title_parts))[:180]


def normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    return (field.text or "").strip() if field is not None and field.text else ""


def xml_bool(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes"}


def host_domain(url: str) -> str:
    hostname = urllib.parse.urlparse(url).hostname or url
    return hostname.removeprefix("www.").lower()


def root_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc or parsed.path
    return urllib.parse.urlunparse((scheme, netloc, "/", "", "", ""))


def source_url_candidates(url: str) -> list[str]:
    parsed = urllib.parse.urlparse(root_url(url))
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc
    hostname = parsed.hostname or netloc
    if not hostname:
        return [url]
    candidates = [root_url(url)]
    if hostname.startswith("www."):
        candidates.append(urllib.parse.urlunparse((scheme, hostname.removeprefix("www."), "/", "", "", "")))
    else:
        candidates.append(urllib.parse.urlunparse((scheme, f"www.{hostname}", "/", "", "", "")))
    if scheme == "https":
        candidates.append(urllib.parse.urlunparse(("http", hostname, "/", "", "", "")))
    seen = set()
    unique = []
    for candidate in candidates:
        if candidate not in seen:
            seen.add(candidate)
            unique.append(candidate)
    return unique


def load_sources(root: Path) -> list[dict]:
    tree = ET.parse(root / AI_SOURCES_XML)
    sources = []
    for record in tree.findall(".//record[@model='l10n_am.ai.source']"):
        url = xml_field(record, "url")
        sources.append({
            "xml_id": record.attrib.get("id", ""),
            "name": xml_field(record, "name"),
            "url": url,
            "domain": host_domain(url),
            "source_type": xml_field(record, "source_type"),
            "authority_rank": int(xml_field(record, "authority_rank") or 0),
            "crawl_allowed": xml_bool(xml_field(record, "crawl_allowed")),
            "index_allowed": xml_bool(xml_field(record, "index_allowed")),
            "notes": xml_field(record, "notes"),
        })
    return sorted(sources, key=lambda item: (item["authority_rank"], item["xml_id"]))


def selected_headers(headers) -> dict:
    selected = {}
    for key, value in headers.items():
        normalized_key = key.lower()
        if normalized_key in HEADER_ALLOWLIST:
            selected[normalized_key] = normalize_space(value)[:240]
    return selected


def decode_payload(payload: bytes, headers: dict) -> str:
    content_type = headers.get("content-type", "")
    match = re.search(r"charset=([^;\s]+)", content_type, flags=re.IGNORECASE)
    encodings = [match.group(1)] if match else []
    encodings.extend(["utf-8", "windows-1252"])
    for encoding in encodings:
        try:
            return payload.decode(encoding, errors="replace")
        except LookupError:
            continue
    return payload.decode("utf-8", errors="replace")


def fetch_bounded(url: str, timeout: int, max_read_bytes: int) -> tuple[dict, bytes]:
    started = time.monotonic()
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,text/plain,application/xhtml+xml;q=0.9,*/*;q=0.1",
        },
        method="GET",
    )
    base = {
        "url": url,
        "attempted": True,
        "ok": False,
        "status": 0,
        "final_url": "",
        "redirected": False,
        "headers": {},
        "bytes_read": 0,
        "duration_ms": 0,
        "error_type": "",
        "error": "",
    }
    payload = b""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read(max_read_bytes)
            status = int(getattr(response, "status", 0) or response.getcode() or 0)
            final_url = response.geturl() or url
            headers = selected_headers(response.headers)
            base.update({
                "ok": 200 <= status < 400,
                "status": status,
                "final_url": final_url,
                "redirected": final_url != url,
                "headers": headers,
                "bytes_read": len(payload),
            })
    except urllib.error.HTTPError as exc:
        payload = exc.read(max_read_bytes)
        final_url = exc.geturl() or url
        headers = selected_headers(exc.headers)
        base.update({
            "status": int(exc.code or 0),
            "final_url": final_url,
            "redirected": final_url != url,
            "headers": headers,
            "bytes_read": len(payload),
            "error_type": "http_error",
            "error": str(exc.reason or exc),
        })
    except urllib.error.URLError as exc:
        base.update({
            "error_type": "url_error",
            "error": normalize_space(str(exc.reason or exc))[:240],
        })
    except (TimeoutError, socket.timeout):
        base.update({
            "error_type": "timeout",
            "error": f"timeout after {timeout}s",
        })
    except ssl.SSLError as exc:
        base.update({
            "error_type": "ssl_error",
            "error": normalize_space(str(exc))[:240],
        })
    except OSError as exc:
        base.update({
            "error_type": exc.__class__.__name__,
            "error": normalize_space(str(exc))[:240],
        })
    finally:
        base["duration_ms"] = int((time.monotonic() - started) * 1000)
    return base, payload


def homepage_metadata(url: str, timeout: int, max_read_bytes: int) -> dict:
    result, payload = fetch_bounded(url, timeout, max_read_bytes)
    result["metadata_extraction"] = "title_and_meta_robots_only_then_discard_body"
    result["title"] = ""
    result["meta_robots"] = ""
    content_type = result.get("headers", {}).get("content-type", "")
    if payload and ("html" in content_type or not content_type):
        parser = TitleAndRobotsParser()
        parser.feed(decode_payload(payload, result.get("headers", {})))
        result["title"] = parser.title
        result["meta_robots"] = parser.meta_robots
    return result


def homepage_candidate_metadata(url: str, timeout: int, max_read_bytes: int) -> dict:
    result = homepage_metadata(url, timeout, max_read_bytes)
    return {
        "url": result["url"],
        "attempted": result["attempted"],
        "ok": result["ok"],
        "status": result["status"],
        "final_url": result["final_url"],
        "redirected": result["redirected"],
        "headers": result["headers"],
        "duration_ms": result["duration_ms"],
        "error_type": result["error_type"],
        "error": result["error"],
        "title": result["title"],
        "metadata_extraction": "title_and_status_only_then_discard_body",
    }


def select_best_homepage_candidate(candidates: list[dict]) -> dict:
    for candidate in candidates:
        if candidate.get("ok") and urllib.parse.urlparse(candidate.get("url", "")).scheme == "https":
            return candidate
    for candidate in candidates:
        if candidate.get("ok"):
            return candidate
    return candidates[0] if candidates else {}


def parse_robots(text: str) -> dict:
    directive_count = 0
    sitemap_hosts: set[str] = set()
    sitemap_count = 0
    user_agent_star_present = False
    user_agent_star_disallow_all = False
    active_agents: list[str] = []
    active_rules_seen = False

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, value = line.split(":", 1)
        field = field.strip().lower()
        value = value.strip()
        if field == "user-agent":
            directive_count += 1
            agent = value.lower()
            if active_rules_seen:
                active_agents = [agent]
                active_rules_seen = False
            else:
                active_agents.append(agent)
            if agent == "*":
                user_agent_star_present = True
            continue
        if field in {"allow", "disallow"}:
            directive_count += 1
            active_rules_seen = True
            if "*" in active_agents and field == "disallow" and value == "/":
                user_agent_star_disallow_all = True
            continue
        if field == "sitemap":
            directive_count += 1
            sitemap_count += 1
            hostname = urllib.parse.urlparse(value).hostname
            if hostname:
                sitemap_hosts.add(hostname.lower())

    return {
        "line_count": len(text.splitlines()),
        "directive_count": directive_count,
        "sitemap_count": sitemap_count,
        "sitemap_hosts": sorted(sitemap_hosts)[:10],
        "user_agent_star_present": user_agent_star_present,
        "user_agent_star_disallow_all": user_agent_star_disallow_all,
        "crawl_policy_signal": (
            "robots_disallow_all"
            if user_agent_star_disallow_all
            else "robots_metadata_review_required"
        ),
    }


def robots_metadata(base_url: str, timeout: int, max_read_bytes: int) -> dict:
    parsed = urllib.parse.urlparse(base_url)
    robots_url = urllib.parse.urlunparse((
        parsed.scheme or "https",
        parsed.netloc,
        "/robots.txt",
        "",
        "",
        "",
    ))
    result, payload = fetch_bounded(robots_url, timeout, max_read_bytes)
    result["metadata_extraction"] = "robots_directives_only_then_discard_body"
    result["robots"] = {
        "line_count": 0,
        "directive_count": 0,
        "sitemap_count": 0,
        "sitemap_hosts": [],
        "user_agent_star_present": False,
        "user_agent_star_disallow_all": False,
        "crawl_policy_signal": "robots_unavailable_review_required",
    }
    content_type = result.get("headers", {}).get("content-type", "")
    if payload and (
        result.get("status") == 200
        or "text/plain" in content_type
        or "text/html" in content_type
        or not content_type
    ):
        result["robots"] = parse_robots(decode_payload(payload, result.get("headers", {})))
    return result


def build_source_rows(
    root: Path,
    timeout: int,
    variant_timeout: int,
    max_read_bytes: int,
) -> list[dict]:
    rows = []
    for source in load_sources(root):
        homepage = homepage_metadata(source["url"], timeout, max_read_bytes)
        robots = robots_metadata(source["url"], timeout, max_read_bytes)
        candidate_urls = source_url_candidates(source["url"])
        homepage_candidates = []
        for candidate_url in candidate_urls:
            if root_url(candidate_url) == root_url(homepage["url"]):
                homepage_candidates.append({
                    "url": homepage["url"],
                    "attempted": homepage["attempted"],
                    "ok": homepage["ok"],
                    "status": homepage["status"],
                    "final_url": homepage["final_url"],
                    "redirected": homepage["redirected"],
                    "headers": homepage["headers"],
                    "duration_ms": homepage["duration_ms"],
                    "error_type": homepage["error_type"],
                    "error": homepage["error"],
                    "title": homepage["title"],
                    "metadata_extraction": "title_and_status_only_then_discard_body",
                })
            else:
                homepage_candidates.append(
                    homepage_candidate_metadata(candidate_url, variant_timeout, max_read_bytes)
                )
        best_candidate = select_best_homepage_candidate(homepage_candidates)
        recommended_url = best_candidate.get("url") or source["url"]
        recommended_status = (
            "reachable"
            if best_candidate.get("ok")
            else "review_required"
        )
        rows.append({
            **source,
            "homepage_metadata": homepage,
            "robots_metadata": robots,
            "homepage_url_candidates": homepage_candidates,
            "recommended_homepage_url": recommended_url,
            "recommended_homepage_url_status": recommended_status,
            "seeded_url_matches_recommended": root_url(source["url"]) == root_url(recommended_url),
            "approval_scope": "metadata_only_now_crawl_index_after_legal_review",
            "policy_recommendation": (
                "keep_metadata_only_until_owner_legal_robots_storage_crawl_index_approvals"
            ),
            "activation_status": "blocked_pending_source_policy",
        })
    return rows


def build_catalog(
    root: Path,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    variant_timeout: int = DEFAULT_VARIANT_TIMEOUT_SECONDS,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> dict:
    rows = build_source_rows(root, timeout, variant_timeout, max_read_bytes)
    domains_present = [row["domain"] for row in rows]
    required_present = [domain for domain in REQUIRED_SOURCE_DOMAINS if domain in domains_present]
    required_missing = [domain for domain in REQUIRED_SOURCE_DOMAINS if domain not in domains_present]
    required_rows = [row for row in rows if row["domain"] in REQUIRED_SOURCE_DOMAINS]

    homepage_attempted = sum(1 for row in required_rows if row["homepage_metadata"].get("attempted"))
    robots_attempted = sum(1 for row in required_rows if row["robots_metadata"].get("attempted"))
    homepage_reachable = sum(1 for row in required_rows if row["homepage_metadata"].get("ok"))
    robots_reachable = sum(1 for row in required_rows if row["robots_metadata"].get("ok"))
    robots_missing = sum(1 for row in required_rows if row["robots_metadata"].get("status") == 404)
    homepage_variant_attempted = sum(
        len(row.get("homepage_url_candidates") or [])
        for row in required_rows
    )
    homepage_variant_reachable = sum(
        1
        for row in required_rows
        for candidate in row.get("homepage_url_candidates") or []
        if candidate.get("ok")
    )
    canonical_url_candidates = sum(
        1
        for row in required_rows
        if row.get("recommended_homepage_url_status") == "reachable"
    )
    seeded_url_needs_review = sum(
        1
        for row in required_rows
        if not row.get("seeded_url_matches_recommended")
    )
    network_errors = sum(
        1
        for row in required_rows
        for key in ("homepage_metadata", "robots_metadata")
        if row[key].get("error_type") and row[key].get("status") == 0
    )
    crawl_allowed = sum(1 for row in required_rows if row["crawl_allowed"])
    index_allowed = sum(1 for row in required_rows if row["index_allowed"])
    metadata_only_recommendations = sum(
        1
        for row in required_rows
        if row["policy_recommendation"].startswith("keep_metadata_only")
    )

    gates = {
        "source_seed_file_present": "pass" if (root / AI_SOURCES_XML).exists() else "fail",
        "required_sources_present": "pass" if not required_missing else "fail",
        "homepage_metadata_attempted": (
            "pass" if homepage_attempted == len(REQUIRED_SOURCE_DOMAINS) else "fail"
        ),
        "robots_metadata_attempted": (
            "pass" if robots_attempted == len(REQUIRED_SOURCE_DOMAINS) else "fail"
        ),
        "homepage_url_candidates_attempted": (
            "pass" if homepage_variant_attempted >= len(REQUIRED_SOURCE_DOMAINS) else "fail"
        ),
        "canonical_homepage_candidates_recorded": (
            "pass" if canonical_url_candidates >= homepage_reachable else "fail"
        ),
        "metadata_only_recommendations_present": (
            "pass"
            if metadata_only_recommendations == len(REQUIRED_SOURCE_DOMAINS)
            else "fail"
        ),
        "crawl_still_disabled": "pass" if crawl_allowed == 0 else "fail",
        "index_still_disabled": "pass" if index_allowed == 0 else "fail",
        "no_source_content_stored": "pass",
        "no_crawl_or_link_following": "pass",
        "no_index_or_snippet_creation": "pass",
        "no_model_or_odoo_mutation": "pass",
    }
    catalog_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "catalog_status": catalog_status,
        "source_files": {
            "ai_sources_xml": str(root / AI_SOURCES_XML),
        },
        "summary": {
            "required_source_count": len(REQUIRED_SOURCE_DOMAINS),
            "source_count": len(rows),
            "required_source_present_count": len(required_present),
            "required_source_missing_count": len(required_missing),
            "homepage_metadata_attempted_count": homepage_attempted,
            "robots_metadata_attempted_count": robots_attempted,
            "homepage_reachable_count": homepage_reachable,
            "robots_reachable_count": robots_reachable,
            "robots_missing_count": robots_missing,
            "homepage_url_candidate_attempt_count": homepage_variant_attempted,
            "homepage_url_candidate_reachable_count": homepage_variant_reachable,
            "canonical_homepage_candidate_count": canonical_url_candidates,
            "seeded_url_needs_review_count": seeded_url_needs_review,
            "network_error_count": network_errors,
            "crawl_allowed_count": crawl_allowed,
            "index_allowed_count": index_allowed,
            "metadata_only_recommendation_count": metadata_only_recommendations,
            "source_content_stored_count": 0,
            "page_body_retained_count": 0,
            "max_read_bytes_per_request": max_read_bytes,
            "timeout_seconds": timeout,
            "variant_timeout_seconds": variant_timeout,
        },
        "required_source_domains": list(REQUIRED_SOURCE_DOMAINS),
        "required_source_domains_present": required_present,
        "required_source_domains_missing": required_missing,
        "source_rows": rows,
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_read": True,
            "network_call": True,
            "homepage_fetch": True,
            "robots_fetch": True,
            "homepage_url_variant_fetch": True,
            "metadata_only": True,
            "temporary_body_read_limit_bytes": max_read_bytes,
            "stores_page_bodies": False,
            "stores_source_text": False,
            "stores_law_text": False,
            "stores_answer_bodies": False,
            "crawls_sources": False,
            "follows_links": False,
            "indexes_sources": False,
            "creates_rag_snippets": False,
            "runs_model_calls": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "database_mutation": False,
            "creates_odoo_records": False,
            "approves_sources": False,
            "applies_source_policy": False,
            "updates_ai_sources": False,
            "posts_journals": False,
            "files_submissions": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog["summary"]
    lines = [
        "# Odoo Armenia RAG Source Discovery Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Catalog status: `{catalog['catalog_status']}`",
        "",
        "## Summary",
        "",
        f"- Required sources present: `{summary['required_source_present_count']}` / `{summary['required_source_count']}`",
        f"- Homepage metadata attempts: `{summary['homepage_metadata_attempted_count']}` / `{summary['required_source_count']}`",
        f"- Robots metadata attempts: `{summary['robots_metadata_attempted_count']}` / `{summary['required_source_count']}`",
        f"- Homepage reachable: `{summary['homepage_reachable_count']}` / `{summary['required_source_count']}`",
        f"- Robots reachable: `{summary['robots_reachable_count']}` / `{summary['required_source_count']}`",
        f"- Homepage URL candidates attempted/reachable: `{summary['homepage_url_candidate_attempt_count']}` / `{summary['homepage_url_candidate_reachable_count']}`",
        f"- Canonical homepage candidates: `{summary['canonical_homepage_candidate_count']}` / `{summary['required_source_count']}`",
        f"- Seeded URLs needing review: `{summary['seeded_url_needs_review_count']}`",
        f"- Network errors: `{summary['network_error_count']}`",
        f"- Crawl/index still disabled: `{summary['crawl_allowed_count']}` / `{summary['index_allowed_count']}`",
        f"- Source content stored: `{summary['source_content_stored_count']}`",
        "",
        "## Source Matrix",
        "",
        "| Rank | Domain | Type | Homepage | Robots | Recommended URL | Title | Robots Signal | Recommendation |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in catalog["source_rows"]:
        homepage = row["homepage_metadata"]
        robots = row["robots_metadata"]
        robots_signal = robots.get("robots", {}).get("crawl_policy_signal", "")
        homepage_status = homepage.get("status") or homepage.get("error_type") or "none"
        robots_status = robots.get("status") or robots.get("error_type") or "none"
        title = (homepage.get("title") or "").replace("|", "\\|")
        lines.append(
            f"| {row['authority_rank']} | `{row['domain']}` | `{row['source_type']}` | "
            f"`{homepage_status}` | `{robots_status}` | "
            f"`{row.get('recommended_homepage_url') or row['url']}` | "
            f"{title or '`n/a`'} | "
            f"`{robots_signal}` | `{row['activation_status']}` |"
        )

    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in catalog["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Fetches only the seeded homepage URL, safe homepage URL variants, and `/robots.txt` for each source domain.",
        "- Stores status/header/title/robots metadata only; response bodies are discarded.",
        "- Does not crawl, follow links, index content, create snippets, call AI models, store credentials, approve sources, write Odoo records, post journals, or file submissions.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    parser.add_argument("--timeout", default=DEFAULT_TIMEOUT_SECONDS, type=int)
    parser.add_argument("--variant-timeout", default=DEFAULT_VARIANT_TIMEOUT_SECONDS, type=int)
    parser.add_argument("--max-read-bytes", default=DEFAULT_MAX_READ_BYTES, type=int)
    args = parser.parse_args()

    catalog = build_catalog(
        args.root.resolve(),
        timeout=args.timeout,
        variant_timeout=args.variant_timeout,
        max_read_bytes=args.max_read_bytes,
    )
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(catalog), encoding="utf-8")
    print(render_markdown(catalog))
    return 0 if catalog["catalog_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

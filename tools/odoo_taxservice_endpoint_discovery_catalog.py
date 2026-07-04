#!/usr/bin/env python3
"""Build a metadata-only Tax Service endpoint discovery catalog.

The catalog probes public Armenian Tax Service e-invoice surfaces needed for a
future HayHashvapah/Odoo connector review. It records bounded HTTP status,
headers, title/WSDL metadata, and DNS/connection errors. It does not log in,
send SOAP requests, store credentials, store endpoint response bodies, sign or
submit e-invoices, poll statuses, cancel invoices, write Odoo records, post
journals, or file returns.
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


SCHEMA_VERSION = "odoo_armenia_taxservice_endpoint_discovery_catalog.v1"
DEFAULT_TIMEOUT_SECONDS = 12
DEFAULT_MAX_READ_BYTES = 64 * 1024
DEFAULT_WSDL_MAX_READ_BYTES = 512 * 1024
USER_AGENT = (
    "OdooArmeniaTaxServiceEndpointDiscovery/1.0 "
    "(metadata-only; no-soap; no-submit)"
)
HEADER_ALLOWLIST = {
    "content-type",
    "content-language",
    "content-length",
    "last-modified",
    "etag",
    "cache-control",
    "expires",
    "strict-transport-security",
    "server",
}

ENDPOINTS = (
    {
        "id": "e_invoice_portal_root",
        "title": "Tax Service e-invoice portal root",
        "url": "https://e-invoice.taxservice.am/",
        "kind": "portal",
        "method": "GET",
        "extract": "html_title",
        "required_for_review": True,
    },
    {
        "id": "e_invoice_legacy_invoice_homepage",
        "title": "Tax Service legacy invoice homepage path",
        "url": "https://e-invoice.taxservice.am/invoice-homepage/",
        "kind": "portal_alias",
        "method": "GET",
        "extract": "html_title",
        "required_for_review": False,
    },
    {
        "id": "e_invoice_user_guide_pdf",
        "title": "Tax Service e-invoice user guide PDF",
        "url": "https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf",
        "kind": "user_guide_pdf",
        "method": "HEAD",
        "extract": "headers_only",
        "required_for_review": True,
    },
    {
        "id": "ews_invoice_service_wsdl",
        "title": "Tax Service invoiceService WSDL",
        "url": "https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl",
        "kind": "soap_wsdl",
        "method": "GET",
        "extract": "wsdl_metadata",
        "required_for_review": True,
    },
    {
        "id": "taxservice_root_domain",
        "title": "Bare taxservice.am root DNS probe",
        "url": "https://taxservice.am/",
        "kind": "root_domain_probe",
        "method": "HEAD",
        "extract": "headers_only",
        "required_for_review": False,
    },
    {
        "id": "taxservice_www_root_domain",
        "title": "www.taxservice.am root DNS probe",
        "url": "https://www.taxservice.am/",
        "kind": "root_domain_probe",
        "method": "HEAD",
        "extract": "headers_only",
        "required_for_review": False,
    },
)
REQUIRED_ENDPOINT_IDS = tuple(
    endpoint["id"] for endpoint in ENDPOINTS if endpoint["required_for_review"]
)


class TitleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self._in_title = True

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


def fetch_bounded(url: str, method: str, timeout: int, max_read_bytes: int) -> tuple[dict, bytes]:
    started = time.monotonic()
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xml,text/xml,application/pdf,*/*;q=0.1",
        },
        method=method,
    )
    base = {
        "url": url,
        "method": method,
        "attempted": True,
        "ok": False,
        "status": 0,
        "final_url": "",
        "redirected": False,
        "headers": {},
        "bytes_read": 0,
        "payload_truncated": False,
        "duration_ms": 0,
        "error_type": "",
        "error": "",
    }
    payload = b""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if method == "HEAD":
                payload = b""
            else:
                payload = response.read(max_read_bytes + 1)
            status = int(getattr(response, "status", 0) or response.getcode() or 0)
            final_url = response.geturl() or url
            headers = selected_headers(response.headers)
            base.update({
                "ok": 200 <= status < 400,
                "status": status,
                "final_url": final_url,
                "redirected": final_url != url,
                "headers": headers,
                "bytes_read": min(len(payload), max_read_bytes),
                "payload_truncated": len(payload) > max_read_bytes,
            })
    except urllib.error.HTTPError as exc:
        payload = b"" if method == "HEAD" else exc.read(max_read_bytes + 1)
        final_url = exc.geturl() or url
        headers = selected_headers(exc.headers)
        base.update({
            "status": int(exc.code or 0),
            "final_url": final_url,
            "redirected": final_url != url,
            "headers": headers,
            "bytes_read": min(len(payload), max_read_bytes),
            "payload_truncated": len(payload) > max_read_bytes,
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
    return base, payload[:max_read_bytes]


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_html_title(payload: bytes, headers: dict) -> dict:
    if not payload:
        return {"title": ""}
    parser = TitleParser()
    parser.feed(decode_payload(payload, headers))
    return {"title": parser.title}


def parse_wsdl_metadata(payload: bytes, headers: dict) -> dict:
    empty = {
        "parse_ok": False,
        "root_tag": "",
        "target_namespace": "",
        "service_names": [],
        "port_names": [],
        "binding_names": [],
        "operation_names": [],
        "operation_count": 0,
        "soap_address_locations": [],
        "soap_address_hosts": [],
        "parse_error": "",
    }
    if not payload:
        return empty
    try:
        root = ET.fromstring(decode_payload(payload, headers))
    except Exception as exc:
        empty["parse_error"] = normalize_space(str(exc))[:240]
        return empty

    def names_for(element_name: str) -> list[str]:
        values = {
            element.attrib.get("name", "")
            for element in root.iter()
            if local_name(element.tag) == element_name and element.attrib.get("name")
        }
        return sorted(values)[:40]

    operation_names = names_for("operation")
    soap_locations = []
    soap_hosts = set()
    for element in root.iter():
        if local_name(element.tag) != "address":
            continue
        location = element.attrib.get("location")
        if not location:
            continue
        soap_locations.append(location)
        hostname = urllib.parse.urlparse(location).hostname
        if hostname:
            soap_hosts.add(hostname.lower())
    return {
        "parse_ok": True,
        "root_tag": local_name(root.tag),
        "target_namespace": root.attrib.get("targetNamespace", ""),
        "service_names": names_for("service"),
        "port_names": names_for("port"),
        "binding_names": names_for("binding"),
        "operation_names": operation_names[:40],
        "operation_count": len(operation_names),
        "soap_address_locations": soap_locations[:20],
        "soap_address_hosts": sorted(soap_hosts),
        "parse_error": "",
    }


def endpoint_metadata(endpoint: dict, timeout: int, max_read_bytes: int, wsdl_max_read_bytes: int) -> dict:
    read_limit = wsdl_max_read_bytes if endpoint["extract"] == "wsdl_metadata" else max_read_bytes
    result, payload = fetch_bounded(endpoint["url"], endpoint["method"], timeout, read_limit)
    metadata = {
        "html_title": "",
        "wsdl": {},
        "metadata_extraction": endpoint["extract"],
    }
    if endpoint["extract"] == "html_title":
        metadata["html_title"] = parse_html_title(payload, result["headers"]).get("title", "")
    elif endpoint["extract"] == "wsdl_metadata":
        metadata["wsdl"] = parse_wsdl_metadata(payload, result["headers"])
    return {
        **endpoint,
        "request": result,
        "metadata": metadata,
        "review_status": (
            "reachable"
            if result.get("ok")
            else "review_required"
        ),
    }


def build_catalog(
    root: Path,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
    wsdl_max_read_bytes: int = DEFAULT_WSDL_MAX_READ_BYTES,
) -> dict:
    endpoints = [
        endpoint_metadata(endpoint, timeout, max_read_bytes, wsdl_max_read_bytes)
        for endpoint in ENDPOINTS
    ]
    required = [endpoint for endpoint in endpoints if endpoint["id"] in REQUIRED_ENDPOINT_IDS]
    reachable = [endpoint for endpoint in endpoints if endpoint["request"].get("ok")]
    required_reachable = [endpoint for endpoint in required if endpoint["request"].get("ok")]
    dns_errors = [
        endpoint for endpoint in endpoints
        if endpoint["request"].get("error_type") == "url_error"
        and any(
            marker in endpoint["request"].get("error", "").lower()
            for marker in ("resolve", "nodename", "name or service", "known")
        )
    ]
    wsdl_endpoint = next(
        (endpoint for endpoint in endpoints if endpoint["id"] == "ews_invoice_service_wsdl"),
        {},
    )
    wsdl_metadata = (wsdl_endpoint.get("metadata") or {}).get("wsdl") or {}
    wsdl_parse_ok = bool(wsdl_metadata.get("parse_ok"))
    wsdl_operation_count = int(wsdl_metadata.get("operation_count") or 0)
    portal_root = next((endpoint for endpoint in endpoints if endpoint["id"] == "e_invoice_portal_root"), {})
    user_guide = next((endpoint for endpoint in endpoints if endpoint["id"] == "e_invoice_user_guide_pdf"), {})

    gates = {
        "all_endpoint_metadata_attempted": "pass" if len(endpoints) == len(ENDPOINTS) else "fail",
        "required_review_endpoints_reachable": (
            "pass" if len(required_reachable) == len(REQUIRED_ENDPOINT_IDS) else "fail"
        ),
        "portal_root_reachable": "pass" if portal_root.get("request", {}).get("ok") else "fail",
        "user_guide_pdf_reachable": "pass" if user_guide.get("request", {}).get("ok") else "fail",
        "invoice_wsdl_reachable": "pass" if wsdl_endpoint.get("request", {}).get("ok") else "fail",
        "invoice_wsdl_metadata_parsed": "pass" if wsdl_parse_ok and wsdl_operation_count > 0 else "fail",
        "bare_taxservice_domain_recorded_as_review_item": "pass",
        "no_taxservice_auth_or_submission": "pass",
        "no_response_bodies_stored": "pass",
        "no_odoo_or_accounting_mutation": "pass",
    }
    catalog_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "catalog_status": catalog_status,
        "integration_status": "metadata_ready_live_taxservice_calls_blocked",
        "summary": {
            "endpoint_count": len(endpoints),
            "attempted_endpoint_count": sum(1 for endpoint in endpoints if endpoint["request"].get("attempted")),
            "reachable_endpoint_count": len(reachable),
            "required_endpoint_count": len(REQUIRED_ENDPOINT_IDS),
            "required_reachable_endpoint_count": len(required_reachable),
            "dns_error_count": len(dns_errors),
            "http_error_count": sum(1 for endpoint in endpoints if endpoint["request"].get("error_type") == "http_error"),
            "portal_root_reachable": bool(portal_root.get("request", {}).get("ok")),
            "user_guide_pdf_reachable": bool(user_guide.get("request", {}).get("ok")),
            "invoice_wsdl_reachable": bool(wsdl_endpoint.get("request", {}).get("ok")),
            "invoice_wsdl_parse_ok": wsdl_parse_ok,
            "invoice_wsdl_operation_count": wsdl_operation_count,
            "invoice_wsdl_service_count": len(wsdl_metadata.get("service_names") or []),
            "invoice_wsdl_soap_host_count": len(wsdl_metadata.get("soap_address_hosts") or []),
            "stored_response_body_count": 0,
            "soap_request_count": 0,
            "credential_read_count": 0,
            "submission_attempt_count": 0,
            "max_read_bytes_per_request": max_read_bytes,
            "wsdl_max_read_bytes": wsdl_max_read_bytes,
            "timeout_seconds": timeout,
        },
        "required_endpoint_ids": list(REQUIRED_ENDPOINT_IDS),
        "endpoint_definitions": list(ENDPOINTS),
        "endpoint_rows": endpoints,
        "gates": gates,
        "safety": {
            "read_only": True,
            "network_call": True,
            "public_endpoint_metadata_only": True,
            "uses_head_or_bounded_get": True,
            "soap_wsdl_get_only": True,
            "sends_soap_requests": False,
            "logs_in": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_private_keys": False,
            "stores_response_bodies": False,
            "stores_wsdl_body": False,
            "stores_pdf_body": False,
            "stores_portal_body": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "polls_taxservice_status": False,
            "cancels_einvoices": False,
            "creates_odoo_records": False,
            "mutates_odoo_records": False,
            "mutates_accounting_records": False,
            "posts_journals": False,
            "files_tax_returns": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog["summary"]
    lines = [
        "# Odoo Armenia Tax Service Endpoint Discovery Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Catalog status: `{catalog['catalog_status']}`",
        f"Integration status: `{catalog['integration_status']}`",
        "",
        "## Summary",
        "",
        f"- Required endpoints reachable: `{summary['required_reachable_endpoint_count']}` / `{summary['required_endpoint_count']}`",
        f"- All endpoints reachable: `{summary['reachable_endpoint_count']}` / `{summary['endpoint_count']}`",
        f"- DNS errors: `{summary['dns_error_count']}`",
        f"- HTTP errors: `{summary['http_error_count']}`",
        f"- Portal root reachable: `{str(summary['portal_root_reachable']).lower()}`",
        f"- User guide PDF reachable: `{str(summary['user_guide_pdf_reachable']).lower()}`",
        f"- invoiceService WSDL reachable/parsed: `{str(summary['invoice_wsdl_reachable']).lower()}` / `{str(summary['invoice_wsdl_parse_ok']).lower()}`",
        f"- WSDL operations: `{summary['invoice_wsdl_operation_count']}`",
        f"- Response bodies stored: `{summary['stored_response_body_count']}`",
        f"- SOAP requests sent: `{summary['soap_request_count']}`",
        "",
        "## Endpoint Matrix",
        "",
        "| Endpoint | Kind | Required | Method | Status | Error | Metadata |",
        "| --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for endpoint in catalog["endpoint_rows"]:
        request = endpoint["request"]
        metadata = endpoint["metadata"]
        wsdl = metadata.get("wsdl") or {}
        details = metadata.get("html_title") or ""
        if wsdl:
            details = (
                f"services={len(wsdl.get('service_names') or [])}, "
                f"operations={wsdl.get('operation_count', 0)}, "
                f"hosts={','.join(wsdl.get('soap_address_hosts') or []) or 'none'}"
            )
        if endpoint["kind"] == "user_guide_pdf":
            details = request.get("headers", {}).get("content-type", "")
        lines.append(
            f"| `{endpoint['id']}` | `{endpoint['kind']}` | "
            f"`{str(endpoint['required_for_review']).lower()}` | `{endpoint['method']}` | "
            f"`{request.get('status', 0)}` | `{request.get('error_type') or ''}` | "
            f"{(details or '').replace('|', '\\|') or '`n/a`'} |"
        )

    lines.extend([
        "",
        "## WSDL Metadata",
        "",
    ])
    wsdl_endpoint = next(
        (endpoint for endpoint in catalog["endpoint_rows"] if endpoint["id"] == "ews_invoice_service_wsdl"),
        {},
    )
    wsdl = (wsdl_endpoint.get("metadata") or {}).get("wsdl") or {}
    lines.extend([
        f"- Parse OK: `{str(bool(wsdl.get('parse_ok'))).lower()}`",
        f"- Target namespace: `{wsdl.get('target_namespace') or 'n/a'}`",
        f"- Services: `{', '.join(wsdl.get('service_names') or []) or 'n/a'}`",
        f"- SOAP hosts: `{', '.join(wsdl.get('soap_address_hosts') or []) or 'n/a'}`",
        f"- Operation count: `{wsdl.get('operation_count', 0)}`",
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
        "- Fetches public endpoint metadata only using HEAD or bounded GET.",
        "- Parses WSDL metadata but does not store the WSDL body or invoke SOAP operations.",
        "- Does not log in, read/store credentials, sign/submit/poll/cancel e-invoices, mutate Odoo/accounting records, post journals, or file returns.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    parser.add_argument("--timeout", default=DEFAULT_TIMEOUT_SECONDS, type=int)
    parser.add_argument("--max-read-bytes", default=DEFAULT_MAX_READ_BYTES, type=int)
    parser.add_argument("--wsdl-max-read-bytes", default=DEFAULT_WSDL_MAX_READ_BYTES, type=int)
    args = parser.parse_args()

    catalog = build_catalog(
        args.root.resolve(),
        timeout=args.timeout,
        max_read_bytes=args.max_read_bytes,
        wsdl_max_read_bytes=args.wsdl_max_read_bytes,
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

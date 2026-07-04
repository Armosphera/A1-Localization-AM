#!/usr/bin/env python3
"""Generate researched recommended HayHashvapah MCP connector answers.

This creates a filled, non-secret answer packet from public/current research.
It is intentionally conservative: it answers the open questions on the
owner's behalf for development planning. The current GitHub token can resolve
the private HayHashvapah MAX application repository, but no explicit MCP server
entrypoint was found there, so MCP runtime, Tax Service sandbox/live submission,
credentials, certificates, and production use remain blocked until a reviewed
connector contract exists.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "odoo_armenia_hayhashvapah_mcp_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json"
PRIVATE_HAYHASHVAPAH_APP_REPO_URL = "https://github.com/Armosphera/A1-SMB-HH-HY-MAX"
PRIVATE_HAYHASHVAPAH_APP_BRANCH = "main"
PRIVATE_HAYHASHVAPAH_APP_HEAD = "4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
PRIVATE_HAYHASHVAPAH_SERVER_PATHS = [
    "src/server.ts",
    "src/app.ts",
    "src/modules/ai/routes.ts",
    "src/lib/rag.ts",
]

RESEARCH_SOURCES = [
    {
        "id": "odoo_source_install_19",
        "title": "Odoo 19 source install",
        "url": "https://www.odoo.com/documentation/19.0/administration/on_premise/source.html",
        "finding": "Odoo source install is the right development/updateability model for separate custom add-ons.",
    },
    {
        "id": "odoo_ai_19",
        "title": "Odoo 19 AI documentation",
        "url": "https://www.odoo.com/documentation/19.0/applications/productivity/ai.html",
        "finding": "Odoo Ask AI is available across the database; standard Ask AI cannot change database records.",
    },
    {
        "id": "odoo_fiscal_localizations_19",
        "title": "Odoo 19 fiscal localizations",
        "url": "https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html",
        "finding": "Fiscal localizations are country-specific add-ons; package changes are constrained once entries are posted.",
    },
    {
        "id": "src_einvoice_portal",
        "title": "Armenian Tax Service e-invoice portal",
        "url": "https://e-invoice.taxservice.am/",
        "finding": "The official portal/application supports issuing e-invoices, e-books, viewing received/sent invoices, and offline draft preparation.",
    },
    {
        "id": "src_invoice_wsdl",
        "title": "Armenian Tax Service invoiceService WSDL",
        "url": "https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl",
        "finding": "The public WSDL exposes Armenian invoice SOAP schema/types including TIN, invoice number, invoice type, decimal, and status types.",
    },
    {
        "id": "samstep74_a1_localization_am",
        "title": "SamStep74/A1-Localization-AM",
        "url": "https://github.com/SamStep74/A1-Localization-AM",
        "finding": "Public Armenian fiscal/e-invoice source engine; useful as source lineage, not as confirmed runnable MCP server.",
    },
    {
        "id": "samstep74_a1_platform_hayhashvapah",
        "title": "SamStep74/A1-Platform HayHashvapah product/import surface",
        "url": "https://github.com/SamStep74/A1-Platform",
        "finding": "Public SamStep74 HayHashvapah product/import surface; Sam reports HayHashvapah MCP is available on SamStep74 GitHub, but the exact runnable MCP repo URL and tool contract remain to be pinned.",
    },
    {
        "id": "samstep74_hayhashvapah_mcp_visibility_probe",
        "title": "SamStep74 GitHub HayHashvapah MCP visibility probe",
        "url": "https://github.com/SamStep74?tab=repositories",
        "finding": "Direct gh repo view probes for SamStep74/hayhashvapah-mcp, hayhashvapah_mcp, and hayhashvapah did not resolve with the current GitHub auth; exact URL/access is still required before runtime use.",
    },
    {
        "id": "armosphere_private_hayhashvapah_max_app",
        "title": "Armosphera/A1-SMB-HH-HY-MAX private HayHashvapah MAX app",
        "url": PRIVATE_HAYHASHVAPAH_APP_REPO_URL,
        "finding": (
            "Authenticated GitHub search resolved the private HayHashvapah MAX app repo at "
            f"{PRIVATE_HAYHASHVAPAH_APP_REPO_URL}@{PRIVATE_HAYHASHVAPAH_APP_BRANCH} "
            f"({PRIVATE_HAYHASHVAPAH_APP_HEAD}); app entrypoints include "
            "src/server.ts and src/app.ts, but no explicit MCP server entrypoint was found."
        ),
    },
    {
        "id": "armosphere_a1_localization_am",
        "title": "Armosphera/A1-Localization-AM",
        "url": "https://github.com/Armosphera/A1-Localization-AM",
        "finding": "Mirror with chart, VAT return, payroll, Armenian phone/region, and e-invoice test surface paths.",
    },
    {
        "id": "armosphere_frappe_armenia",
        "title": "Armosphera/frappe_armenia",
        "url": "https://github.com/Armosphera/frappe_armenia",
        "finding": "ERPNext Armenia localization app pattern: separate app with hooks, aligned with the Odoo separate add-on model.",
    },
    {
        "id": "armosphere_sboss_erpnext_am",
        "title": "Armosphera/SBOSS-ERPNEXT-AM",
        "url": "https://github.com/Armosphera/SBOSS-ERPNEXT-AM",
        "finding": "ERPNext localization platform combining Armenia, UAE, and local AI app separation; useful for roadmap structure.",
    },
    {
        "id": "armosphere_a1_validator",
        "title": "Armosphera/A1-Validator",
        "url": "https://github.com/Armosphera/A1-Validator",
        "finding": "Reusable validators include Armenian HHVH, e-invoice, chart of accounts, payroll, phone, and region checks.",
    },
]

RECOMMENDED_ANSWERS = {
    "exact_mcp_repo_url": (
        f"{PRIVATE_HAYHASHVAPAH_APP_REPO_URL}@{PRIVATE_HAYHASHVAPAH_APP_HEAD}; "
        "authenticated private HayHashvapah MAX app source found on Armosphera GitHub, "
        "but no explicit Model Context Protocol server entrypoint was found in that repo. "
        "If this app is the intended integration target, approve an HTTP/API adapter contract; "
        "if a separate MCP server exists, provide/grant access to its exact URL, branch/ref, "
        "server path, transport, command/container, and tool contract."
    ),
    "mcp_transport": "blocked",
    "mcp_server_ref": (
        f"private_app_found:{PRIVATE_HAYHASHVAPAH_APP_REPO_URL}@{PRIVATE_HAYHASHVAPAH_APP_BRANCH}; "
        f"head={PRIVATE_HAYHASHVAPAH_APP_HEAD}; api_entrypoints={', '.join(PRIVATE_HAYHASHVAPAH_SERVER_PATHS)}; "
        "explicit_mcp_server_entrypoint_not_found"
    ),
    "mcp_tool_contract_review": (
        "local_review_only: Odoo seeded six disabled tool contracts "
        "(validate, prepare, submit, status, cancel, signature.verify); external MCP contract not approved"
    ),
    "dry_run_payload_validation_scope": "blocked",
    "taxservice_sandbox_credentials": "blocked_pending_private_taxservice_sandbox_access_reference",
    "credentials_custody_policy": "external_vault_required",
    "certificate_custody_policy": "external_signature_process",
    "src_einvoice_schema_mapping": (
        "blocked_pending_SRC_mapping_review; current research references "
        "https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl and "
        "https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf"
    ),
    "signature_workflow_policy": "verify_evidence_only",
    "pilot_company_scope": "blocked_pending_private_pilot_company_reference",
    "live_submission_approval_status": "blocked",
    "approval_status": "blocked",
}

OWNER_NOTES = (
    "Use these as Sam's researched recommended answers for development planning. "
    "Sam instructed Codex to search private SamStep74/Armosphera repos. The current "
    "GitHub token resolves the private Armosphera HayHashvapah MAX app repo, but no "
    "explicit MCP server entrypoint was found there. "
    "They intentionally do not approve MCP runtime startup, Tax Service sandbox calls, "
    "live submission, credential storage, certificate/private-key storage, signing, "
    "journal posting, or production use. The next allowed implementation posture is "
    "contract review only: either approve an HTTP/API adapter contract for the private "
    "HayHashvapah app, or provide/grant access to a separate MCP server repository."
)


def research_evidence() -> str:
    return "; ".join(
        f"{source['id']}: {source['finding']} ({source['url']})"
        for source in RESEARCH_SOURCES
    )


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_recommended_packet(root: Path) -> dict:
    source_packet = read_json(root / SOURCE_PACKET)
    answer_template = dict(source_packet["answer_template"])
    answers = dict(answer_template["answers"])
    answers.update(RECOMMENDED_ANSWERS)
    answer_template["answers"] = answers
    evidence = research_evidence()
    answer_template["evidence"] = evidence
    answer_template["owner_notes"] = OWNER_NOTES
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_packet_path": SOURCE_PACKET,
        "source_packet_generated_at": source_packet.get("generated_at", ""),
        "decision_id": source_packet.get("decision_id", ""),
        "title": source_packet.get("title", ""),
        "recommendation_status": "contract_review_only_runtime_blocked",
        "answer_key_count": len(answers),
        "filled_answer_count": sum(1 for value in answers.values() if str(value or "").strip()),
        "evidence": evidence,
        "owner_notes": OWNER_NOTES,
        "research_sources": RESEARCH_SOURCES,
        "answer_template": answer_template,
        "safety": {
            "stores_real_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "enables_mcp_calls": False,
            "starts_mcp_server": False,
            "connects_to_mcp": False,
            "connects_to_taxservice": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "polls_taxservice_status": False,
            "cancels_einvoices": False,
            "posts_journals": False,
            "files_tax_returns": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    answers = packet["answer_template"]["answers"]
    lines = [
        "# Odoo Armenia HayHashvapah MCP Recommended Answers",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Recommendation status: `{packet['recommendation_status']}`",
        f"Filled answer keys: `{packet['filled_answer_count']}` / `{packet['answer_key_count']}`",
        "",
        "## Recommended Answers",
        "",
        "| Key | Recommended Answer |",
        "| --- | --- |",
    ]
    for key, value in answers.items():
        lines.append(f"| `{key}` | {str(value).replace('|', '/')} |")
    lines.extend([
        "",
        "## Research Sources",
        "",
        "| Source | Finding |",
        "| --- | --- |",
    ])
    for source in packet["research_sources"]:
        lines.append(f"| [{source['title']}]({source['url']}) | {source['finding']} |")
    lines.extend([
        "",
        "## Owner Notes",
        "",
        packet["answer_template"]["owner_notes"],
        "",
        "## Safety",
        "",
        "- Contract review only.",
        "- Does not approve MCP runtime startup or external calls.",
        "- Does not store credentials, certificates, or private keys.",
        "- Does not sign, submit, poll, or cancel e-invoices.",
        "- Does not post journals or file tax returns.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    packet = build_recommended_packet(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Official-SDK stdio adapter for owner-only Armsoft mirror tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from .policy import RuntimePolicy
from .service import ArmsoftMirrorService


def create_server(service: ArmsoftMirrorService | None = None) -> FastMCP:
    active = service or ArmsoftMirrorService(policy=RuntimePolicy.from_env())
    server = FastMCP(
        "A1 Armsoft source mirror",
        instructions=(
            "Owner-only local status, trace, reconciliation, unmapped-record, and enqueue-only sync tools. "
            "No bulk fetch, raw payload, approval, model, Armsoft write, or native Odoo accounting action is available."
        ),
        log_level="ERROR",
    )

    @server.tool(name="a1.armsoft.sync_status", structured_output=True)
    def sync_status() -> dict[str, Any]:
        """Return the latest run and last reconciled publication."""

        return active.sync_status()

    @server.tool(name="a1.armsoft.sync_now", structured_output=True)
    def sync_now(confirm: bool, idempotency_key: str) -> dict[str, Any]:
        """Explicitly enqueue one deterministic sync request without fetching inline."""

        return active.sync_now(confirm=confirm, idempotency_key=idempotency_key)

    @server.tool(name="a1.armsoft.trace_document", structured_output=True)
    def trace_document(
        document_number: str | None = None,
        source_isn: str | None = None,
        limit: int = 200,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Trace an exact document graph through journal, invoice, item, unit, and warehouse evidence."""

        return active.trace_document(
            document_number=document_number,
            source_isn=source_isn,
            limit=limit,
            locale=locale,
        )

    @server.tool(name="a1.armsoft.supplier_balances", structured_output=True)
    def supplier_balances(
        partner_key: str | None = None,
        limit: int = 200,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """List bounded positive supplier payables from the reconciled mirror."""

        return active.supplier_balances(
            partner_key=partner_key,
            limit=limit,
            locale=locale,
        )

    @server.tool(name="a1.armsoft.trace_supplier", structured_output=True)
    def trace_supplier(
        partner_key: str,
        balance_key: str | None = None,
        limit: int = 200,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Trace one supplier or payable dimension to exact journals and documents."""

        return active.trace_supplier(
            partner_key=partner_key,
            balance_key=balance_key,
            limit=limit,
            locale=locale,
        )

    @server.tool(name="a1.armsoft.reconcile", structured_output=True)
    def reconcile(run_id: str | None = None) -> dict[str, Any]:
        """Return immutable reconciliation results for one sync run."""

        return active.reconcile(run_id=run_id)

    @server.tool(name="a1.armsoft.unmapped_records", structured_output=True)
    def unmapped_records(limit: int = 200) -> dict[str, Any]:
        """Return bounded deterministic issues and unimplemented table dispositions."""

        return active.unmapped_records(limit=limit)

    return server


def main() -> int:
    create_server().run(transport="stdio")
    return 0

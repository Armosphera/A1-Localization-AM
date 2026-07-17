#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

ALLOWED_TRANSPORTS = {"stdio", "streamable_http", "unix_socket"}
RISK_LEVELS = {"low", "medium", "high", "critical"}
ACCOUNTING_MODELS = {"account.move", "account.move.line", "account.account", "account.journal", "account.tax"}

def validate(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    errors: list[str] = []
    if not data.get("version"):
        errors.append("missing version")
    blocklist = set(data.get("accounting_model_blocklist") or [])
    missing = ACCOUNTING_MODELS - blocklist
    if missing:
        errors.append(f"accounting_model_blocklist missing: {sorted(missing)}")
    servers = data.get("mcp_servers")
    if not isinstance(servers, dict) or not servers:
        errors.append("mcp_servers must be a non-empty object")
        return errors
    for server_name, server in servers.items():
        transport = server.get("transport_default")
        if transport not in ALLOWED_TRANSPORTS:
            errors.append(f"{server_name}: unsupported transport_default {transport!r}")
        if server.get("http_bind_default") not in (None, "127.0.0.1", "localhost"):
            errors.append(f"{server_name}: http_bind_default must be localhost/private-reviewed")
        if transport == "unix_socket" and server.get("network_exposed") is not False:
            errors.append(f"{server_name}: unix_socket transport must declare network_exposed false")
        tools = server.get("tools")
        if not isinstance(tools, list) or not tools:
            errors.append(f"{server_name}: tools must be a non-empty array")
            continue
        names = set()
        for tool in tools:
            name = tool.get("name")
            if not name or name in names:
                errors.append(f"{server_name}: missing/duplicate tool name {name!r}")
            names.add(name)
            if tool.get("risk") not in RISK_LEVELS:
                errors.append(f"{server_name}:{name}: invalid risk")
            if tool.get("write") is True and not (
                tool.get("requires_env")
                or tool.get("requires_approval_gate")
                or tool.get("disabled_by_default")
            ):
                errors.append(
                    f"{server_name}:{name}: write tool must require env, approval gate, or disabled_by_default"
                )
            if name == "legal.answer" and not tool.get("requires_citations"):
                errors.append("legal.answer must require citations")
            if name == "task.armsoft_sync" and not (
                tool.get("owner_only")
                and tool.get("explicit_confirmation")
                and tool.get("enqueue_only")
            ):
                errors.append("task.armsoft_sync must be owner-only, confirmed, and enqueue-only")
            for model in tool.get("forbidden_models", []):
                if model not in blocklist:
                    errors.append(f"{server_name}:{name}: forbidden model {model} not in blocklist")
    return errors

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate A1 MCP/Odoo tool policy.")
    parser.add_argument("policy_json")
    args = parser.parse_args(argv)
    errors = validate(Path(args.policy_json))
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2))
        return 2
    print(json.dumps({"ok": True, "policy": args.policy_json}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

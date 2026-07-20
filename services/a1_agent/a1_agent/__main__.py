"""Run the local, model-off A1 Suite operational agent."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .contracts import AgentContext, AgentResponse
from .gateway_client import GatewayClient
from .planner import plan_message
from .service import A1Agent


def _positive(value: str, label: str) -> int:
    if not value.isdecimal() or int(value) <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return int(value)


def _context(arguments: argparse.Namespace) -> AgentContext:
    actor = arguments.actor_id or os.environ.get("A1_AGENT_ACTOR_ID", "")
    company = arguments.company_id or os.environ.get("A1_AGENT_COMPANY_ID", "")
    if not actor or not company:
        raise ValueError("A1_AGENT_ACTOR_ID and A1_AGENT_COMPANY_ID are required")
    return AgentContext(
        actor_id=_positive(str(actor), "A1 Agent actor identity"),
        company_id=_positive(str(company), "A1 Agent company identity"),
        role=arguments.role,
        channel=arguments.channel,
    )


def _render(response: AgentResponse, *, json_output: bool, show_data: bool) -> None:
    payload = response.materialize()
    if json_output:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2))
        return
    print(response.summary)
    for citation in response.citations:
        title = citation.get("title") or "Source"
        source_url = citation.get("source_url")
        if source_url:
            print(f"Source: {title} — {source_url}")
    if show_data and response.data:
        print(json.dumps(response.data, ensure_ascii=False, sort_keys=True, indent=2))
    for action in response.next_actions:
        print(f"Next: {action}")


def _plan_response(message: str, locale: str) -> AgentResponse:
    plan = plan_message(message, locale=locale)
    return AgentResponse(
        status="warning" if plan.state != "ready" else "success",
        summary=plan.summary,
        next_actions=plan.next_actions,
        plan=plan.public(),
    )


def _interactive(agent: A1Agent, context: AgentContext, arguments: argparse.Namespace) -> int:
    print("A1 Agent — local, model-off, read-only by default. Type /help or /quit.")
    while True:
        try:
            message = input("A1> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not message:
            continue
        if message in {"/quit", "/exit"}:
            return 0
        if message.startswith("/confirm-sync "):
            response = agent.confirm_armsoft_sync(
                message.partition(" ")[2].strip(),
                context=context,
                locale=arguments.locale,
            )
        else:
            response = agent.handle(message, context=context, locale=arguments.locale)
        _render(response, json_output=arguments.json, show_data=arguments.show_data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--ask", metavar="TEXT", help="run one natural-language A1 request")
    action.add_argument("--plan", metavar="TEXT", help="show the safe plan without calling a tool")
    action.add_argument("--check", action="store_true", help="check the local A1 Copilot gateway")
    action.add_argument("--confirm-armsoft-sync", metavar="KEY", help="explicitly queue one read-only sync request")
    parser.add_argument("--actor-id", help="trusted Odoo user identity; defaults to A1_AGENT_ACTOR_ID")
    parser.add_argument("--company-id", help="trusted Odoo company identity; defaults to A1_AGENT_COMPANY_ID")
    parser.add_argument("--role", choices=("viewer", "owner"), default=os.environ.get("A1_AGENT_ROLE", "viewer"))
    parser.add_argument("--channel", choices=("odoo", "telegram", "whatsapp"), default="odoo")
    parser.add_argument("--locale", default="auto", help="auto, hy_AM, ru_RU, en_US, or ar")
    parser.add_argument("--socket", type=Path, help="approved local Copilot Unix socket")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--json", action="store_true", help="emit the stable machine-readable response")
    parser.add_argument("--show-data", action="store_true", help="show curated evidence in human-readable mode")
    arguments = parser.parse_args(argv)

    try:
        if arguments.plan is not None:
            _render(_plan_response(arguments.plan, arguments.locale), json_output=arguments.json, show_data=False)
            return 0
        context = _context(arguments)
        agent = A1Agent(GatewayClient(socket_path=arguments.socket, timeout=arguments.timeout))
        if arguments.ask is not None:
            response = agent.handle(arguments.ask, context=context, locale=arguments.locale)
        elif arguments.check:
            response = agent.handle("status", context=context, locale=arguments.locale)
        elif arguments.confirm_armsoft_sync is not None:
            response = agent.confirm_armsoft_sync(
                arguments.confirm_armsoft_sync,
                context=context,
                locale=arguments.locale,
            )
        else:
            return _interactive(agent, context, arguments)
        _render(response, json_output=arguments.json, show_data=arguments.show_data)
        return 0 if response.status != "error" else 2
    except ValueError as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

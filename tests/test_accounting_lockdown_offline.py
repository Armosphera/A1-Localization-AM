"""Offline regression coverage for import-only finance / accounting lockdown.

Does not import Odoo. Locks the static fail-closed contracts that must stay
aligned across governance JSON, tool policy, and the A1 lockdown constants.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from scripts.validate_tool_policy import ACCOUNTING_MODELS, validate

ROOT = Path(__file__).resolve().parents[1]
LOCKDOWN = ROOT / "addons_a1" / "a1_suite_accounting_lockdown"
CONSTANTS_PATH = LOCKDOWN / "models" / "constants.py"
PROTECTED_MODELS_PATH = LOCKDOWN / "models" / "protected_models.py"
PROTECTED_WIZARDS_PATH = LOCKDOWN / "wizards" / "protected_wizards.py"
BLOCKLIST_PATH = ROOT / "data" / "governance" / "accounting_blocklist.json"
TOOL_POLICY_PATH = ROOT / "data" / "governance" / "tool_policy_v0.7.json"

# Core models that must never leave the ORM mutation lockdown.
REQUIRED_ORM_PROTECTED = frozenset(
    {
        "account.account",
        "account.journal",
        "account.move",
        "account.move.line",
        "account.payment",
        "account.partial.reconcile",
        "account.full.reconcile",
        "account.bank.statement",
        "account.bank.statement.line",
    }
)

# Core models that must stay on the MCP/tool governance blocklists.
REQUIRED_GOVERNANCE_BLOCKED = frozenset(ACCOUNTING_MODELS)


def _load_constants() -> dict[str, object]:
    namespace: dict[str, object] = {}
    exec(CONSTANTS_PATH.read_text(encoding="utf-8"), namespace)
    return namespace


def _inherit_models(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "_inherit":
                value = node.value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    found.add(value.value)
                elif isinstance(value, ast.Str):  # pragma: no cover - py<3.8 AST
                    found.add(value.s)
    return found


def test_tool_policy_and_governance_blocklist_stay_valid() -> None:
    assert validate(TOOL_POLICY_PATH) == []

    blocklist = json.loads(BLOCKLIST_PATH.read_text(encoding="utf-8"))
    policy = json.loads(TOOL_POLICY_PATH.read_text(encoding="utf-8"))

    blocked = set(blocklist["blocked_models"])
    policy_blocked = set(policy["accounting_model_blocklist"])

    assert REQUIRED_GOVERNANCE_BLOCKED <= blocked
    assert REQUIRED_GOVERNANCE_BLOCKED <= policy_blocked
    assert blocked == policy_blocked
    assert "account_" in blocklist["blocked_field_prefixes"]
    for field in ("debit", "credit", "account_id", "journal_id", "move_id"):
        assert field in blocklist["blocked_fields"]


def test_orm_protected_mutation_models_cover_required_transaction_surface() -> None:
    constants = _load_constants()
    protected = set(constants["PROTECTED_MUTATION_MODEL_NAMES"])
    wizards = set(constants["PROTECTED_WIZARD_MODEL_NAMES"])
    acl = set(constants["PROTECTED_ACL_MODEL_NAMES"])

    assert REQUIRED_ORM_PROTECTED <= protected
    assert "account.payment.register" in wizards
    assert "account.move.reversal" in wizards
    assert "validate.account.move" in wizards
    assert protected | wizards == acl
    assert constants["AUDIT_WRITE_CONTEXT"] == "a1_lockdown_audit_write"


def test_protected_model_inherits_match_constants() -> None:
    constants = _load_constants()
    expected = set(constants["PROTECTED_MUTATION_MODEL_NAMES"])
    inherits = _inherit_models(PROTECTED_MODELS_PATH)

    assert inherits == expected, (
        f"protected_models.py _inherit set drifted from constants:\n"
        f"  only in py: {sorted(inherits - expected)}\n"
        f"  only in constants: {sorted(expected - inherits)}"
    )


def test_protected_wizard_inherits_match_constants() -> None:
    constants = _load_constants()
    expected = set(constants["PROTECTED_WIZARD_MODEL_NAMES"])
    inherits = _inherit_models(PROTECTED_WIZARDS_PATH)

    assert inherits == expected, (
        f"protected_wizards.py _inherit set drifted from constants:\n"
        f"  only in py: {sorted(inherits - expected)}\n"
        f"  only in constants: {sorted(expected - inherits)}"
    )


def test_write_tools_declare_forbidden_accounting_models() -> None:
    policy = json.loads(TOOL_POLICY_PATH.read_text(encoding="utf-8"))
    blocklist = set(policy["accounting_model_blocklist"])

    write_tools = []
    for server_name, server in policy["mcp_servers"].items():
        for tool in server["tools"]:
            if tool.get("write") is True:
                write_tools.append((server_name, tool))

    assert write_tools, "expected at least one write tool in tool policy"
    for server_name, tool in write_tools:
        assert (
            tool.get("requires_env")
            or tool.get("requires_approval_gate")
            or tool.get("disabled_by_default")
        ), f"{server_name}:{tool['name']} write tool missing gate"
        forbidden = set(tool.get("forbidden_models") or [])
        if forbidden:
            assert forbidden <= blocklist


def test_lockdown_module_manifest_stays_community_and_default_installable() -> None:
    manifest_text = (LOCKDOWN / "__manifest__.py").read_text(encoding="utf-8")
    manifest = ast.literal_eval(manifest_text)

    assert manifest["installable"] is True
    assert manifest["application"] is False
    assert "account" in " ".join(manifest.get("depends", [])) or "account_payment" in manifest.get(
        "depends", []
    )
    assert "enterprise" not in manifest_text.lower()
    assert not re.search(r"\bweb_enterprise\b", manifest_text)

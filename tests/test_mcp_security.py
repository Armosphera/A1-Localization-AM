"""Structural + functional smoke for the v0.6 MCP security pack.

This test runs in the offline CI smoke (`scripts/test.sh`) and asserts:

1. Both MCP packages contain the expected security modules
   (audit, redaction, config, allowlist).
2. The TS redaction logic matches a Python port (boundary cases).
3. The audit-log fixture has the expected wire format.
4. ``stableHash`` is deterministic and order-independent.
5. The config invariants that ``loadConfig`` enforces are present in the
   TS source (so a regression in the TS code is caught at the file level).

It does NOT execute the TS code directly — it reads the source files and
asserts invariants on them. The vitest unit tests in
``mcp/*/tests/security.test.ts`` are the authoritative test once npm
install has run.
"""
from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / "mcp" / "a1-legacy-erp-mcp"
LEGAL = ROOT / "mcp" / "a1-legal-rag-mcp"


# ---------------------------------------------------------------------------
# Re-implement the TS redaction in Python so the boundary tests can run
# without Node. Keep this in sync with mcp/*/src/security/redaction.ts.
# ---------------------------------------------------------------------------
SECRET_KEYS = [
    re.compile(r"password", re.I),
    re.compile(r"pass", re.I),
    re.compile(r"token", re.I),
    re.compile(r"cookie", re.I),
    re.compile(r"viewstate", re.I),
    re.compile(r"eventvalidation", re.I),
    re.compile(r"authorization", re.I),
]

QUERY_RE = re.compile(r"(password|pass|token|cookie|authorization)=([^&\s]+)", re.I)
VIEWSTATE_RE = re.compile(r"(__VIEWSTATE|__EVENTVALIDATION)\"?\s+value=\"[^\"]*\"", re.I)


def redact_string(value: str) -> str:
    value = QUERY_RE.sub(r"\1=***REDACTED***", value)
    value = VIEWSTATE_RE.sub(r'\1" value="***REDACTED***"', value)
    return value


def redact_object(obj):
    if obj is None:
        return None
    if isinstance(obj, str):
        return redact_string(obj)
    if isinstance(obj, list):
        return [redact_object(item) for item in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(p.search(k) for p in SECRET_KEYS):
                out[k] = "***REDACTED***"
            else:
                out[k] = redact_object(v)
        return out
    return obj


def stable_hash(obj) -> str:
    """Mirror of the TS ``stableHash`` — JSON with sorted keys, SHA-256."""
    text = json.dumps(obj or {}, sort_keys=True)
    return sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Structural assertions on the TS source
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "module",
    ["src/audit.ts", "src/config.ts", "src/security/redaction.ts", "src/security/allowlist.ts"],
)
def test_legacy_mcp_has_security_module(module: str):
    assert (LEGACY / module).is_file(), f"missing Legacy MCP module: {module}"


@pytest.mark.parametrize(
    "module",
    ["src/audit.ts", "src/config.ts", "src/security/redaction.ts", "src/security/allowlist.ts"],
)
def test_legal_mcp_has_security_module(module: str):
    assert (LEGAL / module).is_file(), f"missing Legal MCP module: {module}"


def test_legacy_mcp_index_uses_allowlist_and_audit():
    text = (LEGACY / "src" / "index.ts").read_text(encoding="utf-8")
    assert "assertReadOnlyTool" in text, "legacy index.ts must call assertReadOnlyTool"
    assert "assertRoleAllowed" in text, "legacy index.ts must call assertRoleAllowed"
    assert 'role: config.role' in text, "legacy audit must include role"
    assert 'durationMs: Date.now() - start' in text, "legacy audit must include durationMs"


def test_legal_mcp_index_uses_allowlist_and_audit():
    text = (LEGAL / "src" / "index.ts").read_text(encoding="utf-8")
    assert "assertReadOnlyTool" in text, "legal index.ts must call assertReadOnlyTool"
    assert "assertRoleAllowed" in text, "legal index.ts must call assertRoleAllowed"
    assert 'role: config.role' in text, "legal audit must include role"
    assert 'durationMs: Date.now() - start' in text, "legal audit must include durationMs"


def test_config_blocks_non_localhost_bind():
    text = (LEGACY / "src" / "config.ts").read_text(encoding="utf-8")
    assert "127.0.0.1" in text and "localhost" in text
    assert "bindHost" in text
    # Should throw when bindHost is not localhost.
    assert "throw new Error" in text


def test_config_blocks_write_tools_enabled():
    text = (LEGACY / "src" / "config.ts").read_text(encoding="utf-8")
    assert "writeToolsEnabled" in text
    assert "Write tools are not allowed" in text


def test_config_requires_staging_key_not_placeholder():
    text = (LEGACY / "src" / "security" / "approval.ts").read_text(encoding="utf-8")
    assert "change_me" in text
    assert "ODOO_API_KEY" in text


def test_legacy_allowlist_denies_viewer_for_staging_tools():
    text = (LEGACY / "src" / "security" / "allowlist.ts").read_text(encoding="utf-8")
    # staging tools must NOT be in viewer's allowlist (the matrix uses "allow" arrays).
    # We assert the deny path: staging tools use ['operator','admin'].
    assert "'odoo.stage_records': { allow: ['operator', 'admin']" in text
    assert "'odoo.apply_batch': { allow: ['operator', 'admin']" in text


def test_legal_allowlist_default_deny():
    text = (LEGAL / "src" / "security" / "allowlist.ts").read_text(encoding="utf-8")
    assert "not registered in the Legal RAG MCP allowlist" in text


# ---------------------------------------------------------------------------
# Redaction boundary tests
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw,redacted",
    [
        ("?password=secret123&user=alice", "?password=***REDACTED***&user=alice"),
        ("?token=abc&x=1", "?token=***REDACTED***&x=1"),
        ('__VIEWSTATE" value="dDwxMjM0NTY3ODkw"', '__VIEWSTATE" value="***REDACTED***"'),
        ('__EVENTVALIDATION" value="xyz"', '__EVENTVALIDATION" value="***REDACTED***"'),
    ],
)
def test_redact_string(raw: str, redacted: str):
    assert redact_string(raw) == redacted


def test_redact_string_does_not_touch_hosts():
    assert redact_string("https://odoo.local:8069") == "https://odoo.local:8069"
    assert redact_string("https://arlis.am/acts/222875") == "https://arlis.am/acts/222875"


def test_redact_object_by_key():
    out = redact_object({"user": "alice", "password": "secret", "token": "abc", "nested": {"cookie": "x"}})
    assert out == {
        "user": "alice",
        "password": "***REDACTED***",
        "token": "***REDACTED***",
        "nested": {"cookie": "***REDACTED***"},
    }


def test_redact_object_passes_through_non_secret():
    assert redact_object({"odooUrl": "https://odoo.local:8069", "database": "a1suite"}) == {
        "odooUrl": "https://odoo.local:8069",
        "database": "a1suite",
    }


# ---------------------------------------------------------------------------
# stableHash boundary tests
# ---------------------------------------------------------------------------
def test_stable_hash_is_deterministic():
    h1 = stable_hash({"a": 1, "b": 2})
    h2 = stable_hash({"b": 2, "a": 1})
    assert h1 == h2
    assert len(h1) == 64
    assert re.match(r"^[0-9a-f]{64}$", h1) is not None


def test_stable_hash_changes_on_value_change():
    assert stable_hash({"a": 1}) != stable_hash({"a": 2})


def test_stable_hash_handles_none():
    h = stable_hash(None)
    assert len(h) == 64


# ---------------------------------------------------------------------------
# Audit log fixture
# ---------------------------------------------------------------------------
def test_audit_fixture_has_expected_statuses():
    fixture = ROOT / "tests" / "fixtures" / "audit" / "sample_audit.jsonl"
    assert fixture.is_file(), f"missing audit fixture: {fixture}"
    lines = [json.loads(line) for line in fixture.read_text(encoding="utf-8").splitlines() if line.strip()]
    statuses = {line["status"] for line in lines}
    assert statuses == {"started", "success", "blocked", "error"}


def test_audit_fixture_blocked_has_decision_reason():
    fixture = ROOT / "tests" / "fixtures" / "audit" / "sample_audit.jsonl"
    lines = [json.loads(line) for line in fixture.read_text(encoding="utf-8").splitlines() if line.strip()]
    blocked = [line for line in lines if line["status"] == "blocked"]
    assert blocked, "fixture must contain at least one blocked event"
    for line in blocked:
        assert "decisionReason" in line and line["decisionReason"]


def test_audit_fixture_does_not_leak_plaintext_secret():
    """The redaction is applied to ``message`` — the word ``secret`` must not
    appear as a standalone value in the fixture's redacted message field."""
    fixture = ROOT / "tests" / "fixtures" / "audit" / "sample_audit.jsonl"
    text = fixture.read_text(encoding="utf-8")
    # The fixture is the REDACTED output, so any plaintext "secret" or
    # "password=..." value must NOT be present.
    assert "secret" not in text
    assert "password=" not in text
    assert "token=" not in text


def test_audit_fixture_inputhash_is_hex_sha256():
    fixture = ROOT / "tests" / "fixtures" / "audit" / "sample_audit.jsonl"
    for line in fixture.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        h = obj.get("inputHash", "")
        assert re.match(r"^[0-9a-f]{64}$", h), f"inputHash not sha256 hex: {h}"


# ---------------------------------------------------------------------------
# Version bumps
# ---------------------------------------------------------------------------
def test_legacy_mcp_bumped_to_v0_6():
    pkg = json.loads((LEGACY / "package.json").read_text(encoding="utf-8"))
    assert pkg["version"] == "0.6.0"


def test_legal_mcp_bumped_to_v0_6():
    pkg = json.loads((LEGAL / "package.json").read_text(encoding="utf-8"))
    assert pkg["version"] == "0.6.0"


# ---------------------------------------------------------------------------
# Documentation presence
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "doc",
    [
        "docs/v0.6/SECURITY-MODEL.md",
        "docs/v0.6/MCP-THREAT-MODEL.md",
        "docs/v0.6/AUDIT-LOG-SCHEMA.md",
        "docs/v0.6/TOOL-ALLOWLIST.md",
        "docs/v0.6/SECRETS-REDACTION.md",
    ],
)
def test_v0_6_doc_present(doc: str):
    assert (ROOT / doc).is_file(), f"missing v0.6 doc: {doc}"

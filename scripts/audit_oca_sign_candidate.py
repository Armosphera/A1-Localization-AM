#!/usr/bin/env python3
"""Audit the exact held OCA Sign candidate without installing it in A1."""

from __future__ import annotations

import argparse
import ast
import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


EXPECTED_HOLD_FINDINGS = {
    "SIGN-ACL-001",
    "SIGN-IDOR-001",
    "SIGN-INTEGRITY-001",
    "SIGN-LEGAL-001",
    "SIGN-LOG-001",
    "SIGN-TOKEN-001",
}


class SignAuditError(RuntimeError):
    """Raised when the held source no longer matches its reviewed risk state."""


def _class(tree: ast.AST, name: str) -> ast.ClassDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise SignAuditError(f"missing reviewed class: {name}")


def _method(class_node: ast.ClassDef, name: str) -> ast.FunctionDef:
    for node in class_node.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise SignAuditError(f"missing reviewed method: {class_node.name}.{name}")


def _calls_attribute(node: ast.AST, attribute: str) -> bool:
    return any(
        isinstance(child, ast.Call)
        and isinstance(child.func, ast.Attribute)
        and child.func.attr == attribute
        for child in ast.walk(node)
    )


def _sudo_browse_of_request_id(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if not (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Attribute)
            and child.func.attr == "browse"
        ):
            continue
        receiver = child.func.value
        if not (
            isinstance(receiver, ast.Call)
            and isinstance(receiver.func, ast.Attribute)
            and receiver.func.attr == "sudo"
        ):
            continue
        if any(
            isinstance(argument, ast.Name) and argument.id == "request_id"
            for argument in child.args
        ):
            return True
    return False


def _calls_hashlib_sha1(node: ast.AST) -> bool:
    return any(
        isinstance(child, ast.Call)
        and isinstance(child.func, ast.Attribute)
        and isinstance(child.func.value, ast.Name)
        and child.func.value.id == "hashlib"
        and child.func.attr == "sha1"
        for child in ast.walk(node)
    )


def _has_char_field(class_node: ast.ClassDef, field_name: str) -> bool:
    for node in class_node.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        value = node.value
        if not any(
            isinstance(target, ast.Name) and target.id == field_name
            for target in targets
        ):
            continue
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Attribute)
            and isinstance(value.func.value, ast.Name)
            and value.func.value.id == "fields"
            and value.func.attr == "Char"
        ):
            return True
    return False


def _read_acl(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def _read_rules(path: Path) -> dict[str, dict[str, str]]:
    rules: dict[str, dict[str, str]] = {}
    for record in ET.parse(path).getroot().iter("record"):
        record_id = record.attrib.get("id")
        if not record_id:
            continue
        values: dict[str, str] = {}
        for field in record.findall("field"):
            name = field.attrib.get("name")
            if not name:
                continue
            values[name] = (
                field.attrib.get("ref")
                or field.attrib.get("eval")
                or (field.text or "").strip()
            )
        rules[record_id] = values
    return rules


def audit(module_dir: Path) -> dict:
    module_dir = module_dir.resolve()
    manifest = ast.literal_eval(
        (module_dir / "__manifest__.py").read_text(encoding="utf-8")
    )
    if manifest.get("version") != "19.0.1.0.0":
        raise SignAuditError("reviewed Sign manifest version changed")
    if manifest.get("license") != "AGPL-3" or manifest.get("depends") != ["portal"]:
        raise SignAuditError("reviewed Sign manifest license or dependency graph changed")

    controller_path = module_dir / "controllers" / "main.py"
    request_path = module_dir / "models" / "sign_oca_request.py"
    controller_tree = ast.parse(controller_path.read_text(encoding="utf-8"))
    request_source = request_path.read_text(encoding="utf-8")
    request_tree = ast.parse(request_source)
    findings: list[dict[str, object]] = []

    portal_download = _method(_class(controller_tree, "PortalSign"), "portal_download_signed")
    if _sudo_browse_of_request_id(portal_download) and not _calls_attribute(
        portal_download, "_document_check_access"
    ):
        findings.append(
            {
                "id": "SIGN-IDOR-001",
                "severity": "critical",
                "evidence": f"controllers/main.py:{portal_download.lineno}",
                "summary": "Authenticated download sudo-browses an arbitrary request id without record or token access validation.",
            }
        )

    request_class = _class(request_tree, "SignOcaRequestSigner")
    action_sign = _method(request_class, "action_sign")
    string_to_hash = _method(request_class, "_string_to_hash")
    string_to_hash_source = ast.get_source_segment(request_source, string_to_hash) or ""
    if _calls_hashlib_sha1(action_sign) and "request_id.data" not in string_to_hash_source:
        findings.append(
            {
                "id": "SIGN-INTEGRITY-001",
                "severity": "critical",
                "evidence": f"models/sign_oca_request.py:{action_sign.lineno}",
                "summary": "The signed PDF uses SHA-1 and the inalterability chain omits the request PDF bytes.",
            }
        )

    log_class = _class(request_tree, "SignRequestLog")
    if _has_char_field(log_class, "access_token"):
        findings.append(
            {
                "id": "SIGN-TOKEN-001",
                "severity": "high",
                "evidence": f"models/sign_oca_request.py:{log_class.lineno}",
                "summary": "Reusable signer access tokens are retained in plaintext action-log records.",
            }
        )

    acl = _read_acl(module_dir / "security" / "ir.model.access.csv")
    rules = _read_rules(module_dir / "security" / "security.xml")
    signer_acl = acl.get("edit_sign_request_signer", {})
    request_acl = acl.get("edit_sign_request", {})
    signer_rule = rules.get("sign_oca_request_signer_rule_user_read", {})
    request_rule = rules.get("sign_oca_request_rule_user_read", {})
    if (
        signer_acl.get("perm_write") == "1"
        and signer_acl.get("perm_unlink") == "1"
        and signer_rule.get("perm_write") == "0"
        and request_acl.get("perm_write") == "1"
        and request_rule.get("perm_write") == "0"
    ):
        findings.append(
            {
                "id": "SIGN-ACL-001",
                "severity": "critical",
                "evidence": "security/ir.model.access.csv + security/security.xml",
                "summary": "Own-document rules are read-only while group ACLs grant broad request and signer mutation rights.",
            }
        )

    log_acl = acl.get("access_sign_request_log", {})
    has_log_rule = any(
        values.get("model_id") == "model_sign_oca_request_log"
        for values in rules.values()
    )
    if log_acl.get("perm_read") == "1" and not has_log_rule:
        findings.append(
            {
                "id": "SIGN-LOG-001",
                "severity": "high",
                "evidence": "security/ir.model.access.csv + security/security.xml",
                "summary": "Sign users can read action logs without a request, owner, or company record rule.",
            }
        )

    roadmap = (module_dir / "readme" / "ROADMAP.md").read_text(encoding="utf-8")
    if "Ensure that the signature is inalterable" in roadmap and "authenticated using OTP" in roadmap:
        findings.append(
            {
                "id": "SIGN-LEGAL-001",
                "severity": "high",
                "evidence": "readme/ROADMAP.md",
                "summary": "Upstream explicitly leaves inalterability, certificate signing, and OTP authentication unfinished.",
            }
        )

    finding_ids = {finding["id"] for finding in findings}
    if finding_ids != EXPECTED_HOLD_FINDINGS:
        raise SignAuditError(
            "reviewed Sign blocker set changed; fresh security review required: "
            f"missing={sorted(EXPECTED_HOLD_FINDINGS - finding_ids)} "
            f"unexpected={sorted(finding_ids - EXPECTED_HOLD_FINDINGS)}"
        )
    return {
        "schema_version": 1,
        "module": "sign_oca",
        "manifest_version": manifest["version"],
        "decision": "held",
        "finding_count": len(findings),
        "findings": sorted(findings, key=lambda finding: str(finding["id"])),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module-dir", type=Path, default=Path("addons_oca/sign_oca"))
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    try:
        result = audit(args.module_dir)
    except (OSError, SyntaxError, ValueError, SignAuditError, ET.ParseError) as exc:
        print(f"[oca-sign-audit] FAIL {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(result, ensure_ascii=True, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

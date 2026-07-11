#!/usr/bin/env python3
"""G8 helper — validate the RC1 UAT signoff form and report which roles are still unsigned.

Why this script exists
======================
GAP G8 ("obtain all six signoffs in the signoff form") is a
human-coordination action: six different role owners each have to
tick a box and write their name/date. The coder/agent cannot
manufacture signatures. What the coder CAN do is:

1. Parse ``docs/rc1_uat_signoff_forms_v1.0.md``.
2. Detect the role sections (Project owner, Finance product owner,
   Odoo technical lead, Security owner, Operations owner, Legal
   knowledge owner).
3. For each role, report which checkbox lines are still `[ ]` (open)
   and whether the `Name/date:` line is still empty.
4. Compare against ``data/release/rc1_go_no_go_decision_record.json``'s
   ``required_signoffs`` list and report any missing role.
5. Exit non-zero if any role has at least one open checkbox OR a blank
   Name/date line, so the gate can fail-closed in CI.

The script makes the GAP auditable: an operator can see at a glance
which roles have not signed, and a CI run of the script proves the
form is still incomplete.

Usage
=====

::
    python3 scripts/operator/validate_signoff_form.py            # human-readable
    python3 scripts/operator/validate_signoff_form.py --json     # machine-readable
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

FORM_PATH = Path("docs/rc1_uat_signoff_forms_v1.0.md")
DECISION_PATH = Path("data/release/rc1_go_no_go_decision_record.json")

# These must match docs/rc1_uat_signoff_forms_v1.0.md section headings verbatim.
ROLE_HEADINGS = [
    "Project owner signoff",
    "Finance product owner signoff",
    "Odoo technical lead signoff",
    "Security owner signoff",
    "Operations owner signoff",
    "Legal knowledge owner signoff",
]
ROLE_KEYS = {
    "project_owner": "Project owner signoff",
    "finance_product_owner": "Finance product owner signoff",
    "odoo_technical_lead": "Odoo technical lead signoff",
    "security_owner": "Security owner signoff",
    "operations_owner": "Operations owner signoff",
    "legal_knowledge_owner": "Legal knowledge owner signoff",
}


def parse_form(path: Path) -> dict[str, dict]:
    """Return {role: {checkboxes: [(text, ticked)], name_date: str|None}}."""
    text = path.read_text(encoding="utf-8")
    sections: dict[str, dict] = {}
    # Split on `## <heading>` boundaries.
    parts = re.split(r"^## ", text, flags=re.MULTILINE)
    for part in parts:
        first_line, _, rest = part.partition("\n")
        heading = first_line.strip()
        if heading not in ROLE_HEADINGS:
            continue
        checkboxes: list[tuple[str, bool]] = []
        name_date: str | None = None
        for line in rest.splitlines():
            stripped = line.strip()
            # The signoff form uses inline ` [ ] ` or ` [x] ` checkbox markers anywhere on a
            # `- …` list line. Look for the first ` [ ] ` (open) or ` [x] / [X] ` (ticked) and
            # treat it as the role's checkbox for that line.
            ticked_count = len(re.findall(r"\[[xX]\]", stripped))
            open_count = len(re.findall(r"\[ \]", stripped))
            if ticked_count or open_count:
                # Normal assertions contain one box; the project-owner decision row
                # contains three choices and is complete only when exactly one is selected.
                checkboxes.append((stripped, ticked_count == 1))
            elif stripped.lstrip("- ").lower().startswith("name/date"):
                value = stripped.split(":", 1)[1].strip() if ":" in stripped else ""
                name_date = value or None
        sections[heading] = {"checkboxes": checkboxes, "name_date": name_date}
    return sections


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    form_path = root / FORM_PATH
    decision_path = root / DECISION_PATH
    if not form_path.exists():
        print(f"missing signoff form: {form_path}", file=sys.stderr)
        return 2

    sections = parse_form(form_path)
    decision = json.loads(decision_path.read_text(encoding="utf-8"))
    required = decision.get("required_signoffs", [])

    report: list[dict] = []
    for role in ROLE_HEADINGS:
        sec = sections.get(role, {"checkboxes": [], "name_date": None})
        open_checkboxes = [t for (t, ticked) in sec["checkboxes"] if not ticked]
        signed = (
            bool(sec["checkboxes"])
            and len(open_checkboxes) == 0
            and bool(sec["name_date"])
            and sec["name_date"] != "<name>"
        )
        report.append(
            {
                "role": role,
                "signed": signed,
                "open_checkboxes": open_checkboxes,
                "name_date": sec["name_date"],
            }
        )

    missing_role_sections = [r for r in required if ROLE_KEYS.get(r) not in sections]
    summary = {
        "form_path": str(form_path),
        "required_signoffs_in_decision_record": required,
        "roles_in_form": list(sections.keys()),
        "missing_role_sections": missing_role_sections,
        "per_role": report,
        "fully_signed": not missing_role_sections and all(r["signed"] for r in report),
    }

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"form: {form_path}")
        for r in summary["per_role"]:
            mark = "✓" if r["signed"] else "✗"
            print(
                f"  [{mark}] {r['role']}: "
                f"{len(r['open_checkboxes'])} open checkbox(es), "
                f"name/date={r['name_date']!r}"
            )
        if summary["missing_role_sections"]:
            print(f"missing role sections: {summary['missing_role_sections']}")
        print(
            "\nGAP G8 status:",
            "CLOSED (all 6 signed)" if summary["fully_signed"] else "BLOCKED on: per-role owner signoffs",
        )

    return 0 if summary["fully_signed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

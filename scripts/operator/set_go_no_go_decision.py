#!/usr/bin/env python3
"""G9 helper — flip the go/no-go decision in the RC1 decision record after the operator signs.

Why this script exists
======================
GAP G9 ("update go/no-go decision record") is the project's final
operator action: project_owner must flip
``data/release/rc1_go_no_go_decision_record.json`` from
``"decision": "pending"`` to one of ``go / conditional_go / no_go``.
The coder/agent cannot make that judgment. What the coder CAN do is:

1. Validate that the decision is one of the three allowed values
   (``allowed_decisions`` in the same record).
2. Reject the flip unless all six role signoffs are present in
   ``docs/rc1_uat_signoff_forms_v1.0.md`` (delegates to
   ``validate_signoff_form.py``).
3. Reject the flip unless ``go_conditions`` are individually ack'd —
   the script lists which ``go_conditions`` the operator must mark.
4. Write the flipped decision back to the JSON in a single pass,
   keeping the rest of the record untouched.
5. Print the audit trail (what changed, timestamp, operator name).

The script fails closed: the JSON is only mutated if all gating
conditions are met, and a backup of the original record is written
to ``data/release/.rc1_go_no_go_decision_record.json.bak`` first.

Usage
=====

::
    python3 scripts/operator/set_go_no_go_decision.py \\
        --decision go \\
        --operator "Sam Stepanyan" \\
        --acknowledge "all critical gates passed" \\
        --acknowledge "no release blockers open" \\
        ...
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

RECORD_PATH = Path("data/release/rc1_go_no_go_decision_record.json")
FORM_PATH = Path("docs/rc1_uat_signoff_forms_v1.0.md")
ALLOWED = {"go", "conditional_go", "no_go"}


def validate_signoff_blocking() -> tuple[bool, str]:
    """Run the signoff validator as a subprocess and refuse to flip if it returns non-zero."""
    cmd = [sys.executable, "scripts/operator/validate_signoff_form.py", "--root", "."]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stdout + proc.stderr
    return True, proc.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--decision", required=True, choices=sorted(ALLOWED))
    parser.add_argument("--operator", required=True, help="project_owner name to record")
    parser.add_argument(
        "--acknowledge",
        action="append",
        default=[],
        help="acknowledge a go_condition (repeat for each); must cover every entry in go_conditions",
    )
    parser.add_argument(
        "--notes",
        default="",
        help="free-form note to add to the decision record",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="override the signoff-form gate (DANGEROUS — operator-only override)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    record_path = root / RECORD_PATH
    if not record_path.exists():
        print(f"missing decision record: {record_path}", file=sys.stderr)
        return 2

    record = json.loads(record_path.read_text(encoding="utf-8"))
    allowed = set(record.get("allowed_decisions", []))
    if args.decision not in allowed:
        print(
            f"decision {args.decision!r} is not in allowed_decisions "
            f"({sorted(allowed)})",
            file=sys.stderr,
        )
        return 2

    go_conditions = list(record.get("go_conditions", []))
    missing = [c for c in go_conditions if c not in args.acknowledge]
    if missing:
        print(
            "ERROR: not all go_conditions acknowledged. Missing:\n  - "
            + "\n  - ".join(missing),
            file=sys.stderr,
        )
        print(
            "\nRe-run with --acknowledge for each go_condition, e.g.:\n"
            + "\n".join(f'  --acknowledge "{c}"' for c in go_conditions),
            file=sys.stderr,
        )
        return 3

    if not args.force:
        ok, msg = validate_signoff_blocking()
        if not ok:
            print(
                "ERROR: signoff form is not fully signed.\n"
                "GAP G8 must be closed before GAP G9 can be flipped.\n\n"
                + msg,
                file=sys.stderr,
            )
            return 4

    backup = record_path.with_suffix(record_path.suffix + ".bak")
    shutil.copyfile(record_path, backup)
    print(f"backup: {backup}")

    record["decision"] = args.decision
    record["decision_metadata"] = {
        "operator": args.operator,
        "flipped_at": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "acknowledged_go_conditions": list(args.acknowledge),
        "notes": args.notes,
        "force_override_used": bool(args.force),
    }
    record_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"updated: {record_path}")
    print(f"  decision    = {args.decision}")
    print(f"  operator    = {args.operator}")
    print(f"  acknowledged {len(args.acknowledge)}/{len(go_conditions)} go_conditions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Revert the broken view-init patches applied by an earlier version of
`tools/patch_view_init.py`. Removes every `# --- odoo-arm view-init-order
patch (begin) ---` block from `def init(self):` bodies in custom-addons.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CUSTOM_ADDONS = REPO_ROOT / "custom-addons"

BEGIN = "# --- odoo-arm view-init-order patch (begin) ---"
END = "# --- odoo-arm view-init-order patch (end) ---"


def revert_file(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    removed = 0
    in_block = False
    for line in lines:
        if not in_block and BEGIN in line:
            in_block = True
            removed += 1
            continue
        if in_block:
            if END in line:
                in_block = False
            continue
        out.append(line)
    if removed:
        path.write_text("".join(out), encoding="utf-8")
    return removed


def main() -> int:
    total = 0
    for path in CUSTOM_ADDONS.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        n = revert_file(path)
        if n:
            print(f"  reverted {n} patch block(s) in {path.relative_to(REPO_ROOT)}")
            total += n
    print(f"\nreverted {total} patch block(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
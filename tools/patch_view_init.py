#!/usr/bin/env python3
"""
Patch every `_auto = False` view's `init()` in the Odoo Armenia custom
addons to defensively `_auto_init()` every sibling real-table model in
the same module before issuing its `CREATE OR REPLACE VIEW` SQL.

Odoo's default `init_models` iterates models in source/registration
order and runs `_auto_init()` then `init()` for each. Several
l10n_am_* modules declare views (`_auto = False`) that JOIN over tables
declared LATER in the same source file, so the view's `init()` runs
against an empty schema and Postgres rejects the view creation with
`UndefinedTable: relation ... does not exist`.

Idempotent: the script only inserts the patch where it isn't already
present.

Usage:
    python3 tools/patch_view_init.py            # patch all views
    python3 tools/patch_view_init.py --check    # report without patching
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CUSTOM_ADDONS = REPO_ROOT / "custom-addons"

PATCH_MARKER_START = "# --- odoo-arm view-init-order patch (begin) ---"
PATCH_MARKER_END = "# --- odoo-arm view-init-order patch (end) ---"

PATCH_BLOCK = '''{start}
# Odoo Armenia init-order safety: ensure every sibling model in this
# module (real tables AND views) is initialized before this view
# issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
# views whose JOIN/SELECT references tables and OTHER VIEWS
# registered LATER in the same source file; Odoo's default per-model
# init_models ordering runs the view's `init()` before its tables and
# dependent views exist, producing UndefinedTable errors.
#
# Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
# pre-builds every sibling real-table model (`_auto_init()`,
# idempotent). Phase B pre-builds every sibling view (`init()`,
# idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
# iterate until either everything is built or no progress is
# possible.
#
# CRITICAL: phase A MUST NOT roll back the cursor on failure,
# because the rollback would undo table creations from prior
# iterations and from prior views. Phase B's view init failures do
# roll back (the view is rebuilt in the next iteration anyway).
import logging
_logger = logging.getLogger("odoo.addons." + (self._module or "_"))


def _sql_table_exists(cr, tablename):
    from odoo.tools.sql import table_exists
    return table_exists(cr, tablename)

_registry = self.env.registry
_module = getattr(self, "_module", None)
if _module:
    _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
    if _progress_set is None:
        _progress_set = set()
        setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
    _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
    if _built_set is None:
        _built_set = set()
        setattr(_registry, "_odoo_arm_view_init_built", _built_set)
    _cr_id = id(self.env.cr)
    _phase_key = (_cr_id, _module, self._name)
    if _phase_key not in _progress_set and _phase_key not in _built_set:
        _progress_set.add(_phase_key)
        try:
            # Phase A: pre-build all sibling real-table models.
            # Do NOT rollback on failure — we want partial progress
            # to stick so subsequent iterations / phases can build on
            # it. Phase A's only "failure" mode is FK references to
            # other (later-built) sibling tables, which resolve on
            # the next iteration once those tables exist.
            _table_todo = [
                _n for _n, _m in _registry.models.items()
                if _m._module == _module and _m._auto and _n != self._name
            ]
            _logger.debug(
                "odoo-arm view-init: %s phase A: %d tables to create",
                self._name, len(_table_todo),
            )
            for _iter in range(40):
                _created = False
                # Re-run _auto_init on EVERY sibling table every
                # iteration. _auto_init is idempotent (no-op if the
                # table already exists), so this is safe. The reason
                # we re-run on every iteration: phase B below rolls
                # back the transaction when a view build fails, which
                # also undoes phase A's prior table creations. We
                # need to re-create those tables so the next phase B
                # iteration has the dependencies it needs.
                for _n in _table_todo:
                    try:
                        self.env[_n]._auto_init()
                        _created = True
                    except Exception as _exc:
                        _logger.debug(
                            "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                            self._name, _n, _exc,
                        )
                if not _created:
                    break
            # Verify tables actually exist after Phase A.
            _missing = [
                _n for _n in _table_todo
                if not _sql_table_exists(self.env.cr, self.env[_n]._table)
            ]
            if _missing:
                _logger.warning(
                    "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                    self._name, len(_missing), len(_table_todo), _missing,
                )

            # Phase B: pre-build sibling view models in the same module
            # until no further progress is possible. Each sibling
            # view's init() is wrapped in a SAVEPOINT so that a failed
            # CREATE VIEW only rolls back to that savepoint — the
            # surrounding transaction (including Phase A's table
            # creations) is preserved for subsequent iterations and
            # for the current view's own SQL at the end.
            for _phase_iter in range(50):
                # Re-run Phase A — idempotent, no-op for tables that
                # already exist. Necessary in case a previous phase
                # B iteration aborted and rolled back the transaction.
                for _n in _table_todo:
                    try:
                        self.env[_n]._auto_init()
                    except Exception:
                        pass

                _built_any = False
                for _n, _m in _registry.models.items():
                    if _m._module != _module or _m._auto or _n == self._name:
                        continue
                    _child_key = (_cr_id, _module, _n)
                    if _child_key in _progress_set or _child_key in _built_set:
                        continue
                    _progress_set.add(_child_key)
                    _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                    try:
                        self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                        self.env[_n].init()
                        self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                        _built_set.add(_child_key)
                        _built_any = True
                    except Exception:
                        try:
                            self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                        except Exception:
                            pass
                    finally:
                        _progress_set.discard(_child_key)
                if not _built_any:
                    break
            _built_set.add(_phase_key)
        finally:
            _progress_set.discard(_phase_key)
{end}
'''


def iter_view_files() -> list[Path]:
    """Return all .py files under custom-addons that contain `_auto = False`."""
    out: list[Path] = []
    for path in CUSTOM_ADDONS.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        if "_auto = False" in text:
            out.append(path)
    return out


def find_view_class_spans(text: str) -> list[tuple[int, int]]:
    """Return list of (class_header_line, body_start_line) for each class with `_auto = False`.

    We use a brace-matching scan from `class ...:` until the indent level
    returns to the class declaration's indent.
    """
    spans: list[tuple[int, int]] = []
    lines = text.splitlines(keepends=True)
    for idx, line in enumerate(lines):
        m = re.match(r"^(?P<indent>\s*)class\s+\w+.*:\s*$", line)
        if not m:
            continue
        class_indent = m.group("indent")
        # Look ahead up to 60 lines for `_auto = False` to confirm this is a view class.
        body = "".join(lines[idx:idx + 60])
        if "_auto = False" not in body:
            continue
        spans.append((idx, idx + 1))
    return spans


def find_init_method(text: str, class_start: int) -> tuple[int, int] | None:
    """Find the `def init(self):` line in the given class body. Return (start_line, body_line)."""
    lines = text.splitlines(keepends=True)
    class_indent = len(re.match(r"^(\s*)", lines[class_start]).group(1))
    body_indent = " " * (class_indent + 4)
    for i in range(class_start + 1, min(class_start + 2000, len(lines))):
        line = lines[i]
        stripped = line.lstrip()
        # Stop scanning at next top-level class or function.
        cur_indent = len(line) - len(stripped)
        if cur_indent <= class_indent and stripped and not stripped.startswith("#"):
            break
        if re.match(rf"^{re.escape(body_indent)}def\s+init\s*\(\s*self\s*(\s*,\s*[^)]*)?\)\s*:\s*$", line):
            return (i, i + 1)
    return None


def patch_file(path: Path, check_only: bool = False) -> tuple[bool, int]:
    """Insert the init-order patch into every view's init() in `path`.

    Returns (changed, num_patched).
    """
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    spans = find_view_class_spans(text)
    edits: list[tuple[int, str]] = []  # (line_index, new_text)
    patched = 0
    for cls_start, _ in spans:
        init_loc = find_init_method(text, cls_start)
        if init_loc is None:
            continue
        init_line, body_line = init_loc
        # Already patched? Check for marker on the body line.
        body = lines[body_line] if body_line < len(lines) else ""
        if PATCH_MARKER_START in body:
            continue
        # Determine the indent of the body block.
        init_indent = re.match(r"^(\s*)", lines[init_line]).group(1)
        # The body indent is one level deeper than the def.
        body_indent = init_indent + "    "
        # Build the patched body. Use replace() instead of .format()
        # because PATCH_BLOCK contains literal `{...}` substrings
        # (e.g. `{self._name}`) that .format() would try to substitute.
        patched_block = PATCH_BLOCK.replace("{start}", PATCH_MARKER_START).replace("{end}", PATCH_MARKER_END)
        # Indent every non-empty line of the patch to body_indent.
        indented = []
        for patch_line in patched_block.splitlines(keepends=True):
            if patch_line.strip():
                indented.append(body_indent + patch_line)
            else:
                indented.append(patch_line)
        # Insert the patch on its own block at the top of init() body.
        new_body = "".join(indented)
        # We replace nothing; we insert a new line at body_line position.
        edits.append((body_line, new_body))
        patched += 1

    if not edits:
        return (False, 0)
    if check_only:
        return (True, patched)

    # Apply edits in reverse line order so earlier insertions don't shift
    # later insertion positions.
    for line_idx, new_text in sorted(edits, key=lambda e: -e[0]):
        lines.insert(line_idx, new_text)
    path.write_text("".join(lines), encoding="utf-8")
    return (True, patched)


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    total_changed = 0
    total_patched = 0
    for path in iter_view_files():
        changed, patched = patch_file(path, check_only=check_only)
        if patched:
            tag = "would patch" if check_only else "patched"
            print(f"  {tag} {patched:3d} view(s) in {path.relative_to(REPO_ROOT)}")
            total_changed += 1 if changed else 0
            total_patched += patched
    mode = "would patch" if check_only else "patched"
    print(f"\n{mode} {total_patched} view(s) across {total_changed} file(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
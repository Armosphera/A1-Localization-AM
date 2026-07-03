# Part of l10n_am_release. See LICENSE for copyright/license details.
#
# Release manifest + project health rollup.
#
# A `l10n_am.release` record is a single point-in-time snapshot of the
# project's status across all installed l10n_am* modules. Per-module lines
# capture live version, manifest version, filesystem size, test count, and
# version alignment.
#
# This module is read-only on Odoo Accounting tables. It only reads
# `ir.module.module` to compute the version manifest, and never
# mutates anything outside the `l10n_am.release*` tables.

import ast
import re

from odoo import _, api, fields, models

_TEST_RE = re.compile(r"^\s*def\s+test_\w+", re.MULTILINE)


_RELEASE_STATE = [
    ("draft", "Draft"),
    ("ready_for_review", "Ready for Review"),
    ("shipped", "Shipped"),
    ("blocked", "Blocked"),
]


_LINE_STATE = [
    ("aligned", "Aligned"),
    ("version_mismatch", "Version Mismatch"),
    ("missing_filesystem", "Missing Filesystem"),
]


class ArmeniaRelease(models.Model):
    _name = "l10n_am.release"
    _description = "Armenia Project Release Snapshot"
    _order = "snapshot_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("Armenia project release"))
    version = fields.Char(
        required=True, default="0.1.0",
        help="Public-facing semver of this release. The first release is 0.1.0.",
    )
    state = fields.Selection(_RELEASE_STATE, default="draft", required=True, index=True)
    snapshot_at = fields.Datetime(default=fields.Datetime.now, required=True)
    notes = fields.Text()
    line_ids = fields.One2many("l10n_am.release.line", "release_id")
    account_move_count_delta = fields.Integer(readonly=True)
    account_account_count_delta = fields.Integer(readonly=True)
    account_tax_count_delta = fields.Integer(readonly=True)
    test_count_total = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    source_file_count = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    total_python_loc = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    module_count = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    version_aligned_count = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    version_mismatch_count = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    missing_filesystem_count = fields.Integer(
        compute="_compute_totals", store=True, readonly=True,
    )
    summary = fields.Char(
        compute="_compute_totals", store=True, readonly=True,
    )

    @api.depends("line_ids.test_count", "line_ids.file_count",
                 "line_ids.python_loc", "line_ids.state")
    def _compute_totals(self):
        for release in self:
            lines = release.line_ids
            release.test_count_total = sum(lines.mapped("test_count"))
            release.source_file_count = sum(lines.mapped("file_count"))
            release.total_python_loc = sum(lines.mapped("python_loc"))
            release.module_count = len(lines)
            release.version_aligned_count = sum(1 for line in lines if line.state == "aligned")
            release.version_mismatch_count = sum(1 for line in lines if line.state == "version_mismatch")
            release.missing_filesystem_count = sum(1 for line in lines if line.state == "missing_filesystem")
            release.summary = _(
                "%(n_module)d modules | %(n_test)d tests | %(n_file)d files | "
                "%(n_loc)d LOC | %(n_aligned)d aligned | %(n_mismatch)d mismatch | "
                "%(n_missing)d missing filesystem"
            ) % {
                "n_module": release.module_count,
                "n_test": release.test_count_total,
                "n_file": release.source_file_count,
                "n_loc": release.total_python_loc,
                "n_aligned": release.version_aligned_count,
                "n_mismatch": release.version_mismatch_count,
                "n_missing": release.missing_filesystem_count,
            }

    def action_mark_ready(self):
        for release in self:
            if release.state != "draft":
                continue
            release.state = "ready_for_review"

    def action_mark_shipped(self):
        for release in self:
            if release.state not in ("draft", "ready_for_review"):
                continue
            release.state = "shipped"

    def action_mark_blocked(self):
        for release in self:
            if release.state == "shipped":
                continue
            release.state = "blocked"

    def action_recompute(self):
        """Re-run the snapshot. Re-reads each module's version + test count."""
        IrModule = self.env["ir.module.module"]
        modules = IrModule.search([
            ("name", "=like", "l10n_am%"),
            ("state", "=", "installed"),
        ], order="name")
        for release in self:
            before_moves = self.env["account.move"].sudo().search_count([])
            before_accounts = self.env["account.account"].sudo().search_count([])
            before_taxes = self.env["account.tax"].sudo().search_count([])
            release.line_ids.unlink()
            line_values = []
            for module in modules:
                file_count, python_loc, test_count, manifest_version = self._scan_module(module.name)
                live_version = module.latest_version or ""
                if file_count is None:
                    state = "missing_filesystem"
                    file_count = python_loc = test_count = 0
                else:
                    state = (
                        "aligned"
                        if manifest_version and self._expected_live_module_version(manifest_version) == live_version
                        else "version_mismatch"
                    )
                line_values.append((0, 0, {
                    "module_name": module.name,
                    "module_version": live_version or "0.0.0",
                    "manifest_version": manifest_version or "",
                    "state": state,
                    "file_count": file_count,
                    "python_loc": python_loc,
                    "test_count": test_count,
                }))
            release.write({
                "line_ids": line_values,
                "account_move_count_delta": self.env["account.move"].sudo().search_count([]) - before_moves,
                "account_account_count_delta": self.env["account.account"].sudo().search_count([]) - before_accounts,
                "account_tax_count_delta": self.env["account.tax"].sudo().search_count([]) - before_taxes,
            })
        return True

    @staticmethod
    def _scan_module(module_name):
        """Read the addon filesystem: count files, count Python LOC, count tests.

        Returns ``(file_count, python_loc, test_count, manifest_version)`` or
        ``(None, None, None, None)`` if the module path can't be resolved.
        """
        from pathlib import Path
        from odoo.modules.module import get_module_path
        try:
            module_path = Path(get_module_path(module_name))
        except Exception:
            return None, None, None, None
        if not module_path.exists():
            return None, None, None, None
        manifest_version = ""
        manifest_path = module_path / "__manifest__.py"
        if manifest_path.exists():
            try:
                manifest_data = ast.literal_eval(manifest_path.read_text(encoding="utf-8"))
                manifest_version = manifest_data.get("version", "") if isinstance(manifest_data, dict) else ""
            except Exception:
                manifest_version = ""
        file_count = 0
        python_loc = 0
        test_count = 0
        for path in module_path.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix in (".py", ".xml", ".csv", ".json", ".md"):
                file_count += 1
            if path.suffix == ".py":
                try:
                    content = path.read_text(encoding="utf-8", errors="ignore")
                    python_loc += sum(1 for line in content.splitlines() if line.strip())
                    test_count += len(_TEST_RE.findall(content))
                except Exception:
                    pass
        return file_count, python_loc, test_count, manifest_version

    @staticmethod
    def _expected_live_module_version(manifest_version):
        parts = (manifest_version or "").split(".")
        if len(parts) >= 2 and parts[0].isdigit() and int(parts[0]) >= 19:
            return manifest_version
        return f"19.0.{manifest_version}" if manifest_version else ""


class ArmeniaReleaseLine(models.Model):
    _name = "l10n_am.release.line"
    _description = "Armenia Project Release Line"
    _order = "release_id, id"

    release_id = fields.Many2one(
        "l10n_am.release", required=True, ondelete="cascade", index=True,
    )
    module_name = fields.Char(required=True)
    module_version = fields.Char(required=True, default="0.0.0")
    manifest_version = fields.Char()
    file_count = fields.Integer(default=0)
    python_loc = fields.Integer(default=0)
    test_count = fields.Integer(default=0)
    state = fields.Selection(_LINE_STATE, default="aligned", required=True)
    notes = fields.Char()

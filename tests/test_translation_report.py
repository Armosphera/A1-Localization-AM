from __future__ import annotations

import json
from pathlib import Path

from scripts.generate_translation_coverage_report import render_exact_graph


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _coverage(root: Path) -> None:
    _write(
        root / "i18n/coverage.json",
        {
            "graph_sha256": "current-graph",
            "installed_modules_sha256": "current-modules",
            "production_ready": False,
            "review_pending": 1,
            "review_states": {"machine_draft": 1},
            "totals": {
                "modules": 1,
                "terms": 1,
                "translated": 1,
                "coverage_percent": 100.0,
                "a1_modules": 0,
                "oca_modules": 0,
                "odoo_modules": 1,
            },
            "modules": {
                "base": {
                    "origin": "odoo",
                    "terms": 1,
                    "translated": 1,
                    "coverage_percent": 100.0,
                }
            },
        },
    )


def test_exact_report_refuses_stale_runtime_evidence(tmp_path):
    root = tmp_path / "repo"
    _coverage(root)
    _write(
        root / "i18n/.runtime-code-report.json",
        {
            "graph_sha256": "old-graph",
            "installed_modules_sha256": "current-modules",
            "ok": True,
        },
    )
    _write(
        root / "i18n/.runtime/roundtrip.json",
        {
            "graph_sha256": "old-graph",
            "installed_modules_sha256": "current-modules",
            "modules": 1,
            "expected_entries": 1,
            "compared_entries": 1,
            "ok": True,
        },
    )
    report = render_exact_graph(root)
    assert "Runtime certification | PENDING" in report
    assert "Runtime result | PASS" not in report


def test_exact_report_accepts_only_complete_current_graph_evidence(tmp_path):
    root = tmp_path / "repo"
    _coverage(root)
    _write(
        root / "i18n/.runtime-code-report.json",
        {
            "graph_sha256": "current-graph",
            "installed_modules_sha256": "current-modules",
            "python_entries": 2,
            "javascript_entries": 3,
            "ok": True,
        },
    )
    _write(
        root / "i18n/.runtime/roundtrip.json",
        {
            "graph_sha256": "current-graph",
            "installed_modules_sha256": "current-modules",
            "modules": 1,
            "expected_entries": 1,
            "compared_entries": 1,
            "source_equal_normalized_entries": 0,
            "ok": True,
        },
    )
    report = render_exact_graph(root)
    assert "Runtime result | PASS" in report
    assert "Runtime certification | PENDING" not in report

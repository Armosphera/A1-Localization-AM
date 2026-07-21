from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPERATOR = ROOT / "scripts" / "operator"


def run_helper(name: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(OPERATOR / name), *args],
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_runtime_intake_latest_honors_root(tmp_path: Path) -> None:
    template = {
        "operator": "<name>",
        "run_timestamp_utc": "<timestamp>",
        "inputs": {"zip_sha256": "<sha>"},
        "result": "pending",
    }
    template_path = tmp_path / "data/release/rc1_runtime_evidence_intake_template.json"
    template_path.parent.mkdir(parents=True)
    template_path.write_text(json.dumps(template), encoding="utf-8")
    run_dir = tmp_path / "data/evidence/runtime/run-001"
    run_dir.mkdir(parents=True)
    manifest = run_dir / "runtime_evidence_manifest.json"
    manifest.write_text("{}\n", encoding="utf-8")
    os.utime(run_dir, (1_600_000_000, 1_600_000_000))
    os.utime(manifest, (1_700_000_000, 1_700_000_000))
    (tmp_path / "a1-suite-by-odoo-v1.0-rc1.zip").write_bytes(b"release")

    proc = run_helper(
        "fill_runtime_evidence_intake.py",
        "--root",
        str(tmp_path),
        "--latest",
        "--operator",
        "Test Operator",
        "--result",
        "pass",
        cwd=tmp_path.parent,
    )

    assert proc.returncode == 0, proc.stderr
    output = tmp_path / "data/release/rc1_runtime_evidence_intake_run-001.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["operator"] == "Test Operator"
    assert payload["result"] == "pass"
    assert payload["inputs"]["zip_sha256"] != "<sha>"
    assert payload["run_timestamp_utc"] == "2023-11-14T22:13:20Z"


def test_runtime_intake_accepts_explicit_archive_outside_root(tmp_path: Path) -> None:
    template_path = tmp_path / "data/release/rc1_runtime_evidence_intake_template.json"
    template_path.parent.mkdir(parents=True)
    template_path.write_text(
        json.dumps(
            {
                "operator": "<name>",
                "run_timestamp_utc": "<timestamp>",
                "inputs": {"zip_sha256": "<sha>"},
                "result": "pending",
            }
        ),
        encoding="utf-8",
    )
    run_dir = tmp_path / "data/evidence/runtime/run-002"
    run_dir.mkdir(parents=True)
    (run_dir / "runtime_evidence_manifest.json").write_text("{}\n", encoding="utf-8")
    archive = tmp_path.parent / "tagged-release.zip"
    archive.write_bytes(b"tagged release")

    proc = run_helper(
        "fill_runtime_evidence_intake.py",
        "--root",
        str(tmp_path),
        "--run-dir",
        str(run_dir),
        "--archive",
        str(archive),
        "--operator",
        "Test Operator",
        cwd=tmp_path.parent,
    )

    assert proc.returncode == 0, proc.stderr
    payload = json.loads(
        (tmp_path / "data/release/rc1_runtime_evidence_intake_run-002.json").read_text(encoding="utf-8")
    )
    assert payload["inputs"]["zip_sha256"] != "<sha>"


def test_reviewer_template_honors_root_and_relative_output(tmp_path: Path) -> None:
    matrix_path = tmp_path / "data/governance/rc1_release_gate_matrix_v1.0.json"
    matrix_path.parent.mkdir(parents=True)
    matrix_path.write_text(
        json.dumps(
            {
                "gates": [
                    {
                        "id": "RC1-GATE-001",
                        "name": "Test gate",
                        "owner": "project_owner",
                        "status": "critical",
                        "required_evidence": ["proof"],
                        "blocking_conditions": ["missing_proof"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    proc = run_helper(
        "render_reviewer_decisions.py",
        "--root",
        str(tmp_path),
        "--out",
        "private/reviewer.md",
        cwd=tmp_path.parent,
    )

    assert proc.returncode == 0, proc.stderr
    assert "RC1-GATE-001" in (tmp_path / "private/reviewer.md").read_text(encoding="utf-8")


def test_signoff_validator_maps_required_role_keys(tmp_path: Path) -> None:
    form_path = tmp_path / "docs/rc1_uat_signoff_forms_v1.0.md"
    form_path.parent.mkdir(parents=True)
    headings = [
        "Project owner signoff",
        "Finance product owner signoff",
        "Odoo technical lead signoff",
        "Security owner signoff",
        "Operations owner signoff",
        "Legal knowledge owner signoff",
    ]
    form_path.write_text(
        "\n".join(f"## {heading}\n\n- Approved: `[ ]`\n- Name/date:\n" for heading in headings),
        encoding="utf-8",
    )
    decision_path = tmp_path / "data/release/rc1_go_no_go_decision_record.json"
    decision_path.parent.mkdir(parents=True)
    decision_path.write_text(
        json.dumps(
            {
                "required_signoffs": [
                    "project_owner",
                    "finance_product_owner",
                    "odoo_technical_lead",
                    "security_owner",
                    "operations_owner",
                    "legal_knowledge_owner",
                ]
            }
        ),
        encoding="utf-8",
    )

    proc = run_helper("validate_signoff_form.py", "--root", str(tmp_path), "--json")

    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["missing_role_sections"] == []
    assert report["fully_signed"] is False


def test_signoff_validator_accepts_exactly_one_project_decision(tmp_path: Path) -> None:
    form_path = tmp_path / "docs/rc1_uat_signoff_forms_v1.0.md"
    form_path.parent.mkdir(parents=True)
    headings = [
        "Project owner signoff",
        "Finance product owner signoff",
        "Odoo technical lead signoff",
        "Security owner signoff",
        "Operations owner signoff",
        "Legal knowledge owner signoff",
    ]
    sections = []
    for heading in headings:
        checkbox = (
            "- Decision: `[x] GO  [ ] CONDITIONAL GO  [ ] NO-GO`"
            if heading.startswith("Project")
            else "- Approved: `[x]`"
        )
        sections.append(f"## {heading}\n\n{checkbox}\n- Name/date: Test Owner / 2026-07-10\n")
    form_path.write_text("\n".join(sections), encoding="utf-8")
    decision_path = tmp_path / "data/release/rc1_go_no_go_decision_record.json"
    decision_path.parent.mkdir(parents=True)
    decision_path.write_text(
        json.dumps(
            {
                "required_signoffs": [
                    "project_owner",
                    "finance_product_owner",
                    "odoo_technical_lead",
                    "security_owner",
                    "operations_owner",
                    "legal_knowledge_owner",
                ]
            }
        ),
        encoding="utf-8",
    )

    proc = run_helper("validate_signoff_form.py", "--root", str(tmp_path), "--json")

    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads(proc.stdout)
    assert report["fully_signed"] is True


def test_backup_capture_fails_closed_when_evidence_files_are_missing(tmp_path: Path) -> None:
    spec_path = tmp_path / "data/governance/backup_restore_drills.json"
    spec_path.parent.mkdir(parents=True)
    spec_path.write_text(
        json.dumps(
            {
                "drills": [
                    {
                        "id": "DRILL-001",
                        "frequency": "release",
                        "scenario": "restore test",
                        "evidence": ["manifest"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    proc = run_helper(
        "capture_backup_drill.py",
        "--root",
        str(tmp_path),
        "--operator",
        "Test Operator",
        "--site",
        "test-site",
        "--release",
        "1.0.0-rc1",
        "--database-dump",
        "missing-db.dump",
        "--filestore-archive",
        "missing-filestore.tgz",
        "--release-artifact",
        "missing-release.zip",
        "--source-backup-timestamp",
        "2026-07-10T18:00:00Z",
        "--target-host",
        "backup-host",
        "--smoke-test-result",
        "pass",
        "--finance-tie-out-sample",
        "missing-finance.txt",
        "--legal-rag-citation-sample",
        "missing-legal.txt",
        "--decision",
        "passed",
        "--reviewer",
        "Test Reviewer",
    )

    assert proc.returncode == 2
    assert "missing files" in proc.stderr
    assert not (tmp_path / "data/evidence/backup").exists()


def test_backup_capture_generates_complete_evidence_without_placeholders(tmp_path: Path) -> None:
    files = []
    for name in ["database.dump", "filestore.tgz", "release.zip", "finance.txt", "legal.txt"]:
        path = tmp_path / name
        path.write_text(f"{name} evidence\n", encoding="utf-8")
        files.append(path)
    out_dir = tmp_path / "backup-evidence"

    proc = run_helper(
        "capture_backup_drill.py",
        "--root",
        str(ROOT),
        "--operator",
        "Test Operator",
        "--site",
        "test-site",
        "--release",
        "1.0.0-rc1",
        "--database-dump",
        str(files[0]),
        "--filestore-archive",
        str(files[1]),
        "--release-artifact",
        str(files[2]),
        "--source-backup-timestamp",
        "2026-07-10T18:00:00Z",
        "--target-host",
        "backup-host",
        "--smoke-test-result",
        "pass",
        "--finance-tie-out-sample",
        str(files[3]),
        "--legal-rag-citation-sample",
        str(files[4]),
        "--decision",
        "passed",
        "--reviewer",
        "Test Reviewer",
        "--out-dir",
        str(out_dir),
        cwd=tmp_path,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    form = (out_dir / "drill_evidence_form.md").read_text(encoding="utf-8")
    assert "<fill in>" not in form
    assert "Decision: passed" in form
    manifest = json.loads((out_dir / "backup_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["components"]) == 3
    assert all(item["sha256"] for item in manifest["components"])


def test_restore_capture_records_supplied_source_manifest(tmp_path: Path) -> None:
    source = tmp_path / "data/evidence/backup/run/backup_manifest.json"
    source.parent.mkdir(parents=True)
    source.write_text("{}\n", encoding="utf-8")
    evidence_files = []
    for name in ["odoo.log", "finance.txt", "legal.txt"]:
        path = tmp_path / name
        path.write_text("evidence\n", encoding="utf-8")
        evidence_files.append(path)

    proc = run_helper(
        "capture_restore_drill.py",
        "--root",
        str(tmp_path),
        "--source-manifest",
        str(source.relative_to(tmp_path)),
        "--target-host",
        "restore-host",
        "--operator",
        "Test Operator",
        "--database-restore-exit-code",
        "0",
        "--filestore-checksum-match",
        "yes",
        "--odoo-startup-log",
        str(evidence_files[0]),
        "--finance-tie-out-sample",
        str(evidence_files[1]),
        "--legal-rag-citation-sample",
        str(evidence_files[2]),
        "--smoke-test-result",
        "pass",
        "--reviewer",
        "Test Reviewer",
        "--decision",
        "passed",
        "--run-name",
        "restore-run",
        cwd=tmp_path.parent,
    )

    assert proc.returncode == 0, proc.stderr
    form = (tmp_path / "data/evidence/runtime/restore-run/restore_evidence_form.md").read_text(
        encoding="utf-8"
    )
    assert f"Source manifest: {source}" in form


def test_restore_capture_rejects_inconsistent_passed_decision(tmp_path: Path) -> None:
    source = tmp_path / "backup_manifest.json"
    source.write_text("{}\n", encoding="utf-8")
    evidence = tmp_path / "evidence.txt"
    evidence.write_text("evidence\n", encoding="utf-8")

    proc = run_helper(
        "capture_restore_drill.py",
        "--root",
        str(tmp_path),
        "--source-manifest",
        str(source),
        "--target-host",
        "restore-host",
        "--operator",
        "Test Operator",
        "--database-restore-exit-code",
        "1",
        "--filestore-checksum-match",
        "yes",
        "--odoo-startup-log",
        str(evidence),
        "--finance-tie-out-sample",
        str(evidence),
        "--legal-rag-citation-sample",
        str(evidence),
        "--smoke-test-result",
        "pass",
        "--reviewer",
        "Test Reviewer",
        "--decision",
        "passed",
        "--run-name",
        "rejected-run",
    )

    assert proc.returncode == 2
    assert "cannot record a passed restore drill" in proc.stderr
    assert not (tmp_path / "data/evidence/runtime/rejected-run").exists()


def test_go_no_go_helper_has_no_force_override() -> None:
    proc = run_helper("set_go_no_go_decision.py", "--help")

    assert proc.returncode == 0
    assert "--force" not in proc.stdout


def test_runtime_intake_latest_orders_by_run_name_not_mtime(tmp_path: Path) -> None:
    template = {
        "operator": "<name>",
        "run_timestamp_utc": "<timestamp>",
        "inputs": {"zip_sha256": "<sha>"},
        "result": "pending",
    }
    template_path = tmp_path / "data/release/rc1_runtime_evidence_intake_template.json"
    template_path.parent.mkdir(parents=True)
    template_path.write_text(json.dumps(template), encoding="utf-8")
    older = tmp_path / "data/evidence/runtime/20260101_000000_older"
    newer = tmp_path / "data/evidence/runtime/20260202_000000_newer"
    for run_dir in (older, newer):
        run_dir.mkdir(parents=True)
        (run_dir / "runtime_evidence_manifest.json").write_text("{}\n", encoding="utf-8")
    # A fresh clone does not preserve directory mtimes: simulate the worst
    # case, where the filesystem claims the older run is the newest write.
    # --latest must still pick the run the directory name says is newest.
    os.utime(older, (1_700_000_000, 1_700_000_000))
    os.utime(newer, (1_600_000_000, 1_600_000_000))
    (tmp_path / "a1-suite-by-odoo-v1.0-rc1.zip").write_bytes(b"release")

    proc = run_helper(
        "fill_runtime_evidence_intake.py",
        "--root",
        str(tmp_path),
        "--latest",
        "--operator",
        "Test Operator",
        cwd=tmp_path.parent,
    )

    assert proc.returncode == 0, proc.stderr
    expected = tmp_path / "data/release/rc1_runtime_evidence_intake_20260202_000000_newer.json"
    assert expected.exists(), sorted(
        p.name for p in (tmp_path / "data/release").iterdir())

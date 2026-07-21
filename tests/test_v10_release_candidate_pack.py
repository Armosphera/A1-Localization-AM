from pathlib import Path
import importlib.util
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_rc1_release_gate_matrix_has_non_negotiables():
    matrix = json.loads((ROOT / 'data/governance/rc1_release_gate_matrix_v1.0.json').read_text(encoding='utf-8'))
    assert matrix['release'] in {'1.0.0-rc1', '1.0.0'}
    assert matrix['policy']['enterprise_code_allowed'] is False
    assert matrix['policy']['accounting_write_allowed'] is False
    assert matrix['policy']['real_credentials_allowed'] is False
    assert matrix['policy']['legal_answers_require_citations'] is True
    assert len(matrix['gates']) >= 10


def test_rc1_package_validator_passes():
    result = subprocess.run(
        [sys.executable, 'scripts/validate_rc1_release_package.py', '.'],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert 'release package validation OK' in result.stdout
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    assert version in {'1.0.0-rc1', '1.0.0'}


def test_rc1_report_generator(tmp_path):
    out = tmp_path / 'rc1_report.md'
    result = subprocess.run(
        [sys.executable, 'scripts/generate_rc1_gate_report.py', '--output', str(out)],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    text = out.read_text(encoding='utf-8')
    assert 'v1.0 RC1 Release Gate Report' in text
    assert 'Decision:' in text
    assert 'RC1-GATE-005' in text
    assert 'Automated evidence status: **PASS (development/UAT only)**' in text
    assert 'data/evidence/runtime/' in text
    assert '/runtime_evidence_manifest.json' in text
    assert 'This does not set the reviewer decision or authorize production deployment.' in text


def test_rc1_report_generator_refuses_to_overwrite_human_decisions(tmp_path):
    out = tmp_path / 'signed_rc1_report.md'
    original = '# Signed release report\n\nDecision: `[x] GO  [ ] CONDITIONAL GO  [ ] NO-GO`\n'
    out.write_text(original, encoding='utf-8')

    result = subprocess.run(
        [sys.executable, 'scripts/generate_rc1_gate_report.py', '--output', str(out)],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )

    assert result.returncode == 2
    assert 'Refusing to overwrite human release decisions' in result.stderr
    assert out.read_text(encoding='utf-8') == original


def test_latest_runtime_evidence_orders_by_bundle_name_not_mtime(tmp_path):
    sys.path.insert(0, str(ROOT / 'scripts'))
    try:
        spec = importlib.util.spec_from_file_location(
            'generate_rc1_gate_report', ROOT / 'scripts/generate_rc1_gate_report.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(ROOT / 'scripts'))

    runtime = tmp_path / 'data/evidence/runtime'
    older = runtime / '20260101_000000_older_run'
    newer = runtime / '20260202_000000_newer_run'
    for bundle in (older, newer):
        bundle.mkdir(parents=True)
        (bundle / 'runtime_evidence_manifest.json').write_text('{}', encoding='utf-8')
    # A fresh clone does not preserve mtimes, so on CI the filesystem may
    # claim any bundle is the newest write. The report must attach the
    # chronologically newest run — the one the directory name declares.
    os.utime(older / 'runtime_evidence_manifest.json', (2_000_000_000, 2_000_000_000))
    os.utime(newer / 'runtime_evidence_manifest.json', (1_000_000_000, 1_000_000_000))

    selected = module.latest_runtime_evidence(tmp_path)
    assert selected is not None
    assert selected['directory'] == newer

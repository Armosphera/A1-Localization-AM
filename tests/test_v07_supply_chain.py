from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def test_generate_and_validate_sbom(tmp_path):
    out = tmp_path / 'sbom.json'
    p = run('scripts/generate_cyclonedx_sbom.py', '--root', '.', '--out', str(out))
    assert p.returncode == 0, p.stdout
    data = json.loads(out.read_text())
    assert data['bomFormat'] == 'CycloneDX'
    assert data['components']
    names = {c['name'] for c in data['components']}
    assert 'openpyxl' in names
    p = run('scripts/validate_sbom.py', str(out))
    assert p.returncode == 0, p.stdout


def test_license_policy_validator():
    p = run('scripts/validate_license_policy.py', '--root', '.', '--policy', 'data/governance/license_policy.json')
    assert p.returncode == 0, p.stdout


def test_ci_workflow_validator():
    p = run('scripts/validate_ci_workflows.py', '.github/workflows/ci.yml')
    assert p.returncode == 0, p.stdout


def test_release_evidence_generator(tmp_path):
    out = tmp_path / 'evidence.md'
    p = run('scripts/generate_release_evidence.py', '--root', '.', '--out', str(out))
    assert p.returncode == 0, p.stdout
    assert out.exists()
    p = run('scripts/validate_release_evidence.py', str(out))
    assert p.returncode == 0, p.stdout


def test_source_pin_validator_non_production_allows_prototype_exceptions():
    p = run('scripts/validate_source_pins.py', '--root', '.')
    assert p.returncode == 0, p.stdout

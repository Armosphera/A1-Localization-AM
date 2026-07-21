import json
import subprocess
import sys
from pathlib import Path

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
    assert 'cffi' in names
    assert 'pycparser' in names
    assert 'openupgradelib' in names
    assert 'python-barcode' in names
    assert 'Odoo Community' in names
    assert 'whisper.cpp runtime' in names
    assert 'A1 Voice STT: primary' in names
    assert 'A1 Voice STT: fallback' in names
    assert 'A1 Voice TTS candidate: piper-gor-v3-evaluation' in names
    assert 'piper-tts' in names
    assert 'A1 password blocklist: SecLists 10k' in names
    assert {
        'OCA: auditlog',
        'OCA: auth_session_timeout',
        'OCA: barcodes_generator_abstract',
        'OCA: barcodes_generator_product',
        'OCA: base_exception',
        'OCA: base_location',
        'OCA: base_tier_validation',
        'OCA: queue_job',
        'OCA: report_xlsx',
        'OCA: sign_oca',
        'OCA: web_responsive',
    }.issubset(names)
    report_xlsx = next(c for c in data['components'] if c['name'] == 'OCA: report_xlsx')
    assert report_xlsx['version'] == '19.0.1.0.2'
    assert report_xlsx['licenses'] == [{'license': {'id': 'AGPL-3'}}]
    properties = {item['name']: item['value'] for item in report_xlsx['properties']}
    assert properties['a1:distribution_tier'] == 'default'
    assert properties['a1:corresponding_source_required'] == 'true'
    auditlog = next(c for c in data['components'] if c['name'] == 'OCA: auditlog')
    auditlog_properties = {item['name']: item['value'] for item in auditlog['properties']}
    assert auditlog_properties['a1:distribution_tier'] == 'optional'
    assert auditlog_properties['a1:maturity'] == 'Beta'
    sign_oca = next(c for c in data['components'] if c['name'] == 'OCA: sign_oca')
    sign_properties = {item['name']: item['value'] for item in sign_oca['properties']}
    assert sign_oca['licenses'] == [{'license': {'id': 'AGPL-3'}}]
    assert sign_properties['a1:distribution_tier'] == 'held'
    assert sign_properties['a1:maturity'] == 'Beta'
    password_blocklist = next(
        c for c in data['components']
        if c['name'] == 'A1 password blocklist: SecLists 10k'
    )
    password_properties = {
        item['name']: item['value'] for item in password_blocklist['properties']
    }
    assert password_blocklist['licenses'] == [{'license': {'id': 'MIT'}}]
    assert password_properties['a1:rows'] == '10000'
    assert password_properties['a1:content_sha256'] == (
        '4adb3f0afb4a10cf19ebe48d8c69a46f934bbc8d77c694c210564f9583e7f4ba'
    )
    openupgradelib = next(c for c in data['components'] if c['name'] == 'openupgradelib')
    assert openupgradelib['version'] == '3.13.5'
    assert openupgradelib['licenses'] == [{'license': {'id': 'AGPL-3'}}]
    runtime_properties = {
        item['name']: item['value'] for item in openupgradelib['properties']
    }
    assert runtime_properties['a1:required_by'] == 'queue_job'
    assert runtime_properties['a1:source_archive'].endswith(
        'openupgradelib-3.13.5.tar.gz'
    )
    python_barcode = next(c for c in data['components'] if c['name'] == 'python-barcode')
    assert python_barcode['version'] == '0.16.1'
    assert python_barcode['licenses'] == [{'license': {'id': 'MIT'}}]
    barcode_properties = {
        item['name']: item['value'] for item in python_barcode['properties']
    }
    assert barcode_properties['a1:required_by'] == 'barcodes_generator_abstract'
    assert barcode_properties['a1:source_archive'].endswith(
        'python_barcode-0.16.1.tar.gz'
    )
    cffi = next(c for c in data['components'] if c['name'] == 'cffi')
    cffi_properties = {item['name']: item['value'] for item in cffi['properties']}
    assert cffi['version'] == '2.1.0'
    assert cffi['licenses'] == [{'license': {'id': 'MIT-0'}}]
    assert cffi_properties['a1:distribution_state'] == 'hash_locked_container_dependency'
    assert cffi_properties['a1:required_by'] == 'a1_whatsapp_bridge_linux_cert'
    pycparser = next(c for c in data['components'] if c['name'] == 'pycparser')
    assert pycparser['version'] == '3.0'
    assert pycparser['licenses'] == [{'license': {'id': 'BSD-3-Clause'}}]
    cryptography = next(c for c in data['components'] if c['name'] == 'cryptography')
    cryptography_properties = {
        item['name']: item['value'] for item in cryptography['properties']
    }
    assert cryptography_properties['a1:required_by'] == 'a1_whatsapp_bridge_linux_cert'
    odoo = next(c for c in data['components'] if c['name'] == 'Odoo Community')
    odoo_properties = {item['name']: item['value'] for item in odoo['properties']}
    assert odoo['version'] == '19.0.20260630'
    assert odoo['licenses'] == [{'license': {'id': 'LGPL-3.0-only'}}]
    assert odoo_properties['a1:source_commit'] == (
        'a893a307689d17f4d0a59d96b566e1dcdf17707f'
    )
    assert odoo_properties['a1:corresponding_source_sha256'] == (
        '4433b4c804b23d54012d588e1b9298887f358bf728741027c05077a322676a35'
    )
    voice_primary = next(c for c in data['components'] if c['name'] == 'A1 Voice STT: primary')
    voice_properties = {item['name']: item['value'] for item in voice_primary['properties']}
    assert voice_primary['licenses'] == [{'license': {'id': 'Apache-2.0'}}]
    assert voice_properties['a1:distribution_state'] == 'external_locked_not_bundled'
    assert voice_properties['a1:runtime_sha256'] == (
        '381e511b099560f3eeb0c988ad4658a7fe0d169fb78421ec381b2043fb01c793'
    )
    piper = next(c for c in data['components'] if c['name'] == 'piper-tts')
    piper_properties = {item['name']: item['value'] for item in piper['properties']}
    assert piper['version'] == '1.5.0'
    assert piper['licenses'] == [{'license': {'id': 'GPL-3.0-or-later'}}]
    assert piper_properties['a1:required_by'] == 'a1_voice_tts_local_evaluator'
    tts_model = next(
        c for c in data['components']
        if c['name'] == 'A1 Voice TTS candidate: piper-gor-v3-evaluation'
    )
    tts_properties = {item['name']: item['value'] for item in tts_model['properties']}
    assert tts_model['licenses'] == [{'license': {'id': 'GPL-2.0'}}]
    assert tts_properties['a1:model_sha256'] == (
        '1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c'
    )
    p = run('scripts/validate_sbom.py', str(out))
    assert p.returncode == 0, p.stdout


def test_license_policy_validator():
    p = run('scripts/validate_license_policy.py', '--root', '.', '--policy', 'data/governance/license_policy.json')
    assert p.returncode == 0, p.stdout


def test_ci_workflow_validator():
    p = run('scripts/validate_ci_workflows.py', '.github/workflows/ci.yml')
    assert p.returncode == 0, p.stdout


def test_ci_workflow_validator_rejects_shallow_signed_source_checkout(tmp_path):
    workflow = Path('.github/workflows/ci.yml').read_text(encoding='utf-8')
    full_checkout = (
        '      - uses: actions/checkout@v4\n'
        '        with:\n'
        '          # Release identity compares the PR merge commit with its parents.\n'
        '          fetch-depth: 0\n'
    )
    assert full_checkout in workflow
    shallow_workflow = tmp_path / 'ci.yml'
    shallow_workflow.write_text(
        workflow.replace(full_checkout, '      - uses: actions/checkout@v4\n'),
        encoding='utf-8',
    )

    p = run('scripts/validate_ci_workflows.py', str(shallow_workflow))

    assert p.returncode == 1
    assert 'full history for signed-source merge identity' in p.stdout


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
    assert 'OCA exact source lock: 45 module(s), 14 default' in p.stdout

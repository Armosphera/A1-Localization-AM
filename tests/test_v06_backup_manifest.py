import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_backup_manifest_command(tmp_path):
    out = tmp_path / 'manifest.json'
    subprocess.run([
        'python3', str(ROOT / 'scripts/backup_manifest.py'),
        '--site', 'test', '--release', '0.6',
        '--component', str(ROOT / 'README.md'),
        '--out', str(out),
    ], check=True)
    payload = json.loads(out.read_text(encoding='utf-8'))
    assert payload['site'] == 'test'
    assert payload['components'][0]['exists'] is True
    assert payload['restore_required'] is True

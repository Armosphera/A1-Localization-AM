#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, hashlib, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, cwd: Path):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
        return p.returncode, p.stdout.strip()
    except Exception as e:
        return 99, str(e)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--out', default='docs/release_evidence_generated.md')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    sbom = root/'bom'/'cyclonedx-sbom.generated.json'
    if not sbom.exists():
        code, out = run([sys.executable, 'scripts/generate_cyclonedx_sbom.py', '--root', '.', '--out', 'bom/cyclonedx-sbom.generated.json'], root)
        if code != 0:
            raise SystemExit(out)
    manifest = root/'RELEASE_MANIFEST.json'
    version = 'unknown'
    file_count = 'unknown'
    if manifest.exists():
        data = json.loads(manifest.read_text(encoding='utf-8'))
        version = data.get('version','unknown')
        file_count = data.get('file_count','unknown')
    checks = []
    for label, cmd in [
        ('SBOM validation', [sys.executable, 'scripts/validate_sbom.py', 'bom/cyclonedx-sbom.generated.json']),
        ('License policy', [sys.executable, 'scripts/validate_license_policy.py', '--root', '.', '--policy', 'data/governance/license_policy.json']),
        ('CI workflow controls', [sys.executable, 'scripts/validate_ci_workflows.py', '.github/workflows/ci.yml']),
        ('Secret scan', [sys.executable, 'scripts/check_no_secrets.py', '.']),
    ]:
        code, output = run(cmd, root)
        checks.append((label, code, output.splitlines()[-5:]))
    lines = [
        '# A1 Suite release evidence',
        '',
        f'Generated at: {datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")}',
        f'Release manifest version: {version}',
        f'Release manifest file count: {file_count}',
        f'SBOM SHA-256: `{sha(sbom)}`',
        '',
        '## Control checks',
        '',
        '| Check | Status | Notes |',
        '|---|---:|---|',
    ]
    failed = False
    for label, code, tail in checks:
        failed = failed or code != 0
        safe_tail = '<br>'.join(x.replace('|','\\|') for x in tail) or 'no output'
        lines.append(f'| {label} | {"PASS" if code == 0 else "FAIL"} | {safe_tail} |')
    lines += [
        '',
        '## Boundaries confirmed',
        '',
        '- No live connection to the local legacy ERP is performed by the evidence generator.',
        '- No real credentials are required.',
        '- Odoo accounting write targets remain blocked by project policy.',
        '- Legal RAG answer generation remains citation-first.',
        '',
        '## Deferred gates',
        '',
        '- Real LAN discovery.',
        '- Odoo test database staging UAT.',
        '- Production dependency pinning and lockfile freeze.',
        '- Full reviewed ARLIS COA seed.',
    ]
    outp = root/args.out
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Wrote {outp}')
    return 1 if failed else 0

if __name__ == '__main__':
    raise SystemExit(main())

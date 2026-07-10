#!/usr/bin/env python3
"""Generate a lightweight CycloneDX JSON SBOM for the A1 skeleton.

This intentionally uses only the Python standard library so it can run offline.
It is not a replacement for a full dependency resolver; it creates a release
inventory from checked-in manifests and marks unresolved versions as NOASSERTION.
"""
from __future__ import annotations
import argparse, ast, json, re, hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


def clean_req(line: str):
    line = line.strip()
    if not line or line.startswith('#'):
        return None
    if ' #' in line:
        line = line.split(' #', 1)[0].strip()
    m = re.match(r'([A-Za-z0-9_.-]+)\s*([<>=!~]+.*)?$', line)
    if not m:
        return {'name': line, 'version': 'NOASSERTION'}
    name, spec = m.group(1), (m.group(2) or '').strip()
    version = 'NOASSERTION'
    if spec.startswith('=='):
        version = spec[2:]
    else:
        version = spec or 'NOASSERTION'
    return {'name': name, 'version': version}


def manifest_license(path: Path):
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
        if not tree.body or not isinstance(tree.body[0], ast.Expr):
            return None
        data = ast.literal_eval(tree.body[0].value)
        if isinstance(data, dict):
            return data
    except Exception:
        return None
    return None


def comp(name: str, version: str = 'NOASSERTION', typ: str = 'library', license_id: str = 'NOASSERTION', source: str = '', purl: str | None = None):
    c = {
        'type': typ,
        'name': name,
        'version': version or 'NOASSERTION',
        'licenses': [{'license': {'id': license_id or 'NOASSERTION'}}],
        'properties': [{'name': 'a1:source_path', 'value': source}],
    }
    if purl:
        c['purl'] = purl
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--out', default='bom/cyclonedx-sbom.generated.json')
    ap.add_argument('--version', default='0.7')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    components = []

    # A1 Odoo modules
    for mf in sorted((root / 'addons_a1').glob('*/__manifest__.py')):
        data = manifest_license(mf) or {}
        name = data.get('name') or mf.parent.name
        version = data.get('version') or '0.0.0'
        lic = data.get('license') or 'NOASSERTION'
        components.append(comp(str(name), str(version), 'application', str(lic), mf.relative_to(root).as_posix()))

    # Python helper requirements
    req = root / 'requirements.txt'
    if req.exists():
        for line in req.read_text(encoding='utf-8').splitlines():
            item = clean_req(line)
            if item:
                components.append(comp(item['name'], item['version'], 'library', 'NOASSERTION', 'requirements.txt', f"pkg:pypi/{item['name']}"))

    # MCP Node packages
    for pkg in sorted((root / 'mcp').glob('*/package.json')):
        data = read_json(pkg)
        components.append(comp(data.get('name', pkg.parent.name), data.get('version', 'NOASSERTION'), 'application', 'NOASSERTION', pkg.relative_to(root).as_posix()))
        for section, scope in [('dependencies', 'runtime'), ('devDependencies', 'dev')]:
            for name, version in sorted((data.get(section) or {}).items()):
                components.append(comp(name, str(version), 'library', 'NOASSERTION', pkg.relative_to(root).as_posix(), f"pkg:npm/{name}"))

    # OCA candidates are inventory candidates, not installed dependencies.
    ocaj = root / 'addons_oca' / 'oca_candidates.json'
    if ocaj.exists():
        data = read_json(ocaj)
        candidates = data if isinstance(data, list) else data.get('candidates', [])
        for item in candidates:
            name = item.get('module') or item.get('name') or item.get('repository') or 'oca-candidate'
            lic = item.get('license') or 'NOASSERTION'
            version = item.get('odoo_version') or item.get('branch') or '19.0-candidate'
            components.append(comp(f"OCA candidate: {name}", version, 'library', lic, 'addons_oca/oca_candidates.json'))

    # Deterministic sort and serial number.
    components = sorted(components, key=lambda x: (x['name'].lower(), x.get('version',''), x['properties'][0]['value']))
    serial_seed = json.dumps(components, sort_keys=True).encode('utf-8')
    serial = hashlib.sha256(serial_seed).hexdigest()
    bom = {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.6',
        'serialNumber': f"urn:uuid:a1-suite-{serial[:8]}-{serial[8:12]}-{serial[12:16]}-{serial[16:20]}-{serial[20:32]}",
        'version': 1,
        'metadata': {
            'timestamp': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'),
            'component': {'type': 'application', 'name': 'A1 Suite by Odoo', 'version': args.version},
            'properties': [{'name': 'a1:accounting_mode', 'value': 'import-only/read-only'}],
        },
        'components': components,
    }
    out = root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(bom, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(out), 'components': len(components), 'specVersion': bom['specVersion']}, indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

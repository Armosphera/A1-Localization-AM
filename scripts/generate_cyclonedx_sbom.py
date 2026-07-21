#!/usr/bin/env python3
"""Generate a lightweight CycloneDX JSON SBOM for A1 Suite.

This runs offline from checked-in manifests and the validated exact OCA lock. It
is not a replacement for a full dependency resolver; unresolved versions remain
explicitly marked as NOASSERTION.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from fetch_oca import load_pins, load_runtime_dependencies
from release_time import release_datetime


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
    version = spec[2:] if spec.startswith('==') else spec or 'NOASSERTION'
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


def comp(
    name: str,
    version: str = 'NOASSERTION',
    typ: str = 'library',
    license_id: str = 'NOASSERTION',
    source: str = '',
    purl: str | None = None,
    extra_properties: dict[str, str] | None = None,
):
    properties = [{'name': 'a1:source_path', 'value': source}]
    properties.extend(
        {'name': name, 'value': value}
        for name, value in sorted((extra_properties or {}).items())
    )
    license_record = (
        {'expression': license_id}
        if ' OR ' in license_id or ' AND ' in license_id
        else {'license': {'id': license_id or 'NOASSERTION'}}
    )
    c = {
        'type': typ,
        'name': name,
        'version': version or 'NOASSERTION',
        'licenses': [license_record],
        'properties': properties,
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

    python_license_lock_path = root / 'data/governance/python_dependency_license_lock.json'
    python_license_lock = (
        read_json(python_license_lock_path).get('packages', {})
        if python_license_lock_path.exists()
        else {}
    )

    # A1 Odoo modules
    for mf in sorted((root / 'addons_a1').glob('*/__manifest__.py')):
        data = manifest_license(mf) or {}
        name = data.get('name') or mf.parent.name
        version = data.get('version') or '0.0.0'
        lic = data.get('license') or 'NOASSERTION'
        components.append(comp(str(name), str(version), 'application', str(lic), mf.relative_to(root).as_posix()))

    # Independently updatable A1 service components are outside the Odoo addon
    # graph but remain first-class shipped source and must not disappear from
    # the distribution inventory.
    component_policy_path = root / 'data/governance/whatsapp_component_bundle_policy_v1.json'
    if component_policy_path.exists():
        component_policy = read_json(component_policy_path)
        policy_sha256 = hashlib.sha256(component_policy_path.read_bytes()).hexdigest()
        for item in component_policy['component_licenses']:
            components.append(
                comp(
                    item['name'],
                    item['version'],
                    'application' if item['name'] == component_policy['component'] else 'library',
                    item['license_expression'],
                    item['source_path'],
                    extra_properties={
                        'a1:component_bundle_policy_sha256': policy_sha256,
                        'a1:distribution_state': 'provider_disabled_optional_component',
                    },
                )
            )

    # Python helper requirements
    req = root / 'requirements.txt'
    if req.exists():
        for line in req.read_text(encoding='utf-8').splitlines():
            item = clean_req(line)
            if item:
                locked_license = python_license_lock.get(
                    f"{item['name']}=={item['version']}", {}
                ).get('license_expression', 'NOASSERTION')
                components.append(comp(item['name'], item['version'], 'library', locked_license, 'requirements.txt', f"pkg:pypi/{item['name']}@{item['version']}"))

    # The WhatsApp certification image resolves an exact cross-platform wheel
    # set. Record transitive libraries as shipped components and bind their
    # license expressions to the central dependency-license registry.
    whatsapp_lock_path = root / 'packaging' / 'whatsapp_linux_cert' / 'lock.json'
    if whatsapp_lock_path.exists():
        whatsapp_lock = read_json(whatsapp_lock_path)
        existing_python = {
            (component['name'].casefold(), component['version']): component
            for component in components
            if str(component.get('purl', '')).startswith('pkg:pypi/')
        }
        for name, version in sorted(whatsapp_lock['dependency_versions'].items()):
            locked = python_license_lock.get(f'{name}=={version}', {})
            image_license = whatsapp_lock['dependency_licenses'].get(name, {})
            expression = locked.get('license_expression')
            if not expression or expression != image_license.get('license_expression'):
                raise SystemExit(f'WhatsApp Linux dependency license is missing or inconsistent: {name}=={version}')
            properties = {
                'a1:distribution_state': 'hash_locked_container_dependency',
                'a1:license_files': ','.join(image_license.get('license_files', [])),
                'a1:required_by': 'a1_whatsapp_bridge_linux_cert',
            }
            key = (name.casefold(), version)
            if key in existing_python:
                existing_python[key]['properties'].extend(
                    {'name': property_name, 'value': value}
                    for property_name, value in sorted(properties.items())
                )
                continue
            component = comp(
                name,
                version,
                'library',
                expression,
                whatsapp_lock_path.relative_to(root).as_posix(),
                f'pkg:pypi/{name}@{version}',
                properties,
            )
            components.append(component)
            existing_python[key] = component

    # The optional local Armenian TTS evaluator is independently hash locked.
    # It remains disabled in production, but any distributed image still owes
    # complete dependency and GPL corresponding-source inventory.
    voice_tts_requirements = root / 'services' / 'a1_tts' / 'requirements.lock'
    if voice_tts_requirements.exists():
        existing_python = {
            (component['name'].casefold(), component['version']): component
            for component in components
            if str(component.get('purl', '')).startswith('pkg:pypi/')
        }
        for line in voice_tts_requirements.read_text(encoding='utf-8').splitlines():
            if not line or line[0].isspace() or line.startswith('#') or '==' not in line:
                continue
            requirement = line.split(' \\', 1)[0]
            name, version = requirement.split('==', 1)
            locked = python_license_lock.get(f'{name}=={version}', {})
            expression = locked.get('license_expression')
            if not expression:
                raise SystemExit(f'Voice TTS dependency license is missing: {name}=={version}')
            properties = {
                'a1:distribution_state': 'hash_locked_optional_evaluation_dependency',
                'a1:required_by': 'a1_voice_tts_local_evaluator',
            }
            key = (name.casefold(), version)
            if key in existing_python:
                existing_python[key]['properties'].extend(
                    {'name': property_name, 'value': value}
                    for property_name, value in sorted(properties.items())
                )
                continue
            component = comp(
                name,
                version,
                'library',
                expression,
                voice_tts_requirements.relative_to(root).as_posix(),
                f'pkg:pypi/{name}@{version}',
                properties,
            )
            components.append(component)
            existing_python[key] = component

    # MCP Node packages
    for pkg in sorted((root / 'mcp').glob('*/package.json')):
        data = read_json(pkg)
        lock_path = pkg.with_name('package-lock.json')
        lock_packages = read_json(lock_path).get('packages', {}) if lock_path.exists() else {}
        components.append(comp(data.get('name', pkg.parent.name), data.get('version', 'NOASSERTION'), 'application', data.get('license', 'NOASSERTION'), pkg.relative_to(root).as_posix()))
        for section in ('dependencies', 'devDependencies'):
            for name, version in sorted((data.get(section) or {}).items()):
                dependency_license = lock_packages.get(f'node_modules/{name}', {}).get('license', 'NOASSERTION')
                components.append(comp(name, str(version), 'library', dependency_license, pkg.relative_to(root).as_posix(), f"pkg:npm/{name}@{version}"))

    # Exact OCA modules are installed dependencies, not merely candidates.
    for pin in load_pins(root / 'addons_oca' / 'pins.yml'):
        components.append(
            comp(
                f"OCA: {pin['module']}",
                pin['manifest_version'],
                'library',
                pin['license'],
                'addons_oca/pins.yml',
                f"pkg:github/{pin['repo']}@{pin['commit']}#{pin['module']}",
                {
                    'a1:capability_pack': pin['pack'],
                    'a1:content_sha256': pin['content_sha256'],
                    'a1:corresponding_source_required': str(
                        pin['corresponding_source_required']
                    ).lower(),
                    'a1:distribution_tier': pin['distribution_tier'],
                    'a1:maturity': pin['maturity'],
                    'a1:oca_commit': pin['commit'],
                    'a1:oca_module_path': f"addons_oca/{pin['module']}",
                    'a1:oca_repository': pin['repo'],
                    'a1:oca_tree_sha': pin['tree_sha'],
                },
            )
        )

    for dependency in load_runtime_dependencies(root / 'addons_oca' / 'pins.yml'):
        components.append(
            comp(
                dependency['name'],
                dependency['version'],
                'library',
                dependency['license'],
                dependency['wheel'],
                f"pkg:pypi/{dependency['name']}@{dependency['version']}",
                {
                    'a1:distribution_mode': dependency['distribution_mode'],
                    'a1:license_file': dependency['license_file'],
                    'a1:required_by': ','.join(sorted(dependency['required_by'])),
                    'a1:source_archive': dependency['source_archive'],
                    'a1:source_archive_sha256': dependency['source_archive_sha256'],
                    'a1:wheel_sha256': dependency['wheel_sha256'],
                },
            )
        )

    odoo_source_lock_path = root / 'vendor/source/odoo-community-19-source.lock.json'
    if odoo_source_lock_path.exists():
        odoo_source_lock = read_json(odoo_source_lock_path)
        odoo = odoo_source_lock['odoo']
        source = odoo_source_lock['corresponding_source']
        binary = odoo_source_lock['binary_package']
        runtime = odoo_source_lock['runtime_image']
        components.append(
            comp(
                'Odoo Community',
                odoo['package_version'],
                'framework',
                odoo['license'],
                odoo_source_lock_path.relative_to(root).as_posix(),
                f"pkg:github/odoo/odoo@{odoo['source_commit']}",
                {
                    'a1:binary_package_sha256': binary['sha256'],
                    'a1:corresponding_source_path': source['path'],
                    'a1:corresponding_source_sha256': source['sha256'],
                    'a1:runtime_image_digest': runtime['index_digest'],
                    'a1:source_commit': odoo['source_commit'],
                    'a1:source_repository': odoo['source_repository'],
                },
            )
        )

    password_lock_path = (
        root
        / 'addons_a1'
        / 'a1_security_lockdown'
        / 'data'
        / 'password_blocklist.lock.json'
    )
    if password_lock_path.exists():
        password_lock = read_json(password_lock_path)
        components.append(
            comp(
                'A1 password blocklist: SecLists 10k',
                password_lock['commit'],
                'file',
                password_lock['license'],
                password_lock_path.relative_to(root).as_posix(),
                extra_properties={
                    'a1:content_sha256': password_lock['sha256'],
                    'a1:license_file': (
                        'addons_a1/a1_security_lockdown/data/'
                        + password_lock['license_file']
                    ),
                    'a1:license_sha256': password_lock['license_sha256'],
                    'a1:rows': str(password_lock['lines']),
                    'a1:source_commit': password_lock['commit'],
                    'a1:source_repository': password_lock['repository'],
                },
            )
        )

    # Voice artifacts are exact release inputs but are intentionally not stored
    # in Git. A distribution builder replaces the state after bundling and
    # verifying the binary/model payload plus upstream license texts.
    voice_lock_path = root / 'packaging' / 'voice_stt_linux' / 'lock.json'
    if voice_lock_path.exists():
        voice_lock = read_json(voice_lock_path)
        runtime = voice_lock['runtime_engine']
        runtime_source = runtime['source']
        components.append(
            comp(
                'whisper.cpp runtime',
                runtime['version'],
                'library',
                runtime['license'],
                'packaging/voice_stt_linux/lock.json',
                f"pkg:github/{runtime_source['repository']}@{runtime_source['commit']}",
                {
                    'a1:archive_sha256': runtime_source['archive_sha256'],
                    'a1:distribution_state': 'external_locked_not_bundled',
                    'a1:runtime_commit': runtime_source['commit'],
                },
            )
        )
        for profile in voice_lock['model_profiles']:
            source = profile['source']
            components.append(
                comp(
                    f"A1 Voice STT: {profile['role']}",
                    source['snapshot_sha'],
                    'library',
                    profile['license'],
                    'packaging/voice_stt_linux/lock.json',
                    extra_properties={
                        'a1:distribution_state': 'external_locked_not_bundled',
                        'a1:model_repository': source['repository'],
                        'a1:model_role': profile['role'],
                        'a1:runtime_sha256': profile['runtime_sha256'],
                        'a1:runtime_size': str(profile['runtime_size']),
                    },
                )
            )

    voice_tts_selection_path = root / 'packaging' / 'voice_tts_linux' / 'selection.json'
    if voice_tts_selection_path.exists():
        voice_tts_selection = read_json(voice_tts_selection_path)
        for candidate in voice_tts_selection['candidates']:
            repository = candidate.get('repository')
            snapshot = candidate.get('snapshot_sha')
            if not repository or not snapshot:
                continue
            properties = {
                'a1:distribution_state': 'external_locked_evaluation_only',
                'a1:model_repository': repository,
                'a1:production_eligible': str(candidate['production_eligible']).lower(),
                'a1:provider_kind': candidate['provider_kind'],
            }
            if candidate.get('artifacts'):
                properties['a1:model_sha256'] = candidate['artifacts']['model_sha256']
                properties['a1:config_sha256'] = candidate['artifacts']['config_sha256']
            components.append(
                comp(
                    f"A1 Voice TTS candidate: {candidate['candidate_id']}",
                    snapshot,
                    'library',
                    candidate['license'],
                    voice_tts_selection_path.relative_to(root).as_posix(),
                    extra_properties=properties,
                )
            )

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
            'timestamp': release_datetime(root).isoformat().replace('+00:00', 'Z'),
            'component': {
                'type': 'application',
                'name': 'A1 Suite, built on Odoo Community 19',
                'version': args.version,
            },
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

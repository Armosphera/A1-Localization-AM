#!/usr/bin/env python3
from __future__ import annotations
import argparse, ast, json
from pathlib import Path


def read_manifest(path: Path):
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
        return ast.literal_eval(tree.body[0].value)
    except Exception as e:
        raise SystemExit(f'Cannot parse {path}: {e}')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--policy', default='data/governance/license_policy.json')
    ap.add_argument('--strict', action='store_true')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    policy = json.loads((root / args.policy).read_text(encoding='utf-8'))
    allowed = set(policy['allowed_without_extra_review'])
    review = set(policy['requires_legal_review'])
    blocked_terms = [x.lower() for x in policy['blocked_for_repository_commit']]
    errors = []
    warnings = []

    for mf in sorted((root / 'addons_a1').glob('*/__manifest__.py')):
        data = read_manifest(mf)
        lic = data.get('license') or 'NOASSERTION'
        if lic not in allowed:
            errors.append(f'{mf.relative_to(root)} has non-approved license {lic}')

    for path in sorted(root.rglob('*')):
        if path.is_dir() or any(part in {'.git','__pycache__','node_modules','.pytest_cache'} for part in path.relative_to(root).parts):
            continue
        rel = path.relative_to(root).as_posix().lower()
        if rel.endswith(('.zip','.pyc','.png','.jpg','.jpeg','.gif','.pdf')):
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='ignore').lower()
        except Exception:
            continue
        if 'odoo enterprise' in text and 'source code' in text and 'not allowed' not in text and 'do not' not in text:
            warnings.append(f'{path.relative_to(root)} mentions Odoo Enterprise source code; review context')
        for term in blocked_terms:
            if term in {'odoo enterprise source code'}:
                continue

    if args.strict:
        # Strict mode flags any Node dependency still using latest.
        for pkg in sorted((root / 'mcp').glob('*/package.json')):
            data = json.loads(pkg.read_text(encoding='utf-8'))
            for section in ['dependencies','devDependencies']:
                for name, version in (data.get(section) or {}).items():
                    if str(version).strip().lower() in {'latest','*','x'}:
                        errors.append(f'{pkg.relative_to(root)} uses floating version {name}={version}')
    else:
        for pkg in sorted((root / 'mcp').glob('*/package.json')):
            data = json.loads(pkg.read_text(encoding='utf-8'))
            for section in ['dependencies','devDependencies']:
                for name, version in (data.get(section) or {}).items():
                    if str(version).strip().lower() in {'latest','*','x'}:
                        warnings.append(f'prototype exception: {pkg.relative_to(root)} uses floating version {name}={version}')

    for w in warnings:
        print(f'WARN: {w}')
    if errors:
        for e in errors:
            print(f'ERROR: {e}')
        return 1
    print('License policy OK')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

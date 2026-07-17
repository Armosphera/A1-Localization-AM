#!/usr/bin/env python3
"""Build a deterministic local A1 Suite source ZIP.

The release artifact zips the repository under a caller-selected canonical
directory regardless of where the working tree lives on disk. The stock macOS / Info-ZIP
``zip`` binary (3.0) does not support ``--transform``, so this script
walks the tree and emits the archive with the rewritten entry names.

The script is idempotent: re-running overwrites the destination zip
cleanly. It also avoids packing build / VCS / local-private noise that
should not land in the release artifact.
"""
from __future__ import annotations

import argparse
import stat
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from release_files import iter_release_files
from release_files import should_exclude as _should_exclude
from release_time import release_epoch


def should_exclude(rel: Path) -> bool:
    """Compatibility wrapper for callers of the legacy ZIP builder."""
    return _should_exclude(rel)

# Default source/destination match the original ``make package`` layout:
# zip lives one directory up from the repo root, and the top-level entry
# uses an approved A1 Suite identity regardless of the on-disk directory name.
DEFAULT_SRC_BASENAME = 'Odoo Arm'
DEFAULT_TOP_ENTRY = 'a1-suite-source'
DEFAULT_OUT = Path('..') / 'a1-suite-source-local.zip'


def iter_files(root: Path):
    yield from iter_release_files(root)


def zip_info(name: str, epoch: int, mode: int) -> zipfile.ZipInfo:
    # ZIP cannot represent timestamps before 1980-01-01.
    safe_epoch = max(epoch, 315532800)
    timestamp = datetime.fromtimestamp(safe_epoch, tz=timezone.utc)
    info = zipfile.ZipInfo(name, timestamp.timetuple()[:6])
    info.create_system = 3
    info.external_attr = mode << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def build_zip(src_root: Path, top_entry: str, out_path: Path, epoch: int | None = None) -> tuple[int, int]:
    """Write ``out_path`` zipping ``src_root`` under ``top_entry/``.

    Returns ``(file_count, total_bytes)``.
    """
    if out_path.exists():
        out_path.unlink()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    file_count = 0
    total_bytes = 0
    build_epoch = release_epoch(src_root) if epoch is None else epoch
    with zipfile.ZipFile(out_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        # Explicit top-level directory entry so ``unzip`` recreates the
        # canonical layout even when the archive is otherwise empty.
        directory_mode = stat.S_IFDIR | 0o755
        zf.writestr(zip_info(f'{top_entry}/', build_epoch, directory_mode), b'')
        for src_path, rel in iter_files(src_root):
            arcname = f'{top_entry}/{rel.as_posix()}'
            permissions = src_path.stat().st_mode & 0o777
            file_mode = stat.S_IFREG | permissions
            zf.writestr(zip_info(arcname, build_epoch, file_mode), src_path.read_bytes())
            file_count += 1
            total_bytes += src_path.stat().st_size
    return file_count, total_bytes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--src',
        default=DEFAULT_SRC_BASENAME,
        help='Source directory basename (sibling of the zip output). Default: %(default)s',
    )
    parser.add_argument(
        '--top-entry',
        default=DEFAULT_TOP_ENTRY,
        help='Canonical top-level entry name inside the zip. Default: %(default)s',
    )
    parser.add_argument(
        '--out',
        type=Path,
        default=DEFAULT_OUT,
        help='Output zip path. Default: ../a1-suite-source-local.zip',
    )
    parser.add_argument(
        '--quiet',
        action='store_true',
        help='Suppress the one-line summary printed on success.',
    )
    args = parser.parse_args()

    here = Path(__file__).resolve().parent
    repo_root = here.parent
    src_root = (repo_root.parent / args.src).resolve()
    out_path = args.out.resolve()

    if not src_root.is_dir():
        print(f'error: source directory not found: {src_root}', file=sys.stderr)
        return 2

    file_count, total_bytes = build_zip(src_root, args.top_entry, out_path)
    if not args.quiet:
        print(
            f'wrote {out_path} ({file_count} files, {total_bytes} bytes '
            f'uncompressed, top entry={args.top_entry}/)'
        )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

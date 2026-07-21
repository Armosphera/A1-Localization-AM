#!/usr/bin/env python3
"""G1/G2 helper — fill the RC1 runtime-evidence intake template from a runtime evidence dir.

Why this script exists
======================
GAP G1 ("re-run Docker Odoo runtime UAT on a Docker-enabled machine") and
GAP G2 ("fill in the runtime evidence intake template placeholders") are
operator actions — they require a real Docker daemon and a real Odoo run.
The coder/agent cannot perform those hands. What the coder CAN do is
provide a deterministic, idempotent script that an operator runs after
``make odoo-runtime-uat`` to:

1. Locate the most recent run dir under ``data/evidence/runtime/``.
2. Compute the SHA-256 of the release artifact (the ``<archive-sha256>``).
3. Stamp the run timestamp (the ``<YYYY-MM-DDTHH:MM:SSZ>``).
4. Replace the placeholders in
   ``data/release/rc1_runtime_evidence_intake_template.json`` with the
   values from the run.
5. Flip ``result`` from ``"pending"`` to the actual outcome the operator
   passes in (``pass`` / ``conditional`` / ``fail``) — or leave it
   ``pending`` if the operator wants a separate review step.

The filled template is written alongside the original as
``rc1_runtime_evidence_intake_<run-dir>.json`` so the original template
is never mutated. The original template stays as a clean reference.

Usage
=====

::

    # after `make odoo-runtime-uat` produces data/evidence/runtime/<run>/
    python3 scripts/operator/fill_runtime_evidence_intake.py \\
        --run-dir data/evidence/runtime/20260710_a1_armenian_translation_baseline \\
        --operator "Sam Stepanyan" \\
        --result pass

    # or, to use the most recent run automatically:
    python3 scripts/operator/fill_runtime_evidence_intake.py \\
        --latest --operator "Sam Stepanyan" --result pass
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

TEMPLATE_PATH = Path("data/release/rc1_runtime_evidence_intake_template.json")
RESULTS_DIR = Path("data/evidence/runtime")
ARCHIVE_CANDIDATES = [
    "a1-suite-by-odoo-local.zip",
    "a1-suite-by-odoo-v1.0-rc1.zip",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_archive(root: Path) -> Path | None:
    for cand in ARCHIVE_CANDIDATES:
        p = root / cand
        if p.exists():
            return p
    return None


def pick_latest_run(root: Path) -> Path:
    results_dir = root / RESULTS_DIR
    if not results_dir.exists():
        raise FileNotFoundError(f"no evidence dir at {results_dir}")
    runs = sorted(
        (p for p in results_dir.iterdir() if p.is_dir()),
        # By run-dir name, not mtime: names are timestamp-prefixed, so they
        # order runs chronologically even on a fresh clone where checkout
        # rewrote every mtime.
        key=lambda p: p.name,
        reverse=True,
    )
    if not runs:
        raise FileNotFoundError(f"no run subdirs under {results_dir}")
    return runs[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="repo root (default: .)")
    parser.add_argument(
        "--run-dir",
        help="runtime UAT run dir under data/evidence/runtime/ (default: --latest)",
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="use the most recently modified run dir under data/evidence/runtime/",
    )
    parser.add_argument("--operator", required=True, help="operator name to stamp into intake")
    parser.add_argument(
        "--result",
        choices=["pending", "pass", "conditional", "fail"],
        default="pending",
        help="fill result field (default: pending — keep open for review)",
    )
    parser.add_argument(
        "--out",
        help="output path (default: data/release/rc1_runtime_evidence_intake_<run>.json)",
    )
    parser.add_argument(
        "--archive",
        help="release archive to checksum (absolute or relative to --root; otherwise auto-detected)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    template_path = root / TEMPLATE_PATH
    if not template_path.exists():
        print(f"missing template: {template_path}", file=sys.stderr)
        return 2

    if args.run_dir:
        run_dir = (root / args.run_dir).resolve()
    elif args.latest:
        run_dir = pick_latest_run(root)
    else:
        print("must supply --run-dir or --latest", file=sys.stderr)
        return 2
    if not run_dir.is_dir():
        print(f"run dir not found: {run_dir}", file=sys.stderr)
        return 2

    manifest = run_dir / "runtime_evidence_manifest.json"
    if not manifest.exists():
        print(
            f"run dir {run_dir} has no runtime_evidence_manifest.json — "
            "re-run `make odoo-runtime-uat` first",
            file=sys.stderr,
        )
        return 2

    requested_archive = Path(args.archive) if args.archive else None
    archive = (
        requested_archive.resolve()
        if requested_archive and requested_archive.is_absolute()
        else (root / requested_archive).resolve()
        if requested_archive
        else find_archive(root)
    )
    if requested_archive and (archive is None or not archive.is_file()):
        print(f"release archive not found: {archive}", file=sys.stderr)
        return 2
    if archive is None:
        print(
            f"warning: no local archive found in {root} "
            f"(looked for {', '.join(ARCHIVE_CANDIDATES)}) — "
            "operator must supply <archive-sha256> manually",
            file=sys.stderr,
        )
        archive_sha = "<archive-sha256>"
    else:
        archive_sha = sha256(archive)
        print(f"archive {archive.name} sha256={archive_sha}")

    # Use the generated manifest timestamp. Directory mtime does not change
    # when an existing run is regenerated in place.
    run_ts = datetime.fromtimestamp(
        manifest.stat().st_mtime, tz=timezone.utc
    ).replace(microsecond=0)
    run_ts_str = run_ts.isoformat().replace("+00:00", "Z")

    template = json.loads(template_path.read_text(encoding="utf-8"))
    template["operator"] = args.operator
    template["run_timestamp_utc"] = run_ts_str
    template["inputs"]["zip_sha256"] = archive_sha
    template["result"] = args.result

    out_path = (
        Path(args.out).resolve()
        if args.out
        else (template_path.parent / f"rc1_runtime_evidence_intake_{run_dir.name}.json").resolve()
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_path}")
    print(f"  operator          = {args.operator}")
    print(f"  run_timestamp_utc = {run_ts_str}")
    print(f"  result            = {args.result}")
    print(f"  zip_sha256        = {archive_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

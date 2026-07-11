#!/usr/bin/env bash
# G1 helper — re-run the Odoo runtime UAT and produce a run dir ready for the intake template fill.
#
# Why this script exists
# ======================
# GAP G1 ("re-run Docker Odoo runtime UAT on a Docker-enabled machine and
# attach the result") is an operator action: it requires a Docker daemon,
# outbound network for odoo:19 and postgres:15 images, and a clean A1
# source tree. The coder/agent cannot perform those hands. What the
# coder CAN do is produce a one-shot bash wrapper that:
#
#  1. Checks Docker is available.
#  2. Runs the Docker runtime harness with an exact timestamped evidence dir.
#  3. Validates the resulting evidence manifest via
#     `scripts/validate_runtime_evidence.py`.
#  4. Invokes `scripts/operator/fill_runtime_evidence_intake.py` to stamp
#     the operator name and the archive SHA-256 into a filled intake
#     template (the artifact the operator attaches to GATE-004).
#
# The script exits non-zero on any failure so CI can use it as a
# post-deploy check. Operators on dev/UAT hosts run it as a single
# command:
#
#     OPERATOR="Sam Stepanyan" bash scripts/operator/run_odoo_runtime_uat_evidence_intake.sh
#
# Environment variables
# ---------------------
# OPERATOR       required — operator name to stamp into the intake template
# RESULT         pass|conditional|fail|pending (default: pending)
# KEEP_VOLUMES   if non-empty, do not `docker compose down -v` after the run
# ROOT           repo root (default: parent of this script's directory)

set -euo pipefail

ROOT="${ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}"
OPERATOR="${OPERATOR:-}"
RESULT="${RESULT:-pending}"
KEEP_VOLUMES="${KEEP_VOLUMES:-}"

cd "$ROOT"

if [[ -z "$OPERATOR" ]]; then
  echo "ERROR: set OPERATOR=<your name> before running this script" >&2
  exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker is not on PATH. GAP G1 is BLOCKED on: Docker-enabled dev/UAT host." >&2
  exit 2
fi

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: docker daemon is not reachable. GAP G1 is BLOCKED on: running Docker daemon." >&2
  exit 2
fi

RUN_DIR="data/evidence/runtime/$(date -u +%Y%m%d_%H%M%S)_a1_runtime_uat"
echo ">> running odoo runtime UAT into $RUN_DIR"
UAT_ARGS=(
  python3 scripts/run_odoo_runtime_uat.py
  --mode docker
  --evidence-dir "$RUN_DIR"
)
if [[ -n "$KEEP_VOLUMES" ]]; then
  UAT_ARGS+=(--keep-docker-volumes)
fi
"${UAT_ARGS[@]}"

echo
echo ">> validating the runtime evidence manifest"
LATEST_MANIFEST="$RUN_DIR/runtime_evidence_manifest.json"
if [[ ! -f "$LATEST_MANIFEST" ]]; then
  echo "ERROR: no runtime_evidence_manifest.json produced at $LATEST_MANIFEST" >&2
  exit 3
fi
python3 scripts/validate_runtime_evidence.py "$LATEST_MANIFEST"

echo
echo ">> stamping the intake template"
LATEST_RUN_DIR="$(dirname "$LATEST_MANIFEST")"
python3 scripts/operator/fill_runtime_evidence_intake.py \
    --root "$ROOT" \
    --run-dir "$LATEST_RUN_DIR" \
    --operator "$OPERATOR" \
    --result "$RESULT"

echo
echo "GAP G1 SCRIPT-READY: artifacts produced"
echo "  run dir       : $LATEST_RUN_DIR"
echo "  intake file   : data/release/rc1_runtime_evidence_intake_$(basename "$LATEST_RUN_DIR").json"
echo
echo "operator must now:"
echo "  1. review $LATEST_RUN_DIR/runtime_evidence_manifest.json"
echo "  2. attach the three artifacts to docs/release_gate_report_rc1.md GATE-004"
echo "  3. flip the GATE-004 reviewer decision to pass/conditional/fail"

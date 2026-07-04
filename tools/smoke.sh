#!/usr/bin/env bash
# Smoke test runner for the Odoo Arm project.
#
# Companion to tools/ci.sh. ci.sh runs the full pipeline (upgrade,
# per-module tests, integration tests, full smoke). smoke.sh runs
# just the final smoke step — useful when the operator has already
# upgraded and just wants to verify everything is still green.
#
# Usage:
#   tools/smoke.sh                   # full cross-module smoke
#   tools/smoke.sh --module X        # only one module
#   tools/smoke.sh --quick           # upgrade + 1 module only (faster)

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Parse arguments
QUICK=0
ONLY_MODULE=""
while [ $# -gt 0 ]; do
    case "$1" in
        --quick)     QUICK=1; shift ;;
        --module)    ONLY_MODULE="$2"; shift 2 ;;
        *)           echo "Unknown arg: $1" >&2; exit 1 ;;
    esac
done

MODULES=(l10n_am l10n_am_external_finance l10n_am_ai l10n_am_bank_import \
         l10n_am_tax l10n_am_einvoice l10n_am_release l10n_am_demo l10n_am_oc)

if [ -n "$ONLY_MODULE" ]; then
    TARGETS="$ONLY_MODULE"
elif [ "$QUICK" = "1" ]; then
    TARGETS="l10n_am"
else
    TARGETS="${MODULES[*]}"
fi

TARGETS_CSV=$(echo "$TARGETS" | tr ' ' ',')

echo "=== smoke: $TARGETS_CSV ==="
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -u "$TARGETS_CSV" --test-enable --stop-after-init --no-http 2>&1 | tail -10

echo ""
echo "=== DONE ==="
echo "If no failures above, smoke is green."
echo "For per-module diagnostics: tools/ci.sh --module <name>"

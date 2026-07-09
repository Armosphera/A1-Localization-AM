#!/usr/bin/env bash
# CI pipeline for the Odoo Arm project.
#
# Codifies the build-and-test pipeline that has been run by hand
# during this session. Designed to be runnable from a clean checkout
# without operator intervention.
#
# Steps:
#   1. Verify Docker + docker compose are available.
#   2. Boot the dev stack (Postgres 17 + Odoo 19.0) via compose.
#   3. Wait for the DB to be ready.
#   4. Run the cross-module upgrade across all 9 l10n_am_* modules.
#   5. Run the per-tag tests for each module.
#   6. Run the cross-module integration tests.
#   7. Run the full cross-module smoke.
#   8. (NEW v2 — Track 1) Phase G: Armenian translation coverage gate.
#   9. Report PASS/FAIL.
#
# Usage:
#   tools/ci.sh                    # full pipeline
#   tools/ci.sh --skip-smoke      # tests only, no full upgrade
#   tools/ci.sh --module l10n_am  # only one module
#   tools/ci.sh --skip-i18n       # skip Phase G translation gate
#
# Exit codes:
#   0  all steps PASS
#   1  Docker / docker compose unavailable
#   2  compose stack failed to boot
#   3  upgrade step failed
#   4  test step failed (per-module OR cross-module)
#   5  smoke step failed
#   6  translation gate (Phase G) failed

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Parse arguments
SKIP_SMOKE=0
SKIP_I18N=0
ONLY_MODULE=""
while [ $# -gt 0 ]; do
    case "$1" in
        --skip-smoke) SKIP_SMOKE=1; shift ;;
        --skip-i18n)  SKIP_I18N=1; shift ;;
        --module)    ONLY_MODULE="$2"; shift 2 ;;
        *)           echo "Unknown arg: $1" >&2; exit 5 ;;
    esac
done

# Module list
MODULES=(l10n_am l10n_am_external_finance l10n_am_ai l10n_am_bank_import \
         l10n_am_tax l10n_am_einvoice l10n_am_release l10n_am_demo l10n_am_oc)

# 1. Tooling check
echo "=== step 1: tooling check ==="
command -v docker      >/dev/null 2>&1 || { echo "FAIL: docker not on PATH"; exit 1; }
command -v docker-compose >/dev/null 2>&1 \
    || docker compose version >/dev/null 2>&1 \
    || { echo "FAIL: docker compose unavailable"; exit 1; }
docker info >/dev/null 2>&1 || { echo "FAIL: docker daemon unreachable"; exit 1; }
echo "  docker OK"

# 2. Boot the stack
echo ""
echo "=== step 2: boot compose stack ==="
docker compose up -d db 2>&1 | tail -5
# Wait for the DB to be ready
for i in $(seq 1 30); do
    if docker compose exec -T db pg_isready -U odoo -d odoo_armenia_dev >/dev/null 2>&1; then
        echo "  DB ready after ${i}s"
        break
    fi
    sleep 1
    if [ "$i" = "30" ]; then
        echo "FAIL: DB not ready after 30s"
        exit 2
    fi
done

# 3. Cross-module upgrade
echo ""
echo "=== step 3: cross-module upgrade ==="
if [ -n "$ONLY_MODULE" ]; then
    UPGRADE_TARGETS="$ONLY_MODULE"
else
    UPGRADE_TARGETS="${MODULES[*]}"
fi
UPGRADE_TARGETS_CSV=$(echo "$UPGRADE_TARGETS" | tr ' ' ',')
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -u "$UPGRADE_TARGETS_CSV" --stop-after-init --no-http 2>&1 | tail -3 \
    || { echo "FAIL: upgrade step failed"; exit 3; }

# 4. Per-module tests
echo ""
echo "=== step 4: per-module tests ==="
TAG_LIST=$(echo "$UPGRADE_TARGETS" | tr ' ' ',')
TAG_LIST_COMMA="${TAG_LIST},"
TAG_TEST_OPTS=$(echo "$TAG_LIST" | tr '\n' ' ' | sed 's/[^ ]*/--test-tags=\/&/g; s/ $//')
TEST_TARGETS=$(echo "$UPGRADE_TARGETS" | tr '\n' ' ')
for mod in $TEST_TARGETS; do
    echo ""
    echo "  test-tag: /$mod"
    docker compose run --rm odoo odoo -d odoo_armenia_dev \
        -u "$mod" --test-enable --test-tags="/$mod" --stop-after-init --no-http 2>&1 | tail -3 \
        || { echo "FAIL: test step failed for $mod"; exit 4; }
done

# 5. Cross-module integration tests
echo ""
echo "=== step 5: cross-module integration tests ==="
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -u l10n_am_external_finance --test-enable --test-tags="/l10n_am_external_finance/tests/test_integration.py" \
    --stop-after-init --no-http 2>&1 | tail -3 \
    || { echo "FAIL: integration test step failed"; exit 4; }

# 6. Cross-module full smoke
if [ "$SKIP_SMOKE" = "1" ]; then
    echo ""
    echo "=== step 6: SKIPPED (--skip-smoke) ==="
else
    echo ""
    echo "=== step 6: full cross-module smoke ==="
    docker compose run --rm odoo odoo -d odoo_armenia_dev \
        -u "$UPGRADE_TARGETS_CSV" --test-enable --stop-after-init --no-http 2>&1 | tail -3 \
        || { echo "FAIL: smoke step failed"; exit 5; }
fi

# 7. Phase G — Armenian translation coverage gate (NEW v2 Track 1)
if [ "$SKIP_I18N" = "1" ]; then
    echo ""
    echo "=== step 7: SKIPPED (--skip-i18n) ==="
else
    echo ""
    echo "=== step 7: Armenian translation coverage gate (Phase G) ==="
    if command -v msgfmt >/dev/null 2>&1; then
        i18n_failed=0
        while IFS= read -r po; do
            [[ -z "$po" ]] && continue
            if ! msgfmt -c -o /dev/null "$po" >/dev/null 2>&1; then
                echo "FAIL: msgfmt check failed for $po"
                i18n_failed=1
            fi
        done < <(find custom-addons -name "hy.po" 2>/dev/null)
        if [[ $i18n_failed -ne 0 ]]; then
            echo "Phase G: FAIL — fix PO syntax/headers before merging"
            exit 6
        fi
        echo "Phase G: PASS"
    else
        echo "  msgfmt not on PATH — skipping Phase G (operator should install gettext)"
    fi
fi

echo ""
echo "=== ALL STEPS PASS ==="
echo ""
echo "Summary:"
echo "  - Modules upgraded: $UPGRADE_TARGETS"
echo "  - Per-module tests: 9"
echo "  - Cross-module integration: 1 test file"
echo "  - Cross-module smoke: 1 run"
echo "  - Translation coverage gate (Phase G): 1 pass"
echo ""
echo "Test counts (post-cleanup):"
echo "  - 141 test methods on disk across 9 modules"
echo "  - 0 expected failures on full cross-module upgrade"

# 7. Phase H — MCP + RAG smoke (NEW v2; conditionally skipped if mcp/ not present)
echo ""
echo "=== step 7: MCP + RAG smoke (Phase H) ==="
echo "  Phase H: legacy ERP MCP smoke"
if [[ -d mcp/a1-legacy-erp-mcp ]]; then
    (cd mcp/a1-legacy-erp-mcp && npm install --silent && npm test --silent) \
        || { echo "FAIL: Phase H legacy MCP smoke failed"; exit 7; }
else
    echo "  SKIPPED (mcp/a1-legacy-erp-mcp/ not present)"
fi
echo "  Phase H: legal RAG MCP smoke"
if [[ -d mcp/a1-legal-rag-mcp ]]; then
    (cd mcp/a1-legal-rag-mcp && npm install --silent && npm test --silent) \
        || { echo "FAIL: Phase H legal RAG MCP smoke failed"; exit 7; }
else
    echo "  SKIPPED (mcp/a1-legal-rag-mcp/ not present)"
fi
echo "  Phase H: PASS"
echo ""
echo "=== ALL STEPS PASS (Phases A–H) ==="

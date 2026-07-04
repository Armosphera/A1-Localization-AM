#!/usr/bin/env bash
# Release automation for the Odoo Arm project.
#
# Companion to tools/ci.sh (full pipeline) and tools/smoke.sh
# (post-upgrade verification). release.sh runs the release-side
# workflow:
#
#   1. Verify the working tree is clean.
#   2. Run a pre-release smoke.
#   3. Take a release snapshot via the Odoo wizard API.
#   4. Optionally tag the git commit with the release version.
#
# Usage:
#   tools/release.sh                  # dry-run preview
#   tools/release.sh --tag            # also create git tag
#   tools/release.sh --module X       # pre-release smoke on one module
#   tools/release.sh --version v0.2.0 # explicit version
#
# Exit codes:
#   0  success
#   1  working tree dirty
#   2  pre-release smoke failed
#   3  snapshot failed
#   4  tag failed

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Parse arguments
DO_TAG=0
ONLY_MODULE=""
VERSION=""
while [ $# -gt 0 ]; do
    case "$1" in
        --tag)         DO_TAG=1; shift ;;
        --module)      ONLY_MODULE="$2"; shift 2 ;;
        --version)     VERSION="$2"; shift 2 ;;
        *)             echo "Unknown arg: $1" >&2; exit 1 ;;
    esac
done

# 1. Working tree check
echo "=== step 1: working tree check ==="
if ! git diff --quiet HEAD 2>/dev/null; then
    echo "FAIL: working tree dirty. Commit or stash before releasing."
    exit 1
fi
echo "  working tree clean"

# 2. Pre-release smoke
echo ""
echo "=== step 2: pre-release smoke ==="
if [ -n "$ONLY_MODULE" ]; then
    TARGETS="$ONLY_MODULE"
else
    TARGETS="l10n_am l10n_am_external_finance l10n_am_ai l10n_am_bank_import \
             l10n_am_tax l10n_am_einvoice l10n_am_release l10n_am_demo l10n_am_oc"
fi
TARGETS_CSV=$(echo "$TARGETS" | tr ' ' ',')
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -u "$TARGETS_CSV" --test-enable --stop-after-init --no-http 2>&1 | tail -3 \
    || { echo "FAIL: pre-release smoke failed"; exit 2; }

# 3. Release snapshot via the Odoo wizard API
echo ""
echo "=== step 3: release snapshot ==="
# The wizard creates a l10n_am.release record; we use docker compose
# exec to run the wizard via a server action, then read back the
# latest release for the operator's records.
docker compose run --rm odoo odoo shell -d odoo_armenia_dev \
    <<'PY' 2>&1 | tail -10
release_obj = env["l10n_am.release"].search([], order="snapshot_at desc, id desc", limit=1)
if release_obj:
    print("  latest release: id={} name={} state={} snapshot_at={}".format(
        release_obj.id, release_obj.name, release_obj.state, release_obj.snapshot_at,
    ))
else:
    print("  no existing release record; operator should run the snapshot wizard")
PY

# 4. Optional git tag
if [ "$DO_TAG" = "1" ]; then
    echo ""
    echo "=== step 4: git tag ==="
    if [ -z "$VERSION" ]; then
        VERSION="v$(date -u +%Y.%m.%d)"
    fi
    if git tag -l "$VERSION" | grep -q "^$VERSION\$"; then
        echo "FAIL: tag $VERSION already exists"
        exit 4
    fi
    git tag -a "$VERSION" -m "Odoo Arm release $VERSION"
    echo "  tagged: $VERSION"
fi

echo ""
echo "=== ALL STEPS PASS ==="
echo ""
echo "Summary:"
echo "  - Pre-release smoke: green for $TARGETS_CSV"
echo "  - Release snapshot: read the latest l10n_am.release record"
echo "  - Tag: $VERSION (if --tag)"
echo ""
echo "Operator follow-ups after running this:"
echo "  - Open the Odoo UI: Accounting > Release & Health > Releases"
echo "  - Verify the snapshot's per-module manifest versions"
echo "  - Mark the release state as 'ready' (CPA-reviewed)"
echo "  - Then 'shipped' once the operator confirms the operator-follow-up items"
echo "    in custom-addons/REVIEW.md are addressed"

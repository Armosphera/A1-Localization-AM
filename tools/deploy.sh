#!/usr/bin/env bash
# Build and deploy the Odoo Arm project on Docker Desktop.
#
# Steps:
#   1. Verify Docker is reachable.
#   2. Build the custom Odoo image (odoo-arm:dev) from ./Dockerfile.
#   3. Create local secrets (db password, admin password) if absent.
#   4. Write a self-signed TLS Caddyfile for local dev (if not present).
#   5. Bring up the production compose stack.
#   6. Wait for Odoo to be ready.
#   7. Print the URL + admin credentials.
#
# Usage:
#   tools/deploy.sh                    # full deployment
#   tools/deploy.sh --build-only        # build the image, do not run
#   tools/deploy.sh --down             # tear down (preserves data)
#   tools/deploy.sh --clean            # tear down AND delete volumes (DESTRUCTIVE)
#
# Exit codes:
#   0  success
#   1  Docker not reachable
#   2  build failed
#   3  secrets setup failed
#   4  deploy failed
#   5  teardown failed

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Parse arguments
ACTION="up"
for arg in "$@"; do
    case "$arg" in
        --build-only) ACTION="build-only" ;;
        --down)        ACTION="down" ;;
        --clean)       ACTION="clean" ;;
        --up)          ACTION="up" ;;
        *)             echo "Unknown arg: $arg" >&2; exit 1 ;;
    esac
done

COMPOSE_FILE="compose.prod.yaml"

# Step 1: Docker check
if ! command -v docker >/dev/null 2>&1; then
    echo "FAIL: docker not on PATH"
    exit 1
fi
if ! docker info >/dev/null 2>&1; then
    echo "FAIL: docker daemon unreachable. Is Docker Desktop running?"
    exit 1
fi
echo "=== docker OK ==="

# Handle teardown
if [ "$ACTION" = "down" ] || [ "$ACTION" = "clean" ]; then
    echo ""
    echo "=== tearing down production stack ==="
    docker compose -f "$COMPOSE_FILE" down 2>&1 | tail -5
    if [ "$ACTION" = "clean" ]; then
        echo ""
        echo "=== removing named volumes (DESTRUCTIVE) ==="
        docker volume rm odoo-prod-db-data odoo-prod-web-data odoo-prod-logs caddy_data caddy_config 2>&1
    fi
    echo "DONE"
    exit 0
fi

# Step 2: Build the custom image
echo ""
echo "=== building custom Odoo image (odoo-arm:dev) ==="
docker build -t odoo-arm:dev -f Dockerfile . 2>&1 | tail -5
if ! docker image inspect odoo-arm:dev >/dev/null 2>&1; then
    echo "FAIL: build did not produce odoo-arm:dev"
    exit 2
fi
echo "  image built: odoo-arm:dev"

if [ "$ACTION" = "build-only" ]; then
    echo "DONE (build-only)"
    exit 0
fi

# Step 3: Secrets
echo ""
echo "=== setting up secrets ==="
mkdir -p secrets
if [ ! -f secrets/db_password.txt ]; then
    DB_PASS=$(openssl rand -hex 16 2>/dev/null || head -c 32 /dev/urandom | base64)
    echo -n "$DB_PASS" > secrets/db_password.txt
    echo "  generated db_password.txt"
fi
if [ ! -f secrets/odoo_admin_password.txt ]; then
    ADMIN_PASS=$(openssl rand -hex 12 2>/dev/null || head -c 24 /dev/urandom | base64)
    echo -n "$ADMIN_PASS" > secrets/odoo_admin_password.txt
    echo "  generated odoo_admin_password.txt"
fi
chmod 600 secrets/*.txt

# Step 4: Caddyfile (self-signed dev cert)
mkdir -p tools/caddy
if [ ! -f tools/caddy/Caddyfile ]; then
    cat > tools/caddy/Caddyfile <<EOF
{
    auto_https off
}

:443 {
    reverse_proxy odoo:8069
}
EOF
    echo "  wrote tools/caddy/Caddyfile (auto_https off; self-signed dev cert or run behind your own TLS terminator)"
fi

# Step 5: Bring up the stack
echo ""
echo "=== bringing up production stack ==="
docker compose -f "$COMPOSE_FILE" up -d 2>&1 | tail -5

# Step 6: Wait for Odoo
echo ""
echo "=== waiting for Odoo ==="
for i in $(seq 1 60); do
    if curl -sf http://127.0.0.1:8069/web/database/selector >/dev/null 2>&1; then
        echo "  Odoo ready after ${i}s"
        break
    fi
    sleep 2
    if [ "$i" = "60" ]; then
        echo "FAIL: Odoo not ready after 120s"
        docker compose -f "$COMPOSE_FILE" logs --tail=30 odoo
        exit 4
    fi
done

# Step 7: Print credentials
echo ""
echo "=== deployment summary ==="
echo "  Odoo URL:        http://127.0.0.1:8069 (direct) or http://127.0.0.1:80 (via Caddy)"
echo "  Reverse proxy:   http://127.0.0.1:80 (HTTP) or https://127.0.0.1:443 (HTTPS via Caddy)"
echo "  DB password:     $(cat secrets/db_password.txt | head -c 8)..."
echo "  Admin password:  $(cat secrets/odoo_admin_password.txt | head -c 8)..."
echo ""
echo "Open http://127.0.0.1:8069 in your browser to access the database manager."
echo "Use the admin password above to create your first database (e.g. 'odoo_arm')."
echo "Once the DB exists, install the 9 l10n_am_* modules via Apps > Update Apps List."
echo ""
echo "For monitoring: 'docker compose -f compose.prod.yaml logs -f odoo'"
echo "For tear-down: 'tools/deploy.sh --down' (preserves data) or '--clean' (DESTRUCTIVE)"

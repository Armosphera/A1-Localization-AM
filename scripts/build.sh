#!/usr/bin/env bash
set -euo pipefail
echo "A1 Suite build skeleton"
echo "- Checking root files"
test -f README.md
test -f docker-compose.yml
test -f .env.example
echo "- Checking A1 addons"
test -d addons_a1/a1_armsoft_import
test -d addons_a1/a1_l10n_am_coa_reference
echo "Build skeleton OK"

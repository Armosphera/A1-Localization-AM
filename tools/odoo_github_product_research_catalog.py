#!/usr/bin/env python3
"""Generate the SamStep74/Armosphera product research catalog.

This catalog turns current GitHub product research into Odoo Armenia
localization fine-tuning recommendations. It is deliberately metadata-only:
it records source repositories, observed paths, and recommended Odoo follow-up
lanes without cloning code, copying licensed source, starting services, calling
AI models, connecting to taxservice.am, or changing Odoo records.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_github_product_research_catalog.v1"
OBSERVED_AT = "2026-07-04"
LIVE_DISCOVERY_RELATIVE_PATH = Path("docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.json")
LIVE_DISCOVERY_SCHEMA = "odoo_armenia_hayhashvapah_github_live_discovery.v1"

REPOSITORIES = [
    {
        "id": "samstep74_a1_localization_am",
        "owner": "SamStep74",
        "name": "A1-Localization-AM",
        "url": "https://github.com/SamStep74/A1-Localization-AM",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-22T06:59:16Z",
        "role": "canonical_public_armenia_fiscal_engine",
        "observed_paths": [
            "README.md",
            "INTEGRATION.md",
            "src/armeniaChartOfAccounts.data.js",
            "src/armeniaChartOfAccounts.js",
            "src/armeniaPayroll.js",
            "src/armeniaPhone.js",
            "src/armeniaRegions.js",
            "src/einvoice.js",
            "src/localization.js",
            "src/vatReturn.js",
            "test/armenia-chart-of-accounts.test.js",
            "test/einvoice-validate.test.js",
            "test/vat-return-reconciliation.test.js",
            "test/vat-return-validate.test.js",
        ],
    },
    {
        "id": "samstep74_a1_platform",
        "owner": "SamStep74",
        "name": "A1-Platform",
        "url": "https://github.com/SamStep74/A1-Platform",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-22T16:29:22Z",
        "role": "hayhashvapah_product_import_and_platform_reference",
        "observed_paths": [
            "src/product-importers/hayhashvapah.js",
            "packages/product-adapters/hayhashvapah.js",
            "migrations/hayhashvapah/001_hayhashvapah_jsonb_landing.sql",
            "docs/import-runbook.md",
            "docs/gateway-routing.md",
            "src/server.js",
        ],
    },
    {
        "id": "armosphere_a1_localization_am",
        "owner": "Armosphera",
        "name": "A1-Localization-AM",
        "url": "https://github.com/Armosphera/A1-Localization-AM",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-22T14:34:11Z",
        "role": "public_mirror_for_lineage_review",
        "observed_paths": [
            "src/armeniaChartOfAccounts.data.js",
            "src/einvoice.js",
            "src/vatReturn.js",
            "test/armenia-chart-of-accounts.test.js",
            "test/einvoice-validate.test.js",
            "test/vat-return-validate.test.js",
        ],
    },
    {
        "id": "armosphere_a1_validator",
        "owner": "Armosphera",
        "name": "A1-Validator",
        "url": "https://github.com/Armosphera/A1-Validator",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-23T11:10:48Z",
        "role": "validator_parity_source",
        "observed_paths": [
            "src/a1_validator/_vendored/chart_of_accounts_am.py",
            "src/a1_validator/_vendored/chart_of_accounts_am.json",
            "src/a1_validator/_vendored/einvoice_am.py",
            "src/a1_validator/_vendored/hhvh.py",
            "src/a1_validator/_vendored/payroll_am.py",
            "src/a1_validator/_vendored/phone_am.py",
            "src/a1_validator/_vendored/regions_am.py",
            "src/a1_validator/_vendored/vat_return.py",
            "tests/test_chart_of_accounts_am.py",
            "tests/test_einvoice_am.py",
            "tests/test_hhvh.py",
            "tests/test_payroll_am.py",
            "tests/test_phone_am.py",
            "tests/test_vat_return.py",
        ],
    },
    {
        "id": "armosphere_sboss_erpnext_am",
        "owner": "Armosphera",
        "name": "SBOSS-ERPNEXT-AM",
        "url": "https://github.com/Armosphera/SBOSS-ERPNEXT-AM",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-28T17:01:44Z",
        "role": "erpnext_reference_platform",
        "observed_paths": [
            "apps/frappe_armenia",
            "apps/frappe_uae",
            "apps/frappe_ai_local",
            "tools",
            "skills",
            "memory",
        ],
    },
    {
        "id": "armosphere_frappe_armenia",
        "owner": "Armosphera",
        "name": "frappe_armenia",
        "url": "https://github.com/Armosphera/frappe_armenia",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-24T12:03:21Z",
        "role": "separate_localization_app_pattern",
        "observed_paths": [
            "frappe_armenia/__init__.py",
            "frappe_armenia/hooks.py",
            "frappe_armenia/hooks.json",
            "pyproject.toml",
        ],
    },
    {
        "id": "armosphere_frappe_uae",
        "owner": "Armosphera",
        "name": "frappe_uae",
        "url": "https://github.com/Armosphera/frappe_uae",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-24T18:21:03Z",
        "role": "uae_localization_comparison_pattern",
        "observed_paths": [
            "frappe_uae/__init__.py",
            "frappe_uae/hooks.py",
            "frappe_uae/modules.txt",
            "frappe_uae/commands",
        ],
    },
    {
        "id": "armosphere_frappe_ai_local",
        "owner": "Armosphera",
        "name": "frappe_ai_local",
        "url": "https://github.com/Armosphera/frappe_ai_local",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-24T12:03:23Z",
        "role": "separate_ai_app_pattern",
        "observed_paths": [
            "frappe_ai_local/__init__.py",
            "frappe_ai_local/hooks.py",
            "pyproject.toml",
        ],
    },
    {
        "id": "samstep74_a1_ai_core",
        "owner": "SamStep74",
        "name": "A1-AI-Core",
        "url": "https://github.com/SamStep74/A1-AI-Core",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-22T16:15:23Z",
        "role": "ai_policy_and_product_research_pattern",
        "observed_paths": [
            "src/model-catalog.js",
            "src/model-policy.js",
            "src/product-research.js",
            "src/product-research-runner.js",
            "src/settings-store.js",
            "test/product-research.test.js",
            "test/model-policy.test.js",
        ],
    },
    {
        "id": "armosphere_a1_ai_core",
        "owner": "Armosphera",
        "name": "A1-AI-Core",
        "url": "https://github.com/Armosphera/A1-AI-Core",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-22T19:09:25Z",
        "role": "ai_core_mirror_and_eval_source",
        "observed_paths": [
            "src/model-catalog.js",
            "src/model-policy.js",
            "src/open-notebook.js",
            "evals/fallback-models-stability",
            "evals/safefetch-required",
            "test/product-research-runner.test.js",
        ],
    },
    {
        "id": "samstep74_a1_suite_local_ant",
        "owner": "SamStep74",
        "name": "A1-Suite-Local-ANT",
        "url": "https://github.com/SamStep74/A1-Suite-Local-ANT",
        "visibility": "public",
        "default_branch": "ant/main",
        "language": "JavaScript",
        "updated_at": "2026-06-23T11:13:45Z",
        "role": "full_product_surface_and_state_integration_reference",
        "observed_paths": [
            "server/accounting.js",
            "server/armeniaChartOfAccounts.js",
            "server/einvoice.js",
            "server/lawEmbedIngest.js",
            "server/lawIngest.js",
            "server/openingBalanceRules.js",
            "server/rag.js",
            "server/stateIntegrations/src.js",
            "test/accounting-statements.test.js",
            "test/einvoice-validate.test.js",
            "test/law-ingest.test.js",
            "test/opening-balances.test.js",
            "test/state-integrations.test.js",
        ],
    },
    {
        "id": "samstep74_a1_localization_ru",
        "owner": "SamStep74",
        "name": "A1-Localization-RU",
        "url": "https://github.com/SamStep74/A1-Localization-RU",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-20T18:11:44Z",
        "role": "sibling_localization_engine_for_cross_country_patterns",
        "observed_paths": [
            "chart of accounts",
            "VAT",
            "payroll",
            "e-invoice",
        ],
    },
    {
        "id": "armosphere_a1_portfolio",
        "owner": "Armosphera",
        "name": "A1-portfolio",
        "url": "https://github.com/Armosphera/A1-portfolio",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-26T15:11:57Z",
        "role": "cross_repo_conventions_and_security_docs",
        "observed_paths": [
            "licensing",
            "architecture",
            "security",
            "contributing",
        ],
    },
    {
        "id": "armosphere_autoresearch_sboss",
        "owner": "Armosphera",
        "name": "autoresearch-sboss",
        "url": "https://github.com/Armosphera/autoresearch-sboss",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-23T04:12:26Z",
        "role": "keep_or_revert_research_harness_pattern",
        "observed_paths": [
            "program.md",
            "scripts",
            "tests",
        ],
    },
    {
        "id": "armosphere_a1_cross_link_sweep",
        "owner": "Armosphera",
        "name": "a1-cross-link-sweep",
        "url": "https://github.com/Armosphera/a1-cross-link-sweep",
        "visibility": "public",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-23T10:09:32Z",
        "role": "cross_repo_link_consistency_pattern",
        "observed_paths": [
            "program.md",
            "CLI",
            "CI gate",
        ],
    },
    {
        "id": "armosphere_a1_smb_hh_hy_max",
        "owner": "Armosphera",
        "name": "A1-SMB-HH-HY-MAX",
        "url": "https://github.com/Armosphera/A1-SMB-HH-HY-MAX",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "TypeScript",
        "updated_at": "2026-06-22T05:11:20Z",
        "role": "private_hayhashvapah_max_application_api_source_not_mcp",
        "observed_paths": [
            "package.json",
            "README.md",
            "src/server.ts",
            "src/app.ts",
            "src/modules/ai/routes.ts",
            "src/lib/rag.ts",
            ".env.example",
        ],
    },
    {
        "id": "armosphere_erpnext_ai_am",
        "owner": "Armosphera",
        "name": "erpnext-ai-am",
        "url": "https://github.com/Armosphera/erpnext-ai-am",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-27T14:06:12Z",
        "role": "private_erpnext_armenia_ai_metadata",
        "observed_paths": [],
    },
    {
        "id": "armosphere_a1_suite_local_max",
        "owner": "Armosphera",
        "name": "A1-Suite-Local-MAX",
        "url": "https://github.com/Armosphera/A1-Suite-Local-MAX",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "TypeScript",
        "updated_at": "2026-06-26T18:16:55Z",
        "role": "private_suite_application_metadata",
        "observed_paths": [],
    },
    {
        "id": "samstep74_samstep",
        "owner": "SamStep74",
        "name": "samstep",
        "url": "https://github.com/SamStep74/samstep",
        "visibility": "public",
        "default_branch": "master",
        "language": "JavaScript",
        "updated_at": "2026-06-20T18:18:10Z",
        "role": "legacy_baseline_product_reference",
        "observed_paths": [],
    },
    {
        "id": "samstep74_sbos_a1_erp",
        "owner": "SamStep74",
        "name": "SBOS-A1-ERP",
        "url": "https://github.com/SamStep74/SBOS-A1-ERP",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-22T06:17:56Z",
        "role": "public_erp_product_surface_reference",
        "observed_paths": [
            "docs/ERP_COMPARISON_IMPLEMENTATION_PLAN.md",
            "docs/SBOS_VS_A1_ERP_HY.md",
        ],
    },
    {
        "id": "samstep74_a1_erp_hy",
        "owner": "SamStep74",
        "name": "A1-ERP-HY",
        "url": "https://github.com/SamStep74/A1-ERP-HY",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-23T02:48:17Z",
        "role": "armenian_erp_rbac_and_product_surface_reference",
        "observed_paths": [
            "docs/ERP_COMPARISON_IMPLEMENTATION_PLAN.md",
            "web-modern/src/components/command/AskCommandPalette.tsx",
        ],
    },
    {
        "id": "samstep74_a1_smb_crm_hy_max_web",
        "owner": "SamStep74",
        "name": "A1-SMB-CRM-HY-MAX-web",
        "url": "https://github.com/SamStep74/A1-SMB-CRM-HY-MAX-web",
        "visibility": "public",
        "default_branch": "main",
        "language": "TypeScript",
        "updated_at": "2026-06-22T06:57:21Z",
        "role": "integration_admin_ui_reference",
        "observed_paths": [
            "docs/integrations-admin-ui.md",
        ],
    },
    {
        "id": "samstep74_a1_suite_local_extended",
        "owner": "SamStep74",
        "name": "a1-suite-local-extended",
        "url": "https://github.com/SamStep74/a1-suite-local-extended",
        "visibility": "public",
        "default_branch": "master",
        "language": "JavaScript",
        "updated_at": "2026-06-20T18:24:02Z",
        "role": "legacy_suite_extension_reference",
        "observed_paths": [],
    },
    {
        "id": "armosphere_a1_platform_max",
        "owner": "Armosphera",
        "name": "A1-Platform-MAX",
        "url": "https://github.com/Armosphera/A1-Platform-MAX",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "TypeScript",
        "updated_at": "2026-06-24T06:47:01Z",
        "role": "private_platform_max_integration_routes_reference",
        "observed_paths": [
            "src/modules/integrations",
            "src/modules/integrations/routes.ts",
        ],
    },
    {
        "id": "armosphere_a1_smb_crm_hy_max",
        "owner": "Armosphera",
        "name": "A1-SMB-CRM-HY-MAX",
        "url": "https://github.com/Armosphera/A1-SMB-CRM-HY-MAX",
        "visibility": "private_metadata_only",
        "default_branch": "master",
        "language": "TypeScript",
        "updated_at": "2026-06-22T05:24:52Z",
        "role": "private_crm_max_integration_vault_reference",
        "observed_paths": [
            "docs/integrations-admin-ui.md",
            "src/modules/integrations/config-vault.ts",
            "test/unit/integration-config-vault.test.ts",
        ],
    },
    {
        "id": "armosphere_a1_smb_crm_hy_max_web",
        "owner": "Armosphera",
        "name": "A1-SMB-CRM-HY-MAX-web",
        "url": "https://github.com/Armosphera/A1-SMB-CRM-HY-MAX-web",
        "visibility": "public",
        "default_branch": "main",
        "language": "TypeScript",
        "updated_at": "2026-06-22T08:36:17Z",
        "role": "public_crm_max_integration_admin_ui_mirror",
        "observed_paths": [
            "docs/integrations-admin-ui.md",
        ],
    },
    {
        "id": "armosphere_sbos_a1_erp",
        "owner": "Armosphera",
        "name": "SBOS-A1-ERP",
        "url": "https://github.com/Armosphera/SBOS-A1-ERP",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-26T18:39:27Z",
        "role": "private_erp_product_surface_metadata",
        "observed_paths": [],
    },
    {
        "id": "armosphere_a1_suite_local_ant_private",
        "owner": "Armosphera",
        "name": "A1-Suite-Local-ANT",
        "url": "https://github.com/Armosphera/A1-Suite-Local-ANT",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-26T15:18:48Z",
        "role": "private_suite_ant_mirror_metadata",
        "observed_paths": [],
    },
    {
        "id": "armosphere_a1_localization_ru",
        "owner": "Armosphera",
        "name": "A1-Localization-RU",
        "url": "https://github.com/Armosphera/A1-Localization-RU",
        "visibility": "public",
        "default_branch": "main",
        "language": "JavaScript",
        "updated_at": "2026-06-23T06:55:36Z",
        "role": "public_ru_localization_mirror_for_comparison",
        "observed_paths": [
            "chart of accounts",
            "VAT",
            "payroll",
            "e-invoice",
        ],
    },
    {
        "id": "armosphere_a1_ai_erp_sbos_mstudio_sovereign",
        "owner": "Armosphera",
        "name": "A1-AI-ERP-SBOS-MSTUDIO-sovereign",
        "url": "https://github.com/Armosphera/A1-AI-ERP-SBOS-MSTUDIO-sovereign",
        "visibility": "private_metadata_only",
        "default_branch": "main",
        "language": "Python",
        "updated_at": "2026-06-22T08:36:15Z",
        "role": "private_ai_erp_sovereign_metadata",
        "observed_paths": [],
    },
]

LIVE_GITHUB_DISCOVERY = {
    "observed_at": "2026-07-04",
    "auth_account": "Armosphera",
    "method": "gh repo list, gh search repos, gh search code, and gh api git tree probes; metadata/path-only",
    "owners": {
        "SamStep74": {
            "visible_repository_count": 10,
            "public_repository_count": 10,
            "private_repository_count": 0,
        },
        "Armosphera": {
            "visible_repository_count": 20,
            "public_repository_count": 12,
            "private_repository_count": 8,
        },
    },
    "visible_repository_count": 30,
    "public_repository_count": 22,
    "private_repository_count": 8,
    "repo_name_mcp_search_hit_count": 0,
    "code_search_notes": [
        "HayHashvapah public code search found SamStep74/A1-Platform and SamStep74/A1-Suite-Local-ANT product-import surfaces.",
        "MCP repo-name search under SamStep74 and Armosphera returned no standalone MCP repository.",
        "Generic code search for mcp was noisy; direct path probes are authoritative for the selected product repos.",
    ],
    "safety": {
        "metadata_only": True,
        "cloned_repositories": False,
        "copied_source_bodies": False,
        "stored_credentials": False,
        "called_external_services_other_than_github_metadata": False,
        "started_mcp_or_product_servers": False,
    },
}

LIVE_PATH_PROBES = [
    {
        "repo": "SamStep74/A1-Platform",
        "ref": "1968f330503a660919b375fa39d4e013036ca55c",
        "commit_date": "2026-06-22T16:28:45Z",
        "total_path_count": 125,
        "mcp_path_count": 0,
        "hayhashvapah_path_count": 4,
        "taxservice_or_invoice_path_count": 0,
        "integration_or_adapter_path_count": 14,
        "sample_paths": [
            "migrations/hayhashvapah/001_hayhashvapah_jsonb_landing.sql",
            "packages/product-adapters/hayhashvapah.js",
            "src/product-importers/hayhashvapah.js",
            "test/product-importers.test.js",
        ],
    },
    {
        "repo": "SamStep74/A1-Suite-Local-ANT",
        "ref": "8b60c6d5f523a15048f55e2c9fbb272850b5c91a",
        "commit_date": "2026-06-23T11:13:40Z",
        "total_path_count": 1093,
        "mcp_path_count": 0,
        "hayhashvapah_path_count": 1,
        "taxservice_or_invoice_path_count": 9,
        "integration_or_adapter_path_count": 77,
        "sample_paths": [
            "server/einvoice.js",
            "server/lib/product-importers/hayhashvapah.js",
            "server/stateIntegrations/src.js",
            "test/einvoice-line-consistency.test.js",
            "test/state-integrations.test.js",
        ],
    },
    {
        "repo": "Armosphera/A1-SMB-HH-HY-MAX",
        "ref": "4f1dac9bf4763b267e07ef5a222fdff95a307d6e",
        "commit_date": "2026-06-22T05:11:15Z",
        "total_path_count": 302,
        "mcp_path_count": 0,
        "hayhashvapah_path_count": 0,
        "taxservice_or_invoice_path_count": 12,
        "integration_or_adapter_path_count": 4,
        "sample_paths": [
            "src/lib/invoice-totals.ts",
            "src/modules/invoices/routes.ts",
            "src/modules/invoices/service.ts",
            "test/integration/invoices.test.ts",
        ],
    },
    {
        "repo": "Armosphera/A1-Platform-MAX",
        "ref": "b3cb33a128fad2d97aeb8878119360e035f1e531",
        "commit_date": "2026-06-24T06:46:53Z",
        "total_path_count": 75,
        "mcp_path_count": 0,
        "hayhashvapah_path_count": 0,
        "taxservice_or_invoice_path_count": 0,
        "integration_or_adapter_path_count": 2,
        "sample_paths": [
            "src/modules/integrations",
            "src/modules/integrations/routes.ts",
        ],
    },
    {
        "repo": "Armosphera/A1-SMB-CRM-HY-MAX",
        "ref": "28bcdac5da896e4cbe9a661c409e207f3db997f1",
        "commit_date": "2026-06-22T05:24:47Z",
        "total_path_count": 214,
        "mcp_path_count": 0,
        "hayhashvapah_path_count": 0,
        "taxservice_or_invoice_path_count": 2,
        "integration_or_adapter_path_count": 56,
        "sample_paths": [
            "docs/integrations-admin-ui.md",
            "src/modules/integrations/config-vault.ts",
            "src/modules/integrations/oauth/registry.ts",
            "test/unit/integration-config-vault.test.ts",
        ],
    },
]

PRODUCT_FAMILIES = [
    {
        "id": "armenia_fiscal_engine",
        "repo_ids": ["samstep74_a1_localization_am", "armosphere_a1_localization_am"],
        "odoo_targets": ["l10n_am", "l10n_am_tax", "l10n_am_einvoice"],
        "lesson": "Use as source-lineage and parity-test input for chart, VAT, payroll, phone/region, and e-invoice logic.",
    },
    {
        "id": "validator_parity",
        "repo_ids": ["armosphere_a1_validator"],
        "odoo_targets": ["l10n_am", "l10n_am_tax", "l10n_am_einvoice", "l10n_am_external_finance"],
        "lesson": "Port validator ideas into Odoo-native tests only after license/accountant review; do not vendor code blindly.",
    },
    {
        "id": "separate_localization_apps",
        "repo_ids": ["armosphere_frappe_armenia", "armosphere_frappe_uae", "armosphere_frappe_ai_local", "armosphere_sboss_erpnext_am"],
        "odoo_targets": ["custom-addons/l10n_am*", "tools/odoo_armenia_sync_check.py"],
        "lesson": "Keep Armenia localization, AI, UAE/comparative logic, and update gates as separate add-ons next to upstream.",
    },
    {
        "id": "ai_policy_and_rag",
        "repo_ids": ["samstep74_a1_ai_core", "armosphere_a1_ai_core"],
        "odoo_targets": ["l10n_am_ai"],
        "lesson": "Mirror model catalog, provider policy, safe-fetch, and product-research patterns as Odoo metadata gates before model calls.",
    },
    {
        "id": "full_product_surface",
        "repo_ids": ["samstep74_a1_suite_local_ant", "samstep74_a1_platform"],
        "odoo_targets": ["l10n_am_external_finance", "l10n_am_ai", "l10n_am_einvoice"],
        "lesson": "Use accounting/opening-balance/state-integration/law-ingest tests as design references for Odoo external-source and RAG lanes.",
    },
    {
        "id": "erp_product_surface_and_rbac",
        "repo_ids": [
            "samstep74_sbos_a1_erp",
            "samstep74_a1_erp_hy",
            "armosphere_sbos_a1_erp",
            "armosphere_a1_ai_erp_sbos_mstudio_sovereign",
        ],
        "odoo_targets": ["l10n_am_release", "l10n_am_external_finance", "l10n_am_ai"],
        "lesson": "Use ERP comparison, RBAC, command palette, and sovereign-AI product surfaces as backlog input, not as runtime code imports.",
    },
    {
        "id": "hayhashvapah_mcp_and_product_import",
        "repo_ids": ["samstep74_a1_localization_am", "samstep74_a1_platform", "samstep74_a1_suite_local_ant", "armosphere_a1_smb_hh_hy_max"],
        "odoo_targets": ["l10n_am_einvoice", "l10n_am_release"],
        "lesson": "Record SamStep74-visible HayHashvapah product/import surfaces and the private Armosphera HayHashvapah MAX API app, while keeping explicit MCP server/runtime and transport contract gated.",
    },
    {
        "id": "integration_vault_and_connector_safety",
        "repo_ids": [
            "samstep74_a1_smb_crm_hy_max_web",
            "armosphere_a1_platform_max",
            "armosphere_a1_smb_crm_hy_max",
            "armosphere_a1_smb_crm_hy_max_web",
        ],
        "odoo_targets": ["l10n_am_einvoice", "l10n_am_external_finance"],
        "lesson": "Use config-vault, OAuth, provider registry, and integration-admin UI patterns as no-secret connector contract references for Odoo.",
    },
    {
        "id": "cross_repo_governance",
        "repo_ids": ["armosphere_a1_portfolio", "armosphere_autoresearch_sboss", "armosphere_a1_cross_link_sweep"],
        "odoo_targets": ["l10n_am_release", "tools"],
        "lesson": "Use cross-link and keep-or-revert research patterns to keep Odoo, docs, and generated gates synchronized.",
    },
]

FINE_TUNING_RECOMMENDATIONS = [
    {
        "id": "chart_validator_parity",
        "priority": "high",
        "status": "blocked_pending_accountant_license_review",
        "source_repo_ids": ["samstep74_a1_localization_am", "armosphere_a1_validator"],
        "target_modules": ["l10n_am"],
        "recommendation": "Compare Armenian chart account code families, required accounts, and data-file test expectations against A1 Localization and A1 Validator before production chart approval.",
        "safe_next_action": "Generate a review-only parity checklist; do not replace chart CSVs until accountant approval.",
    },
    {
        "id": "hhvh_phone_region_identity_validators",
        "priority": "high",
        "status": "development_candidate",
        "source_repo_ids": ["armosphere_a1_validator", "samstep74_a1_localization_am"],
        "target_modules": ["l10n_am", "l10n_am_external_finance"],
        "recommendation": "Add Odoo-native metadata validators for Armenian taxpayer ID, phone normalization, and region values before partner/company/source-intake approval.",
        "safe_next_action": "Create review-only validator records and tests; avoid blocking existing imports until owners approve policy.",
    },
    {
        "id": "vat_return_reconciliation_parity",
        "priority": "high",
        "status": "blocked_pending_cpa_review",
        "source_repo_ids": ["samstep74_a1_localization_am", "armosphere_a1_validator"],
        "target_modules": ["l10n_am_tax", "l10n_am"],
        "recommendation": "Use A1 VAT return tests as candidate reconciliation cases for Odoo VAT box mappings.",
        "safe_next_action": "Keep all VAT report mappings metadata-only until CPA/SRC approval.",
    },
    {
        "id": "einvoice_schema_and_line_consistency",
        "priority": "high",
        "status": "contract_review_only",
        "source_repo_ids": ["samstep74_a1_localization_am", "samstep74_a1_platform", "samstep74_a1_suite_local_ant", "armosphere_a1_validator"],
        "target_modules": ["l10n_am_einvoice"],
        "recommendation": "Use A1 e-invoice line-consistency and validator surfaces to harden local payload checks before any HayHashvapah MCP or taxservice.am call.",
        "safe_next_action": "Extend local-only checksum/payload validation; keep connector calls blocked.",
    },
    {
        "id": "hayhashvapah_mcp_exact_contract_pin",
        "priority": "high",
        "status": "private_app_found_mcp_contract_blocked",
        "source_repo_ids": ["samstep74_a1_localization_am", "samstep74_a1_platform", "samstep74_a1_suite_local_ant", "armosphere_a1_smb_hh_hy_max"],
        "target_modules": ["l10n_am_einvoice", "l10n_am_release"],
        "recommendation": "Use the authenticated discovery result as follows: private HayHashvapah MAX API app found at Armosphera/A1-SMB-HH-HY-MAX@4f1dac9, but no explicit MCP server entrypoint was found; require an API-adapter approval or a separate exact MCP repo/path before runtime use.",
        "safe_next_action": "Keep Odoo MCP calls disabled; either approve an HTTP/API adapter contract for the private app or provide/grant access to a separate MCP server repo.",
    },
    {
        "id": "payroll_future_module_boundary",
        "priority": "medium",
        "status": "future_module_candidate",
        "source_repo_ids": ["samstep74_a1_localization_am", "armosphere_a1_validator"],
        "target_modules": ["future_l10n_am_payroll"],
        "recommendation": "Treat Armenian payroll as a future separate add-on or HR integration slice rather than mixing it into base chart/tax modules.",
        "safe_next_action": "Record payroll assumptions only; do not calculate payroll liabilities without legal review.",
    },
    {
        "id": "ai_provider_policy_alignment",
        "priority": "high",
        "status": "metadata_gate_ready",
        "source_repo_ids": ["samstep74_a1_ai_core", "armosphere_a1_ai_core", "armosphere_frappe_ai_local"],
        "target_modules": ["l10n_am_ai"],
        "recommendation": "Align Odoo AI provider policy, fallback model catalog, source policy, and product-research review gates with A1 AI Core patterns.",
        "safe_next_action": "Keep real model calls blocked until source/legal/provider approvals exist.",
    },
    {
        "id": "external_finance_opening_balance_and_statement_cases",
        "priority": "high",
        "status": "development_candidate",
        "source_repo_ids": ["samstep74_a1_suite_local_ant"],
        "target_modules": ["l10n_am_external_finance"],
        "recommendation": "Use A1 accounting statements, opening-balance, ledger, and reporting tests as references for external TB/GL source-of-record reporting cases.",
        "safe_next_action": "Add synthetic Odoo proof cases only; do not import real customer rows or post journals.",
    },
    {
        "id": "connector_config_vault_safety_alignment",
        "priority": "high",
        "status": "development_candidate",
        "source_repo_ids": [
            "samstep74_a1_smb_crm_hy_max_web",
            "armosphere_a1_platform_max",
            "armosphere_a1_smb_crm_hy_max",
            "armosphere_a1_smb_crm_hy_max_web",
        ],
        "target_modules": ["l10n_am_einvoice", "l10n_am_external_finance"],
        "recommendation": "Mirror the CRM/MAX config-vault and integration-admin patterns as Odoo connector-contract review surfaces: no credentials stored, no automatic OAuth, no live connector call until explicit owner approval.",
        "safe_next_action": "Add or extend review-only connector contract checks; keep Tax Service, MCP, and external accounting connectors disabled.",
    },
    {
        "id": "erp_hy_product_surface_backlog",
        "priority": "medium",
        "status": "comparison_only",
        "source_repo_ids": [
            "samstep74_sbos_a1_erp",
            "samstep74_a1_erp_hy",
            "armosphere_sbos_a1_erp",
            "armosphere_a1_ai_erp_sbos_mstudio_sovereign",
        ],
        "target_modules": ["l10n_am_release", "l10n_am_ai", "l10n_am_external_finance"],
        "recommendation": "Use A1 ERP HY and SBOS ERP product surfaces for future UX/RBAC/reporting backlog comparison while keeping the Odoo localization module boundary clean.",
        "safe_next_action": "Track as product backlog evidence only; do not merge ERP UI or RBAC code into Odoo add-ons.",
    },
    {
        "id": "frappe_app_separation_to_odoo_addons",
        "priority": "high",
        "status": "already_aligned_continue",
        "source_repo_ids": ["armosphere_frappe_armenia", "armosphere_frappe_uae", "armosphere_frappe_ai_local", "armosphere_sboss_erpnext_am"],
        "target_modules": ["l10n_am", "l10n_am_tax", "l10n_am_einvoice", "l10n_am_ai", "l10n_am_external_finance"],
        "recommendation": "Continue the separate add-on model instead of forking upstream Odoo core, matching the ERPNext/Frappe app separation pattern.",
        "safe_next_action": "Preserve sync/release gates across all Armenia add-ons.",
    },
    {
        "id": "uae_and_ru_sibling_comparative_patterns",
        "priority": "medium",
        "status": "comparison_only",
        "source_repo_ids": ["armosphere_frappe_uae", "samstep74_a1_localization_ru"],
        "target_modules": ["l10n_am_tax", "l10n_am_external_finance", "l10n_am_bank_import"],
        "recommendation": "Use UAE and RU sibling localization products for comparison of VAT, tax identity, opening-balance, bank import, and e-invoice extension patterns.",
        "safe_next_action": "Document differences; do not copy country-specific rules into Armenia.",
    },
    {
        "id": "cross_repo_sync_and_artifact_sweeps",
        "priority": "medium",
        "status": "development_candidate",
        "source_repo_ids": ["armosphere_a1_portfolio", "armosphere_autoresearch_sboss", "armosphere_a1_cross_link_sweep"],
        "target_modules": ["l10n_am_release", "tools"],
        "recommendation": "Adopt cross-link sweeps and keep-or-revert style evidence for generated docs, module manifests, release snapshots, and owner gates.",
        "safe_next_action": "Keep the sweep read-only until it is wired as a sync-check sub-gate.",
    },
]

OWNER_QUESTIONS_AND_RECOMMENDED_ANSWERS = [
    {
        "question": "Which GitHub products should guide Odoo Armenia fine-tuning first?",
        "recommended_answer": "Prioritize A1-Localization-AM, A1-Validator, SBOSS-ERPNEXT-AM/Frappe apps, A1-AI-Core, and A1-Suite-Local-ANT.",
    },
    {
        "question": "Should Odoo import source code from those repositories directly?",
        "recommended_answer": "No. Treat them as research, lineage, and parity-test references until license and owner review approve any reuse.",
    },
    {
        "question": "Should private Armosphera mirrors unblock runtime integrations?",
        "recommended_answer": "No. Private mirror metadata can guide planning, but runtime use needs exact repo, contract, credentials, and owner approval.",
    },
    {
        "question": "How should Sam's note that HayHashvapah MCP is available on SamStep74 GitHub change the Odoo plan?",
        "recommended_answer": "Authenticated private-repo discovery still finds Armosphera/A1-SMB-HH-HY-MAX@4f1dac9 with invoice modules and no explicit MCP server path. SamStep74 public products expose HayHashvapah import/product-adapter paths, not MCP server paths. Keep runtime blocked until an API-adapter contract or separate MCP repo/path is approved.",
    },
    {
        "question": "Did the refreshed SamStep74/Armosphera GitHub search find a standalone HayHashvapah MCP repo?",
        "recommended_answer": "No. Live repo-name search for MCP under both owners returned zero standalone MCP repositories, and direct path probes over the selected public/private product repos returned zero MCP path hits.",
    },
    {
        "question": "Which newly visible products should influence Odoo connector design?",
        "recommended_answer": "Use A1-Platform-MAX, A1-SMB-CRM-HY-MAX, and the CRM MAX web repos for connector-contract, integration-vault, OAuth, provider registry, and no-secret review patterns. Keep them as metadata-only references until owner approval.",
    },
    {
        "question": "What is the recommended implementation order?",
        "recommended_answer": "Chart/VAT/e-invoice validator parity first, external TB/GL reporting cases second, AI/provider policy alignment third, payroll later.",
    },
]

SAFETY = {
    "metadata_only": True,
    "network_required_for_sync": False,
    "clones_repositories": False,
    "copies_external_code": False,
    "bypasses_license_review": False,
    "creates_odoo_records": False,
    "mutates_odoo_records": False,
    "loads_chart": False,
    "approves_chart": False,
    "approves_tax_mappings": False,
    "connects_to_mcp": False,
    "connects_to_taxservice": False,
    "reads_credentials": False,
    "stores_credentials": False,
    "runs_model_calls": False,
    "posts_journals": False,
    "files_tax_returns": False,
}


def _read_live_discovery(root: Path | None) -> dict:
    if root is None:
        return {}
    path = root / LIVE_DISCOVERY_RELATIVE_PATH
    if not path.exists():
        return {}
    try:
        discovery = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if discovery.get("schema") != LIVE_DISCOVERY_SCHEMA:
        return {}
    return discovery


def _catalog_discovery_from_live(discovery: dict) -> dict:
    summary = discovery.get("summary") or {}
    owners = {}
    for owner in ("SamStep74", "Armosphera"):
        row = (discovery.get("owners") or {}).get(owner) or {}
        owners[owner] = {
            "visible_repository_count": int(row.get("visible_repository_count") or 0),
            "public_repository_count": int(row.get("public_repository_count") or 0),
            "private_repository_count": int(row.get("private_repository_count") or 0),
        }
    direct_resolved = int(summary.get("direct_mcp_repo_resolved_count") or 0)
    direct_checked = int(summary.get("direct_mcp_repo_probe_count") or 0)
    repo_search_hits = int(summary.get("repo_search_mcp_hit_count") or 0)
    path_mcp_hits = int(summary.get("path_probe_mcp_hit_count") or 0)
    hayhash_or_invoice_hits = int(summary.get("path_probe_hayhash_or_invoice_hit_count") or 0)
    private_app_discovered = bool(summary.get("private_hayhashvapah_app_repo_discovered"))
    return {
        "observed_at": discovery.get("generated_at") or OBSERVED_AT,
        "source_artifact": str(LIVE_DISCOVERY_RELATIVE_PATH),
        "source_generated_at": discovery.get("generated_at", ""),
        "discovery_status": discovery.get("discovery_status", ""),
        "auth_account": summary.get("auth_account", ""),
        "method": "gh repo list, gh search repos, direct repo probes, and gh api git tree probes; metadata/path-only",
        "owners": owners,
        "visible_repository_count": int(summary.get("visible_repository_count") or 0),
        "public_repository_count": int(summary.get("public_repository_count") or 0),
        "private_repository_count": int(summary.get("private_repository_count") or 0),
        "repo_name_mcp_search_hit_count": repo_search_hits,
        "direct_mcp_repo_resolved_count": direct_resolved,
        "direct_mcp_repo_probe_count": direct_checked,
        "path_probe_count": int(summary.get("path_probe_count") or 0),
        "path_probe_resolved_count": int(summary.get("path_probe_resolved_count") or 0),
        "path_probe_mcp_hit_count": path_mcp_hits,
        "path_probe_hayhash_or_invoice_hit_count": hayhash_or_invoice_hits,
        "standalone_hayhashvapah_mcp_repo_discovered": bool(
            summary.get("standalone_hayhashvapah_mcp_repo_discovered")
        ),
        "mcp_path_discovered": bool(summary.get("mcp_path_discovered")),
        "private_hayhashvapah_app_repo_discovered": private_app_discovered,
        "private_hayhashvapah_app_repo_url": summary.get("private_hayhashvapah_app_repo_url", ""),
        "private_hayhashvapah_app_total_path_count": int(
            summary.get("private_hayhashvapah_app_total_path_count") or 0
        ),
        "private_hayhashvapah_app_mcp_path_count": int(
            summary.get("private_hayhashvapah_app_mcp_path_count") or 0
        ),
        "private_hayhashvapah_app_invoice_path_count": int(
            summary.get("private_hayhashvapah_app_invoice_path_count") or 0
        ),
        "private_suite_hayhashvapah_path_count": int(
            summary.get("private_suite_hayhashvapah_path_count") or 0
        ),
        "recommended_answer": discovery.get("recommended_answer", ""),
        "code_search_notes": [
            f"Live discovery artifact status: {discovery.get('discovery_status', 'unknown')}.",
            f"Direct MCP repo probes resolved {direct_resolved}/{direct_checked}; repo-search MCP hits {repo_search_hits}; path MCP hits {path_mcp_hits}.",
            f"Path probes found {hayhash_or_invoice_hits} HayHashvapah/invoice signals and no runnable MCP path.",
            "Use private product metadata as adapter-contract evidence only; do not clone, copy source bodies, start MCP, or call taxservice.am.",
        ],
        "safety": discovery.get("safety") or {},
    }


def _path_probes_from_live(discovery: dict) -> list[dict]:
    probes = []
    for row in discovery.get("path_probes") or []:
        ref = row.get("head_sha") or row.get("head_ref") or row.get("updated_at") or row.get("default_branch") or ""
        probes.append({
            "repo": row.get("repo", ""),
            "status": row.get("status", ""),
            "resolved_by_current_auth": bool(row.get("resolved_by_current_auth")),
            "visibility": row.get("visibility", ""),
            "default_branch": row.get("default_branch", ""),
            "ref": ref,
            "commit_date": row.get("head_committed_at") or row.get("updated_at") or "",
            "total_path_count": int(row.get("total_path_count") or 0),
            "mcp_path_count": int(row.get("mcp_path_count") or 0),
            "hayhashvapah_path_count": int(row.get("hayhashvapah_path_count") or 0),
            "taxservice_or_invoice_path_count": int(row.get("taxservice_or_invoice_path_count") or 0),
            "integration_or_adapter_path_count": int(row.get("integration_or_adapter_path_count") or 0),
            "sample_paths": list(row.get("sample_paths") or []),
        })
    return probes


def _live_github_context(root: Path | None) -> tuple[dict, list[dict]]:
    discovery = _read_live_discovery(root)
    if discovery:
        return _catalog_discovery_from_live(discovery), _path_probes_from_live(discovery)
    return LIVE_GITHUB_DISCOVERY, LIVE_PATH_PROBES


def _private_hayhashvapah_ref(live_path_probes: list[dict]) -> str:
    private_app = next(
        (probe for probe in live_path_probes if probe.get("repo") == "Armosphera/A1-SMB-HH-HY-MAX"),
        {},
    )
    ref = private_app.get("ref") or "4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
    return f"Armosphera/A1-SMB-HH-HY-MAX@{ref}"


def _owner_questions_and_recommended_answers(live_github_discovery: dict) -> list[dict]:
    live_hayhashvapah_answer = live_github_discovery.get("recommended_answer") or (
        "Authenticated private-repo discovery still finds Armosphera/A1-SMB-HH-HY-MAX with invoice modules and no explicit MCP server path. "
        "SamStep74 public products expose HayHashvapah import/product-adapter paths, not MCP server paths. "
        "Keep runtime blocked until an API-adapter contract or separate MCP repo/path is approved."
    )
    rows = [
        {
            "question_id": "first_github_products",
            "question": "Which GitHub products should guide Odoo Armenia fine-tuning first?",
            "recommended_answer": "Prioritize A1-Localization-AM, A1-Validator, SBOSS-ERPNEXT-AM/Frappe apps, A1-AI-Core, and A1-Suite-Local-ANT.",
        },
        {
            "question_id": "source_code_reuse",
            "question": "Should Odoo import source code from those repositories directly?",
            "recommended_answer": "No. Treat them as research, lineage, and parity-test references until license and owner review approve any reuse.",
        },
        {
            "question_id": "private_mirror_runtime",
            "question": "Should private Armosphera mirrors unblock runtime integrations?",
            "recommended_answer": "No. Private mirror metadata can guide planning, but runtime use needs exact repo, contract, credentials, and owner approval.",
        },
        {
            "question_id": "hayhashvapah_owner_note",
            "question": "How should Sam's note that HayHashvapah MCP is available on SamStep74 GitHub change the Odoo plan?",
            "recommended_answer": live_hayhashvapah_answer,
        },
        {
            "question_id": "standalone_hayhashvapah_mcp_repo",
            "question": "Did the refreshed SamStep74/Armosphera GitHub search find a standalone HayHashvapah MCP repo?",
            "recommended_answer": "No. Live repo-name search for MCP under both owners returned zero standalone MCP repositories, and direct path probes over the selected public/private product repos returned zero MCP path hits.",
        },
        {
            "question_id": "connector_design_products",
            "question": "Which newly visible products should influence Odoo connector design?",
            "recommended_answer": "Use A1-Platform-MAX, A1-SMB-CRM-HY-MAX, and the CRM MAX web repos for connector-contract, integration-vault, OAuth, provider registry, and no-secret review patterns. Keep them as metadata-only references until owner approval.",
        },
        {
            "question_id": "implementation_order",
            "question": "What is the recommended implementation order?",
            "recommended_answer": "Chart/VAT/e-invoice validator parity first, external TB/GL reporting cases second, AI/provider policy alignment third, payroll later.",
        },
    ]
    for row in rows:
        row["recommended_answer_status"] = "recommended_for_owner_review"
        row["uses_private_metadata_only"] = row["question_id"] in {
            "private_mirror_runtime",
            "hayhashvapah_owner_note",
            "connector_design_products",
        }
        row["clears_owner_gate"] = False
        row["enables_runtime"] = False
    return rows


def build_catalog(root: Path | None = None) -> dict:
    live_github_discovery, live_path_probes = _live_github_context(root)
    public_repos = [repo for repo in REPOSITORIES if repo["visibility"] == "public"]
    private_metadata = [repo for repo in REPOSITORIES if repo["visibility"] != "public"]
    live_mcp_path_hits = sum(int(probe.get("mcp_path_count") or 0) for probe in live_path_probes)
    live_hayhash_or_invoice_hits = sum(
        int(probe.get("hayhashvapah_path_count") or 0)
        + int(probe.get("taxservice_or_invoice_path_count") or 0)
        for probe in live_path_probes
    )
    owner_questions = _owner_questions_and_recommended_answers(live_github_discovery)
    target_modules = sorted(
        {
            target
            for family in PRODUCT_FAMILIES
            for target in family["odoo_targets"]
            if not target.startswith("custom-addons/")
        }
        | {
            target
            for recommendation in FINE_TUNING_RECOMMENDATIONS
            for target in recommendation["target_modules"]
        }
    )
    high_priority = [row for row in FINE_TUNING_RECOMMENDATIONS if row["priority"] == "high"]
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "observed_at": OBSERVED_AT,
        "source": "GitHub CLI/API research snapshot plus deterministic Odoo catalog rendering",
        "summary": {
            "repository_count": len(REPOSITORIES),
            "public_repository_count": len(public_repos),
            "private_metadata_repository_count": len(private_metadata),
            "owner_count": len({repo["owner"] for repo in REPOSITORIES}),
            "product_family_count": len(PRODUCT_FAMILIES),
            "fine_tuning_recommendation_count": len(FINE_TUNING_RECOMMENDATIONS),
            "high_priority_recommendation_count": len(high_priority),
            "odoo_target_count": len(target_modules),
            "owner_question_count": len(owner_questions),
            "live_discovery_source_artifact": live_github_discovery.get("source_artifact", ""),
            "live_discovery_generated_at": live_github_discovery.get("source_generated_at", ""),
            "live_discovery_status": live_github_discovery.get("discovery_status", ""),
            "live_visible_repository_count": live_github_discovery["visible_repository_count"],
            "live_public_repository_count": live_github_discovery["public_repository_count"],
            "live_private_repository_count": live_github_discovery["private_repository_count"],
            "live_samstep74_visible_repository_count": live_github_discovery["owners"]["SamStep74"]["visible_repository_count"],
            "live_armosphera_visible_repository_count": live_github_discovery["owners"]["Armosphera"]["visible_repository_count"],
            "live_repo_name_mcp_search_hit_count": live_github_discovery["repo_name_mcp_search_hit_count"],
            "live_path_probe_count": len(live_path_probes),
            "live_path_probe_resolved_count": int(live_github_discovery.get("path_probe_resolved_count") or 0),
            "live_path_probe_mcp_hit_count": live_mcp_path_hits,
            "live_path_probe_hayhash_or_invoice_hit_count": live_hayhash_or_invoice_hits,
            "canonical_source_repo": "https://github.com/SamStep74/A1-Localization-AM",
            "standalone_hayhashvapah_mcp_repo_discovered": bool(
                live_github_discovery.get("standalone_hayhashvapah_mcp_repo_discovered")
            ),
            "hayhashvapah_owner_reported_mcp_available_on_samstep74_github": True,
            "hayhashvapah_exact_mcp_repo_url_required": True,
            "hayhashvapah_public_surface_count": 3,
            "hayhashvapah_private_app_repo_discovered": bool(
                live_github_discovery.get("private_hayhashvapah_app_repo_discovered", True)
            ),
            "hayhashvapah_private_app_repo_url": live_github_discovery.get(
                "private_hayhashvapah_app_repo_url",
                "https://github.com/Armosphera/A1-SMB-HH-HY-MAX",
            ),
            "hayhashvapah_private_app_repo_ref": _private_hayhashvapah_ref(live_path_probes),
            "hayhashvapah_private_app_contains_mcp_server": bool(live_mcp_path_hits),
            "hayhashvapah_visible_public_surfaces": [
                "https://github.com/SamStep74/A1-Localization-AM",
                "https://github.com/SamStep74/A1-Platform",
                "https://github.com/SamStep74/A1-Suite-Local-ANT",
            ],
        },
        "repositories": REPOSITORIES,
        "product_families": PRODUCT_FAMILIES,
        "fine_tuning_recommendations": FINE_TUNING_RECOMMENDATIONS,
        "owner_questions_and_recommended_answers": owner_questions,
        "live_github_discovery": live_github_discovery,
        "live_path_probes": live_path_probes,
        "safety": SAFETY,
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog["summary"]
    lines = [
        "# Odoo Armenia GitHub Product Research Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Observed: `{catalog['observed_at']}`",
        f"Schema: `{catalog['schema']}`",
        "",
        "## Summary",
        "",
        f"- Repositories: `{summary['repository_count']}` total, `{summary['public_repository_count']}` public, `{summary['private_metadata_repository_count']}` private metadata-only.",
        f"- Owners: `{summary['owner_count']}`.",
        f"- Product families: `{summary['product_family_count']}`.",
        f"- Fine-tuning recommendations: `{summary['fine_tuning_recommendation_count']}`, high priority `{summary['high_priority_recommendation_count']}`.",
        f"- Odoo targets: `{summary['odoo_target_count']}`.",
        f"- Live GitHub inventory: `{summary['live_visible_repository_count']}` visible repos, `{summary['live_public_repository_count']}` public, `{summary['live_private_repository_count']}` private.",
        f"- Live owner counts: SamStep74 `{summary['live_samstep74_visible_repository_count']}`, Armosphera `{summary['live_armosphera_visible_repository_count']}`.",
        f"- Live discovery artifact: `{summary.get('live_discovery_source_artifact') or 'embedded snapshot'}`.",
        f"- Live discovery status: `{summary.get('live_discovery_status') or 'embedded_snapshot'}`.",
        f"- Live MCP repo-name hits: `{summary['live_repo_name_mcp_search_hit_count']}`.",
        f"- Live path probes: `{summary['live_path_probe_resolved_count']}` resolved / `{summary['live_path_probe_count']}` repos, MCP path hits `{summary['live_path_probe_mcp_hit_count']}`, HayHashvapah/invoice path hits `{summary['live_path_probe_hayhash_or_invoice_hit_count']}`.",
        f"- Standalone HayHashvapah MCP repo discovered: `{str(summary['standalone_hayhashvapah_mcp_repo_discovered']).lower()}`.",
        f"- Owner-reported HayHashvapah MCP available on SamStep74 GitHub: `{str(summary['hayhashvapah_owner_reported_mcp_available_on_samstep74_github']).lower()}`.",
        f"- Private HayHashvapah MAX app repo discovered: `{str(summary['hayhashvapah_private_app_repo_discovered']).lower()}`.",
        f"- Private HayHashvapah MAX app ref: `{summary['hayhashvapah_private_app_repo_ref']}`.",
        f"- Private app contains MCP server: `{str(summary['hayhashvapah_private_app_contains_mcp_server']).lower()}`.",
        f"- Exact HayHashvapah MCP repo URL required: `{str(summary['hayhashvapah_exact_mcp_repo_url_required']).lower()}`.",
        f"- Visible HayHashvapah public surfaces: `{summary['hayhashvapah_public_surface_count']}`.",
        "",
        "## Repositories",
        "",
        "| Repository | Visibility | Role | Updated | Observed Paths |",
        "| --- | --- | --- | --- | --- |",
    ]
    for repo in catalog["repositories"]:
        path_count = len(repo.get("observed_paths") or [])
        lines.append(
            f"| [{repo['owner']}/{repo['name']}]({repo['url']}) | `{repo['visibility']}` | "
            f"`{repo['role']}` | `{repo['updated_at']}` | `{path_count}` |"
        )
    lines.extend([
        "",
        "## Live GitHub Discovery",
        "",
        "| Owner | Visible Repos | Public | Private |",
        "| --- | ---: | ---: | ---: |",
    ])
    for owner, row in catalog["live_github_discovery"]["owners"].items():
        lines.append(
            f"| `{owner}` | `{row['visible_repository_count']}` | "
            f"`{row['public_repository_count']}` | `{row['private_repository_count']}` |"
        )
    lines.extend([
        "",
        "Discovery notes:",
    ])
    lines.extend(f"- {note}" for note in catalog["live_github_discovery"]["code_search_notes"])
    lines.extend([
        "",
        "## Live Path Probes",
        "",
        "| Repository | Ref | Paths | MCP | HayHashvapah | Tax/Invoice | Integration/Adapter | Sample Paths |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    for probe in catalog["live_path_probes"]:
        ref = (probe.get("ref") or "")[:12]
        samples = ", ".join(probe.get("sample_paths") or [])
        lines.append(
            f"| `{probe['repo']}` | `{ref}` | `{probe['total_path_count']}` | "
            f"`{probe['mcp_path_count']}` | `{probe['hayhashvapah_path_count']}` | "
            f"`{probe['taxservice_or_invoice_path_count']}` | "
            f"`{probe['integration_or_adapter_path_count']}` | `{samples}` |"
        )
    lines.extend([
        "",
        "## Product Families",
        "",
        "| Family | Odoo Targets | Lesson |",
        "| --- | --- | --- |",
    ])
    for family in catalog["product_families"]:
        lines.append(
            f"| `{family['id']}` | `{', '.join(family['odoo_targets'])}` | {family['lesson']} |"
        )
    lines.extend([
        "",
        "## Fine-Tuning Recommendations",
        "",
        "| Recommendation | Priority | Status | Target Modules | Safe Next Action |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in catalog["fine_tuning_recommendations"]:
        lines.append(
            f"| `{row['id']}` | `{row['priority']}` | `{row['status']}` | "
            f"`{', '.join(row['target_modules'])}` | {row['safe_next_action']} |"
        )
    lines.extend([
        "",
        "## Recommended Answers",
        "",
        "| Question | Recommended Answer |",
        "| --- | --- |",
    ])
    for row in catalog["owner_questions_and_recommended_answers"]:
        lines.append(f"| {row['question']} | {row['recommended_answer']} |")
    lines.extend([
        "",
        "## Safety",
        "",
    ])
    for key, value in catalog["safety"].items():
        lines.append(f"- `{key}`: `{str(value).lower()}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-github-product-research-catalog-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-github-product-research-catalog-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    catalog = build_catalog(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown = render_markdown(catalog)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

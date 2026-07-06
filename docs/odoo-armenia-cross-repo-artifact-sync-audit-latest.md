# Odoo Armenia Cross-Repo Artifact Sync Audit

Generated: `2026-07-05T18:01:18.028706+00:00`
Status: `pass`

## Summary

- Latest JSON artifacts: `87`.
- Markdown pairs: `87` / `87`.
- Parseable JSON artifacts: `87` / `87`.
- Sync-checker-declared latest artifacts: `87` / `87`.
- Required artifacts ready: `22` / `22`.
- Custom modules ready: `9` / `9`.
- Product-research sweep row ready: `True`.
- Safety matches: `True`.

## Required Artifacts

| Area | Artifact | Tool | Gate | Ready |
| --- | --- | --- | --- | --- |
| `upstream` | `odoo-armenia-upstream-release-channel-latest.json` | `tools/odoo_upstream_release_channel.py` | `odoo_release_channel_gate` | `True` |
| `upstream` | `odoo-armenia-module-catalog-latest.json` | `tools/odoo_module_catalog.py` | `odoo_module_catalog_gate` | `True` |
| `upstream` | `odoo-armenia-product-surface-catalog-latest.json` | `tools/odoo_product_surface_catalog.py` | `odoo_product_surface_catalog_gate` | `True` |
| `upstream` | `odoo-armenia-addable-module-decision-matrix-latest.json` | `tools/odoo_addable_module_decision_matrix.py` | `odoo_addable_module_decision_matrix_gate` | `True` |
| `localization_patterns` | `odoo-armenia-reference-localization-catalog-latest.json` | `tools/odoo_reference_localization_catalog.py` | `reference_localization_catalog_gate` | `True` |
| `github_product_research` | `odoo-armenia-github-product-research-catalog-latest.json` | `tools/odoo_github_product_research_catalog.py` | `github_product_research_catalog_gate` | `True` |
| `github_product_research` | `odoo-armenia-hayhashvapah-github-live-discovery-latest.json` | `tools/odoo_hayhashvapah_github_live_discovery.py` | `hayhashvapah_github_live_discovery_gate` | `True` |
| `chart` | `odoo-armenia-chart-replacement-review-package-latest.json` | `tools/odoo_chart_replacement_review_package.py` | `chart_replacement_review_package_gate` | `True` |
| `tax_einvoice` | `odoo-armenia-tax-einvoice-review-package-latest.json` | `tools/odoo_tax_einvoice_review_package.py` | `tax_einvoice_review_package_gate` | `True` |
| `tax_einvoice` | `odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json` | `tools/odoo_hayhashvapah_mcp_connector_catalog.py` | `hayhashvapah_mcp_connector_catalog_gate` | `True` |
| `tax_einvoice` | `odoo-armenia-hayhashvapah-contract-review-request-latest.json` | `tools/odoo_hayhashvapah_contract_review_request_packet.py` | `hayhashvapah_contract_review_request_gate` | `True` |
| `ai` | `odoo-armenia-ai-hf-model-catalog-latest.json` | `tools/odoo_ai_hf_model_catalog.py` | `ai_hf_model_catalog_gate` | `True` |
| `ai` | `odoo-armenia-ai-bridge-fallback-catalog-latest.json` | `tools/odoo_ai_bridge_fallback_catalog.py` | `ai_bridge_fallback_catalog_gate` | `True` |
| `external_finance` | `odoo-armenia-external-source-adapter-catalog-latest.json` | `tools/odoo_external_source_adapter_catalog.py` | `external_finance_source_adapter_catalog_gate` | `True` |
| `external_finance` | `odoo-armenia-external-source-of-record-catalog-latest.json` | `tools/odoo_external_source_of_record_catalog.py` | `external_finance_source_of_record_catalog_gate` | `True` |
| `external_finance` | `odoo-armenia-external-finance-reporting-blueprint-latest.json` | `tools/odoo_external_finance_reporting_blueprint.py` | `external_finance_reporting_blueprint_gate` | `True` |
| `private_evidence` | `odoo-armenia-private-evidence-workspace-manifest-latest.json` | `tools/odoo_private_evidence_workspace_manifest.py` | `private_evidence_workspace_manifest_gate` | `True` |
| `private_evidence` | `odoo-armenia-remaining-blocker-resolution-packet-latest.json` | `tools/odoo_remaining_blocker_resolution_packet.py` | `remaining_blocker_resolution_packet_gate` | `True` |
| `completion` | `odoo-armenia-goal-readiness-audit-packet-latest.json` | `tools/odoo_goal_readiness_audit_packet.py` | `goal_readiness_audit_packet_gate` | `True` |
| `completion` | `odoo-armenia-objective-completion-gap-audit-latest.json` | `tools/odoo_objective_completion_gap_audit.py` | `objective_completion_gap_audit_gate` | `True` |
| `completion` | `odoo-armenia-production-cutover-rehearsal-latest.json` | `tools/odoo_production_cutover_rehearsal_packet.py` | `production_cutover_rehearsal_packet_gate` | `True` |
| `completion` | `odoo-armenia-goal-recommended-answer-synthesis-latest.json` | `tools/odoo_goal_recommended_answer_synthesis.py` | `goal_recommended_answer_synthesis_gate` | `True` |

## Custom Modules

| Module | Version | Depends | Ready |
| --- | --- | --- | --- |
| `l10n_am` | `0.2.6` | `1` | `True` |
| `l10n_am_tax` | `0.1.1` | `3` | `True` |
| `l10n_am_einvoice` | `0.1.16` | `3` | `True` |
| `l10n_am_external_finance` | `0.46.3` | `3` | `True` |
| `l10n_am_bank_import` | `0.1.1` | `3` | `True` |
| `l10n_am_ai` | `0.9.2` | `2` | `True` |
| `l10n_am_oc` | `0.40.9` | `5` | `True` |
| `l10n_am_release` | `0.1.0` | `6` | `True` |
| `l10n_am_demo` | `0.1.0` | `7` | `True` |

## Product Research Bridge

- Recommendation: `cross_repo_sync_and_artifact_sweeps`.
- Catalog row present: `True` with status `development_candidate`.
- Backlog row present: `True` with status `development_candidate`.
- Sync checker declares this gate: `True`.

## Safety

- `filesystem_only`: `True`
- `metadata_only`: `True`
- `network_required`: `False`
- `reads_private_source`: `False`
- `reads_private_tb_gl`: `False`
- `stores_source_rows`: `False`
- `stores_amounts`: `False`
- `stores_credentials`: `False`
- `clones_repositories`: `False`
- `copies_external_code`: `False`
- `mutates_odoo_records`: `False`
- `loads_chart`: `False`
- `imports_files`: `False`
- `posts_journals`: `False`
- `connects_to_mcp`: `False`
- `connects_to_taxservice`: `False`
- `crawls_sources`: `False`
- `indexes_sources`: `False`
- `calls_ai_models`: `False`
- `clears_owner_gates`: `False`

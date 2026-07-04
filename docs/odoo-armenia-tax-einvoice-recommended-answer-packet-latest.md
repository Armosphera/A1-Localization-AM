# Odoo Armenia Tax/E-Invoice Recommended Answers

Generated: `2026-07-04T10:56:50.475790+00:00`
Schema: `odoo_armenia_tax_einvoice_recommended_answer_packet.v1`
Recommendation status: `development_review_only_cpa_src_approval_blocked`
Filled answer keys: `9` / `9`

## Recommended Answers

| Key | Recommended Answer |
| --- | --- |
| `approval_status` | development_review_only_cpa_src_approval_required |
| `approved_mapping_rows` | none approved; all 11 current metadata rows remain needs_cpa_review |
| `employee_withholding_rate_confirmed` | not_officially_confirmed; employee withholding row is selected for CPA review only and remains metadata-only pending ARLIS/SRC review |
| `profit_tax_rate_confirmed` | not_officially_confirmed; current profit-tax rows are selected for CPA review only and remain metadata-only pending ARLIS/SRC review |
| `provider_contract_status` | blocked_pending_api_adapter_or_exact_mcp_contract_and_taxservice_credentials |
| `reviewer_name` | Sam-delegated development research review; CPA/legal/SRC approval still required |
| `src_reference_urls` | https://www.arlis.am/en/acts/205620, https://e-invoice.taxservice.am/, https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl, docs/odoo-armenia-tax-einvoice-review-package-latest.md, docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md |
| `src_schema_version` | blocked_pending_hayhashvapah_api_adapter_or_exact_mcp_and_taxservice_contract; private HayHashvapah MAX API app discovered, public WSDL/user-guide references are recorded for review only |
| `vat_rate_confirmed` | not_officially_confirmed; current VAT rows are selected for CPA review only and remain metadata-only pending ARLIS/SRC review |

## Research Sources

| Source | Finding |
| --- | --- |
| [Tax Code of the Republic of Armenia](https://www.arlis.am/en/acts/205620) | Official Armenian tax code source for tax relations, taxes, fees, tax rates, calculation, payment, and liabilities. |
| [Armenian Tax Service e-invoice portal](https://e-invoice.taxservice.am/) | Official e-invoice portal for issuing tax invoices and related electronic books. |
| [Armenian Tax Service invoiceService WSDL](https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl) | Public SOAP WSDL/schema reference for Armenian Tax Service invoice service review. |
| [Odoo 19 fiscal localizations](https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html) | Odoo fiscal localizations are country-specific add-ons related mainly to Accounting and adjacent apps. |
| [Local tax/e-invoice review package](docs/odoo-armenia-tax-einvoice-review-package-latest.md) | Local review package has 11 metadata-only mapping rows; all remain CPA/SRC review-gated. |
| [Local HayHashvapah MCP connector catalog](docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md) | Odoo-side HayHashvapah MCP tool contracts are seeded disabled; private HayHashvapah MAX API app is discovered, but exact MCP/API adapter contract and Tax Service credentials remain blocked. |
| [Armosphera/A1-SMB-HH-HY-MAX](https://github.com/Armosphera/A1-SMB-HH-HY-MAX) | Authenticated private HayHashvapah MAX API source was found at ref 4f1dac9bf4763b267e07ef5a222fdff95a307d6e; no explicit MCP server entrypoint was found. |
| [SamStep74/A1-Localization-AM](https://github.com/SamStep74/A1-Localization-AM) | Public SamStep74 Armenian fiscal/e-invoice source lineage for comparison and test coverage, not a production approval source. |

## Owner Notes

Use these as Sam's researched recommended tax/e-invoice answers for development planning. They intentionally do not approve tax mapping rows, account-report implementation, Tax Service filing, e-invoice signing/submission, provider credentials, or production use. The safe next action is CPA/legal/SRC contract review only.

## Safety

- Development review only.
- Does not approve tax mappings, account reports, filings, or e-invoice submission.
- Does not connect to Tax Service, sign invoices, store credentials, or post journals.
- Does not clear CPA/SRC approval gates.

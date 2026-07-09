# Source Register

## Odoo / OCA

```yaml
- name: Odoo 19 External JSON-2 API
  url: https://www.odoo.com/documentation/19.0/developer/reference/external_api.html
  use: Odoo external integration direction

- name: Odoo 19 Translating Modules
  url: https://www.odoo.com/documentation/19.0/developer/howtos/translations.html
  use: .pot/.po module translation process

- name: Odoo CLI i18n export
  url: https://www.odoo.com/documentation/19.0/developer/reference/cli.html
  use: CLI translation export mechanics

- name: OCA Translate
  url: https://www.odoo-community.org/resources/translate
  use: OCA Weblate translation process

- name: OCA web migration 19.0 issue
  url: https://github.com/OCA/web/issues/3295
  use: web_responsive/web_refresher/web module status tracking

- name: OCA queue migration 19.0 issue
  url: https://github.com/OCA/queue/issues/831
  use: queue_job status tracking

- name: OCA reporting-engine issues
  url: https://github.com/OCA/reporting-engine/issues
  use: report_xlsx/status tracking
```

## MCP

```yaml
- name: Model Context Protocol transports
  url: https://modelcontextprotocol.io/specification/2025-11-25/basic/transports
  use: stdio and Streamable HTTP transport design

- name: Model Context Protocol basic protocol
  url: https://modelcontextprotocol.io/specification/2025-06-18/basic
  use: JSON-RPC, tools/resources/prompts protocol model
```

## Armenian official/legal sources

```yaml
- name: ARLIS N 39-Ն chart of accounts
  url: https://old.arlis.am/DocumentView.aspx?docid=222875
  use: official Armenian COA reference source

- name: ARLIS official legal acts system
  url: https://www.arlis.am/
  use: legislation source family for Legal RAG

- name: State Revenue Committee of Armenia
  url: https://www.src.am/en
  use: tax and customs legislation corpus

- name: Food Safety Inspection Body export requirements
  url: https://snund.am/en/page/evrvopakan-mivouthyvoun/246
  use: export documentation checklist examples

- name: National Single Window
  url: https://sw.gov.am/en
  use: import/transit/export permission documents

- name: Trade.gov.am service catalog
  url: https://trade.gov.am/
  use: export/import service catalog and permitting references
```

## Handling policy

All external source snapshots used for production import must be archived under `data/raw/` with a retrieval timestamp and hash. Parsed outputs must keep the source URL and source hash.

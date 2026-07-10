# Environment Matrix

Conclusion: development, staging, UAT and production must differ by configuration, not by untracked manual changes. Real credentials are never included in the repository.

| Environment | Purpose | Data | MCP real discovery | Odoo staging apply | Legal RAG | Notes |
|---|---|---|---|---|---|---|
| dev | local development | fixtures only | disabled | disabled | fixture/offline | safe for Codex and CI |
| lan-discovery | operator-run discovery inside LAN | redacted legacy structure | explicitly approved | disabled | fixture/offline | artifacts stay local-only |
| staging | Odoo integration and UAT | anonymized or approved sample | optional read-only | preview only by default | indexed test corpus | no official accounting |
| uat | business validation | approved sample periods | read-only | controlled non-accounting apply after sign-off | reviewed corpus | finance tie-out required |
| production | live ERP/reporting | live business data | disabled unless incident-approved | controlled by release gate | governed corpus | backups and monitoring required |

## Required environment variables

Use `.env.example` as the template. Production values must be stored outside Git.

Additional v0.6 controls:

```text
A1_ENVIRONMENT=dev|lan-discovery|staging|uat|production
A1_ALLOWED_HOSTS=localhost,127.0.0.1
A1_PUBLIC_BASE_URL=https://a1.example.local
A1_TLS_REQUIRED=true
A1_AUDIT_LOG_DIR=/var/log/a1-suite
A1_BACKUP_DIR=/var/backups/a1-suite
A1_BACKUP_ENCRYPTION_REQUIRED=true
A1_STAGING_APPLY_APPROVED=false
A1_FINANCE_IMPORT_APPROVED=false
A1_LEGAL_RAG_SOURCE_FRESHNESS_DAYS=30
MCP_HTTP_AUTH_REQUIRED=true
```

## Configuration rules

- `LEGACY_ERP_REAL_DISCOVERY_APPROVED` must be false outside supervised local discovery.
- `LEGACY_ERP_WRITE_TOOLS_ENABLED` must remain false until a separate future project approval.
- `ODOO_STAGING_ENABLED` can be true only for staging/UAT after field-map approval.
- `A1_STAGING_APPLY_APPROVED` must be false in dev and lan-discovery.
- `A1_FINANCE_IMPORT_APPROVED` must be true only after finance import UAT.

# Environment Profile v0.6

## Conclusion

A1 Suite, built on Odoo Community 19 uses explicit environment profiles. Production must not inherit developer defaults, and MCP write-related flags remain disabled until a separate approval is recorded.

## Required profile files

- `.env.example` for developer placeholders.
- `packaging/profiles/.env.production.example` for production placeholders.
- Real `.env` files must be outside Git.

## Mandatory production variables

| Variable | Purpose | Production rule |
|---|---|---|
| `A1_ENV` | Environment name | Must be `production` for production |
| `A1_PUBLIC_BASE_URL` | External user URL | Must use HTTPS unless isolated lab |
| `POSTGRES_PASSWORD` | Database credential | Must not be placeholder in real deployment |
| `ODOO_API_KEY` | Odoo API credential | Must not be placeholder in real deployment |
| `LEGACY_ERP_REAL_DISCOVERY_APPROVED` | Live discovery gate | Default false |
| `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED` | Browser automation gate | Default false |
| `A1_MCP_WRITE_TOOLS_ENABLED` | MCP write gate | Default false |
| `ODOO_STAGING_ENABLED` | Odoo staging gate | Default false until UAT |
| `ODOO_APPLY_ENABLED` | Odoo apply gate | Default false until signed approval |
| `A1_LEGAL_RAG_REQUIRE_CITATIONS` | Legal answer safety | Must be true |
| `A1_SECURITY_REQUIRE_TLS` | Transport security | Must be true for production |

## Validation

Run:

```bash
python3 scripts/validate_env_profile.py packaging/profiles/.env.production.example --profile production --template
```

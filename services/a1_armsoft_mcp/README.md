# A1 Armsoft Mirror MCP 0.1.0

**Status:** owner-only local post-v1.0.0 development candidate

**License:** LGPL-3.0-only

This service exposes seven curated tools over an already validated local mirror:

- `a1.armsoft.sync_status`
- `a1.armsoft.sync_now`
- `a1.armsoft.trace_document`
- `a1.armsoft.supplier_balances`
- `a1.armsoft.trace_supplier`
- `a1.armsoft.reconcile`
- `a1.armsoft.unmapped_records`

When an operator configures both optional owner-only online application paths,
`sync_status` includes the durable queue state and latest non-publishing cycle,
while `unmapped_records` includes the cycle's bounded diagnostics. The default
runtime leaves both paths empty and does not open or activate those stores. The
nested results never change SQL mirror publication state and cannot advance an
acquisition or production cursor.

`sync_now` only creates an idempotent durable request after explicit
confirmation. It never opens the source inline, approves a mapping, publishes
a failed run, or writes Armsoft/Odoo accounting data. The MCP transport is
stdio only. Network exposure, raw payloads, bulk MCP extraction, model access,
and Armsoft writes must all remain disabled.

The supplier tools expose only normalized, reconciled, bounded projections and
their exact source lineage; they do not expose unrestricted raw tables. The
sibling Unix-domain gateway serves the same owner-only Odoo drill-down, binds
each request to the authenticated Odoo actor, an explicit owner-user allowlist,
the exact company, and the kernel-reported UID of the dedicated Odoo service
account. This prevents another Unix-socket group member from spoofing an
allowlisted Odoo user ID. The gateway limits request/response sizes and records
value-safe append-only audit events for allowed and denied requests. It is not
an IP service.

The Unix gateway also serves two Odoo-only onboarding actions:
`source_mode_status` and `request_source_mode`. They are deliberately not MCP
tools. The request action is explicit, idempotent, and append-only; it cannot
store credentials, rewrite a profile, activate a connector, or switch source
modes. Customer profile provisioning and activation remain separate operator
workflows with their own certification evidence.

A document number that belongs to more than one exact source document is
rejected as ambiguous, including when those documents are linked. The owner can
retry with the exact Armsoft `fISN`; a human-readable number is never treated as
a unique source identity.

Run MCP on demand:

```sh
PYTHONPATH=connectors/a1_armsoft_mirror:services/a1_armsoft_mcp \
  python3 -m a1_armsoft_mcp
```

Run the Odoo Unix gateway through the hardened systemd unit in
`packaging/systemd/a1-suite-armsoft-gateway.service`. A separate signed
customer/version release tuple is required before production activation. The
worker verifies that tuple with a separately configured trusted Ed25519 public
key and rejects hash-only placeholders or engineering-only Linux receipts.

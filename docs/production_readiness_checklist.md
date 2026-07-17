# Production Readiness Checklist

Conclusion: production readiness for A1 Suite, built on Odoo Community 19 requires more than starting Odoo. The package must prove repeatable deployment, controlled add-on selection, import-only finance behavior, safe MCP configuration, backups, restore drills, Armenian localization review and legal-source citation governance.

## 1. Infrastructure readiness

- [ ] Production host or VM is sized and documented.
- [ ] Operating system is supported by the deployment team.
- [ ] PostgreSQL version meets the Odoo 19 minimum requirement.
- [ ] Odoo filestore is on persistent storage.
- [ ] Logs are retained and rotated.
- [ ] NTP/time sync is enabled.
- [ ] Disk alerts are configured.
- [ ] System metrics are available for CPU, RAM, disk, database and worker queues.

## 2. Odoo readiness

- [x] Odoo 19 Community source/build is pinned and its exact corresponding source validates offline.
- [ ] A1 add-on path is pinned.
- [ ] OCA add-ons are pinned by repository and commit.
- [ ] Demo data is disabled for production.
- [ ] Master secret is not the default placeholder.
- [ ] Proxy mode is configured only behind trusted reverse proxy.
- [ ] Admin account is renamed or protected.
- [ ] User groups for finance/import/security are reviewed.

## 3. Import-only finance readiness

- [ ] Armenian Software/Armsoft or the approved accounting system remains source of truth.
- [ ] Odoo accounting posting is blocked for normal users.
- [ ] Daily journal import source format is agreed.
- [ ] Balanced import fixture passes.
- [ ] Unbalanced import fixture fails.
- [ ] Duplicate file hash fixture fails.
- [ ] Missing account mapping fixture is quarantined.
- [ ] Reporting ledger is immutable after import.
- [ ] Trial balance tie-out evidence is stored.

## 4. Legacy ERP MCP readiness

- [ ] MCP runs locally through stdio or localhost/private network only.
- [ ] Real discovery is disabled by default.
- [ ] Browser automation is disabled by default.
- [ ] Service account has least privilege.
- [ ] Redacted discovery artifact is reviewed manually.
- [ ] Field map is approved one field at a time.
- [ ] Accounting targets are denied in staging payloads.
- [ ] Audit log path is configured.

## 5. Legal RAG readiness

- [ ] Source registry is approved.
- [ ] ARLIS source status is captured.
- [ ] SRC tax/customs sources are registered.
- [ ] Export documentation sources are registered.
- [ ] Citation validator is active.
- [ ] Outdated or repealed source warning is active.
- [ ] Legal-answer disclaimer is present.
- [ ] Refresh schedule is documented.

## 6. Localization readiness

- [ ] Armenian language code decision is recorded.
- [ ] Odoo/OCA Weblate baseline is checked.
- [ ] A1 fallback translation pack is generated for missing strings.
- [ ] Critical terms are reviewed by a native Armenian reviewer.
- [ ] Financial/reporting terms are reviewed by finance.
- [ ] `.po` placeholder checks pass.
- [ ] Armenian UI smoke test is complete.

## 7. Release readiness

- [ ] `bash scripts/test.sh` passes.
- [ ] `python3 scripts/validate_control_pack.py .` passes.
- [ ] `python3 scripts/check_no_secrets.py .` passes.
- [ ] Release manifest is generated.
- [x] `python3 scripts/validate_source_pins.py --production` passes with exact Python, Node, OCA, image and Odoo source locks.
- [ ] The deterministic source distribution validates with `--require-production-ready`.
- [x] Odoo Community 19 corresponding-source lock is present and bound to the exact runtime image.
- [ ] OCA and vendored dependency source archives, SBOM, license inventory and checksums ship in the same bundle.
- [ ] The signed release tuple binds the bundle SHA-256 and compatibility tuple.
- [ ] Backup is created before release.
- [ ] Restore drill passes before go-live.
- [ ] Rollback plan is documented.
- [ ] Business owner signs UAT gate.

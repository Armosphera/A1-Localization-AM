# A1 Suite Handoff

## 0. Current session handoff

- Canonical product identity: **A1 Suite, built on Odoo Community 19**.
- Immutable v1.0.0 pilot baseline: GO and unchanged.
- Expanded development graph: promotion state is assessed at read time; it is not covered by the historical GO. Run `python3 scripts/a1_release_tuple.py validate` and `python3 scripts/a1_promotion_attestation.py validate`.
- Owner promotion review: assessed through the signed tuple at read time; all non-owner production gates remain independent.
- Detached promotion attestation: assessed at read time; production approval remains independent.
- Native Linux production-site certification: the one-input fail-closed certifier is ready; run `make a1-linux-production-certify A1_LINUX_BACKUP_DIR=/secure/path/to/actual-backup` on the deployed native Linux target. The actual-site receipt remains mandatory.
- Exact translation graph: 32,105/32,105, H2 complete; 11,691 decisions cover 15,523 occurrences and pending is zero.
- Default profile: 20 A1 modules and 14 OCA modules; the marketplace registry fully admits 2 popular free apps, holds 2, rejects 27, and dispositions all 20 modules in the current ranked snapshot.
- Official ARLIS COA: H3 complete; 961 exact rows, 19 source-corroborated changes, and 11 anomaly dispositions are hash-bound in the promoted reference seed; native Odoo accounting remains unauthorized.
- Work with concurrent changes in place. Never reset, rewrite historical release evidence, read customer payloads for a status refresh, or push without owner instruction.

## Authoritative status surfaces

- `docs/CURRENT_COMPLETION_AUDIT.md`: requirement-by-requirement status and blockers.
- `PARITY.md`: concise product parity decisions.
- `GATES.md`: fail-closed promotion gates.
- `docs/oca_parity_matrix.md`: detailed OCA and custom-module decisions.
- `docs/odoo_apps_marketplace_admission.md`: popular free-app discovery and fail-closed admission decisions.
- `i18n/coverage.json`: exact installed-graph translation evidence.
- `data/evidence/product_languages/product_language_baseline_v1.json`: exact Armenian/English/Russian baseline evidence.

## Verification order

```bash
python3 scripts/generate_current_completion_audit.py --check
python3 scripts/validate_product_identity.py --root .
python3 scripts/validate_marketplace_admission.py
python3 scripts/exact_translation_graph.py validate --root . --allow-incomplete
python3 scripts/product_language_baseline.py validate
python3 scripts/apply_translation_h2_receipt.py check
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_arlis_coa_full_candidate.py tests/test_arlis_coa_h3_packet.py tests/test_arlis_coa_h3_review_workbook.py tests/test_coa_upgrade_migration.py tests/test_promote_arlis_coa.py
python3 scripts/validate_copilot_linux.py
python3 scripts/validate_bank_linux.py
make a1-linux-release-validate
python3 scripts/validate_whatsapp_bridge.py
python3 scripts/validate_whatsapp_linux.py
python3 scripts/sync_a1_hy_catalogs.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_current_completion_audit.py tests/test_product_identity.py tests/test_validate_translations.py
make test
```

Run disposable Odoo clean-install and clone-upgrade gates only when preparing an exact clean promotion candidate. Optional customer connectors and providers require their own signed activation evidence.

## Remaining release holds

- Current signed release tuple: assessed at read time — run `python3 scripts/a1_release_tuple.py validate`.
- Detached exact-candidate promotion attestation: assessed at read time — run `python3 scripts/a1_promotion_attestation.py validate`.
- Customer-bound native Linux/ODBC evidence and a signed tuple for the Armsoft mirror; the generic value-free Armsoft matrix already passes both supported architectures.
- Voice STT consented Armenian business-language quality certification and a signed deployment tuple; both supported Linux architectures currently pass only the non-promoting model-load candidate gate.
- Natural Eastern Armenian TTS now has an exact no-fallback runtime candidate that passes model-load synthesis on Linux amd64 and arm64 plus a 12-case business listening packet, but no production default; training-data/commercial rights, completed native listening, finance-number pronunciation, real streaming first-audio latency, provider/customer activation, and a signed successor tuple remain mandatory.
- Armsoft online API/hybrid customer policy and route evidence, complete dual-source reconciliation, signed production activation, production cursor, scheduler activation, and per-customer certification.
- Ameriabank agreement/sandbox, customer-native execution of the packaged deny-by-default network runner on amd64/arm64, secret-store, customer reconciliation, and provider-tuple controls; the generic provider-off Linux matrix and explicit sandbox runner implementation already pass.
- Telegram exact bot registration, sender/privacy review, customer-native Linux, bounded egress, sidecar and secret-store certification, rollback, and optional model/voice evidence; the signed certifier and systemd preflight are implemented, but no customer receipt or provider activation exists.
- WhatsApp Business registration, sender/privacy review, customer-site Linux and egress evidence, exact component release tuple, private credentials, and customer-bound Ed25519 production activation; the generic model-off Linux matrix already passes both architectures.
- Community copilot commercial corpus rights, reviewed production corpus, native customer-site evidence, expert review, a >=100-case production evaluation, exact customer policy, provider tuple, and scoped owner activation. The fail-closed Ed25519 certifier and systemd preflight are implemented but no production receipt exists; the exact ATE-2 snapshot, candidate Linux runs, retrieval-only implementation, 51-case development benchmark, protected acquisition contract, immutable corpus contract, and generic model-off Linux matrix already pass.

# A1 Suite Handoff

## 0. Current session handoff

- Canonical product identity: **A1 Suite, built on Odoo Community 19**.
- Immutable v1.0.0 pilot baseline: GO and unchanged.
- Expanded development graph: **HOLD**; it is not covered by the historical GO.
- Exact translation graph: 31,907/31,907, H2 complete; 9,504 decisions cover 12,036 occurrences and pending is zero.
- Default profile: 20 A1 modules and 14 OCA modules; optional and held items remain explicit.
- Official ARLIS COA extraction: 961 source rows / 959 unique codes / 11 source-review items; the versioned addon migration binds existing installations to the exact source hash, while H3 promotion remains blocked.
- Work with concurrent changes in place. Never reset, rewrite historical release evidence, read customer payloads for a status refresh, or push without owner instruction.

## Authoritative status surfaces

- `docs/CURRENT_COMPLETION_AUDIT.md`: requirement-by-requirement status and blockers.
- `PARITY.md`: concise product parity decisions.
- `GATES.md`: fail-closed promotion gates.
- `docs/oca_parity_matrix.md`: detailed OCA and custom-module decisions.
- `i18n/coverage.json`: exact installed-graph translation evidence.

## Verification order

```bash
python3 scripts/generate_current_completion_audit.py --check
python3 scripts/validate_product_identity.py --root .
python3 scripts/exact_translation_graph.py validate --root . --allow-incomplete
python3 scripts/apply_translation_h2_receipt.py check
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_arlis_coa_full_candidate.py tests/test_coa_upgrade_migration.py tests/test_promote_arlis_coa.py
python3 scripts/validate_copilot_linux.py
python3 scripts/validate_whatsapp_bridge.py
python3 scripts/validate_whatsapp_linux.py
python3 scripts/sync_a1_hy_catalogs.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_current_completion_audit.py tests/test_product_identity.py tests/test_validate_translations.py
make test
```

Run disposable Odoo clean-install and clone-upgrade gates only when preparing an exact clean promotion candidate. Optional customer connectors and providers require their own signed activation evidence.

## Remaining owner-visible holds

- Current signed release tuple: present and subject to the fail-closed tuple validator.
- Full 961-row ARLIS COA finance review, including 11 exact source-anomaly dispositions and signed seed promotion.
- Customer-bound native Linux/ODBC evidence and signed tuples for Armsoft mirror and voice STT; the generic value-free Armsoft matrix already passes both supported architectures.
- Armsoft online API/hybrid journal-line projection, complete reconciliation, scheduler activation, and per-customer certification.
- Ameriabank agreement and sandbox controls; Telegram bot/customer activation evidence.
- WhatsApp Business registration, sender/privacy review, customer-site Linux and egress evidence, exact release tuple, private credentials, and customer-bound Ed25519 production activation; the generic model-off Linux matrix already passes both architectures.
- Community copilot production corpus, legal-answer evaluation, customer policy, and signed provider tuple; the generic model-off Linux matrix already passes both architectures.

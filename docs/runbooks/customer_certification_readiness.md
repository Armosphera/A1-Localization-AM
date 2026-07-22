# Customer certification readiness

The readiness doctor gives an operator one bounded view of the signed A1
distribution and the Armsoft, bank, Telegram, WhatsApp, Copilot, and voice
engineering candidates. It does not read customer evidence, contact a provider,
or issue an activation receipt.

Run the complete production-oriented report:

```bash
python3 scripts/customer_readiness.py --output /tmp/a1-readiness.json
```

Exit code `2` means the engineering checks passed but signed external evidence
is still required. Exit code `1` means an engineering validator failed. For CI
or development verification, use `--engineering-only`; it returns `0` only
when every selected engineering check passes.

```bash
python3 scripts/customer_readiness.py --engineering-only --component armsoft
```

The tracked contract can select only hardcoded check identifiers. It cannot
provide executable commands or arguments. Validators run without inherited
credentials, with bounded output and no network operation. A reported
engineering `PASS` never means production approval. Follow each component's
`next_action` and use its existing signed certifier to validate private customer
or provider evidence.

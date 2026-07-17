# A1 Read-Only Bank Connector Contract

This package validates the private onboarding receipt required before a
completed A1 bank sandbox candidate may enter release review. It does not
contact a bank, load a credential, start a listener, initiate a payment, or
enable production.

The current Ameriabank Business API remains blocked because its account-data
endpoint, schema, authentication contract, and sandbox are bank-supplied rather
than public. The receipt binds those exact materials to a GET-only path
allowlist, bounded runtime controls, an owner-controlled secret-store reference,
and sandbox reconciliation evidence.

Validate a private mode-0600 canonical receipt with:

```bash
PYTHONPATH=connectors/a1_bank_readonly \
  python3 -m a1_bank_readonly validate-onboarding \
  --receipt /absolute/private/path/ameriabank-onboarding.json
```

Output is value-free. A passing receipt means only that the exact bank contract,
signed sandbox launcher, secret-store receipt, and sandbox reconciliation
evidence form a coherent candidate. It never enables customer production.

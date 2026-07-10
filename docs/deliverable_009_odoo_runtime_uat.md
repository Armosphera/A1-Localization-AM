# Deliverable 009 — Odoo Runtime/UAT Pack

## Conclusion

v0.9 turns the previous static Odoo install harness into a controlled runtime/UAT evidence workflow. It is still offline/LAN-safe by default: it does not call the legacy ERP, does not contain real credentials, and does not enable Odoo accounting write workflows.

## Scope

The package adds:

- a disposable Odoo 19 Community runtime UAT Docker Compose profile;
- a runtime UAT matrix;
- log parser and evidence manifest validator;
- sample runtime evidence for offline CI;
- runbooks for first real Odoo registry install and post-install test execution;
- a troubleshooting catalog for registry, XML, dependency and ACL errors.

## Runtime path

```text
static addon lint
→ disposable Odoo 19 runtime
→ install A1 modules in controlled order
→ execute post-install tests tagged a1_install
→ collect logs
→ parse errors/warnings
→ validate evidence manifest
→ approve fixes or block release
```

## Non-negotiable guards

- no live connection to `172.16.10.111`;
- no real secrets in evidence;
- no Odoo Enterprise source code;
- no accounting write targets from the legacy bridge;
- no public service exposure by default;
- no production database in runtime UAT.

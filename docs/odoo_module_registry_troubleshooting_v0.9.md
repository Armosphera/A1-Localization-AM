# Odoo Registry Troubleshooting v0.9

## Dependency errors

Symptoms: `ModuleNotFoundError`, `ImportError`, missing Python library.

Action: add dependency to `requirements.txt`, update runtime image profile, rerun static lint and runtime UAT.

## XML/view errors

Symptoms: `ParseError`, `External ID not found`, invalid action/view field.

Action: check manifest data order, XML IDs, view inheritance and security group references.

## Security/ACL errors

Symptoms: `AccessError`, `ir.model.access`, model access denied.

Action: verify `a1_security_lockdown`, group implied IDs and read-only finance permissions.

## Finance guard errors

Symptoms: blocked create/write/unlink on finance ledger or blocked accounting staging model.

Action: do not bypass. Confirm the attempted operation is not required for import-only reporting. If a legitimate importer path is needed, use explicit importer context and audit.

## Registry load failures

Symptoms: `Failed to load registry`, `Modules loading failed`, repeated rollback.

Action: read the earliest traceback, not the final rollback. Run:

```bash
python3 scripts/static_odoo_addon_lint.py --root .
python3 scripts/parse_odoo_runtime_logs.py data/evidence/runtime/<run>/docker-compose.full.log
```

# Runtime UAT Evidence Example v0.9

Sample evidence is stored in:

```text
data/evidence/sample_v0.9/
```

It is not a real Odoo run. It exists so CI and Codex can validate the evidence schema and log parser without Docker.

Validate the sample:

```bash
python3 scripts/parse_odoo_runtime_logs.py data/evidence/sample_v0.9/docker-compose.full.log --json-out /tmp/runtime_log_parse.json
python3 scripts/validate_runtime_evidence.py data/evidence/sample_v0.9/runtime_evidence_manifest.json
```

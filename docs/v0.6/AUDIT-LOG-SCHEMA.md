# A1 Suite — Audit Log Schema (v0.6)

**Status:** Active for v0.6. Defines the wire format of every audit event
emitted by the two MCP servers.

**Emission point:** `process.stderr` as a single line of JSON, prefixed with
`[audit] `. The local agent captures stderr into a rolling log file
(`data/audit/<mcp>-<YYYY-MM-DD>.jsonl`).

**Why stderr, not stdout:** stdout is the MCP transport. Writing audit
events to stdout would corrupt the JSON-RPC stream.

---

## 1. Wire format

Every line on stderr matches this shape:

```
[audit] {"ts":"2026-07-09T18:42:11.418Z","mcp":"a1-legacy-erp-mcp","tool":"legacy.search_partner","role":"viewer","status":"success","inputHash":"<sha256-hex>","durationMs":312,"caller":"agent-llm"}
```

For blocked calls:

```
[audit] {"ts":"2026-07-09T18:42:11.418Z","mcp":"a1-legacy-erp-mcp","tool":"legacy.apply_records","role":"viewer","status":"blocked","inputHash":"<sha256-hex>","durationMs":0,"decisionReason":"write_tool_blocked","caller":"agent-llm"}
```

For errored calls:

```
[audit] {"ts":"2026-07-09T18:42:11.418Z","mcp":"a1-legal-rag-mcp","tool":"legal.answer","role":"viewer","status":"error","inputHash":"<sha256-hex>","durationMs":48,"message":"Legal answer refused: no citations found","caller":"agent-llm"}
```

The `message` field is **redacted** by `audit.redactText` before emission
(see `docs/v0.6/SECRETS-REDACTION.md`).

---

## 2. Field reference

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `ts` | string (ISO-8601 with ms, `Z`) | yes | Emission time in UTC. |
| `mcp` | enum: `a1-legacy-erp-mcp` \| `a1-legal-rag-mcp` | yes | Which MCP emitted the event. |
| `tool` | string | yes | Registered tool name (e.g. `legacy.search_partner`, `legal.answer`). For pre-dispatch `blocked` events where the tool is rejected before any handler runs, this is the tool name the caller attempted. |
| `role` | enum: `viewer` \| `operator` \| `admin` | yes | Caller's role. Default `viewer`. See `docs/v0.6/TOOL-ALLOWLIST.md`. |
| `status` | enum: `started` \| `success` \| `error` \| `blocked` | yes | Lifecycle stage. |
| `inputHash` | string (hex SHA-256, 64 chars) | yes | SHA-256 of the canonicalised input JSON. Never the raw input. |
| `durationMs` | integer | yes for `success` / `error` | Wall-clock duration of the handler. `0` for `blocked`. |
| `decisionReason` | string | required when `status=blocked` | Why the call was blocked. Stable codes: `write_tool_blocked`, `role_not_allowed`, `staging_disabled`, `api_key_unset`, `real_discovery_unapproved`, `transport_not_allowed`. |
| `message` | string | required when `status=error`, optional otherwise | Error message, already passed through `audit.redactText`. |
| `caller` | string | yes | Free-form caller identity. The agent sends its declared name in the MCP `clientInfo` at startup; the MCP captures it once and reuses. Defaults to `unknown`. |

---

## 3. Canonicalisation for `inputHash`

The `inputHash` is computed over the JSON-canonical form of the input:

1. `JSON.stringify(input)` with **sorted keys** at every level.
2. UTF-8 encoded.
3. SHA-256.
4. Hex-encoded (lowercase).

This makes hashes stable across runs regardless of key ordering. The function
lives in `mcp/*/src/audit.ts#stableHash`.

```ts
import { createHash } from 'node:crypto';

export function stableHash(input: unknown): string {
  const sorted = JSON.stringify(input ?? {}, Object.keys((input as Record<string, unknown>) ?? {}).sort());
  return createHash('sha256').update(sorted).digest('hex');
}
```

The Python mirror in `tests/test_mcp_security.py` uses the same algorithm
and asserts that two semantically equal inputs produce equal hashes.

---

## 4. Status lifecycle

```
caller → MCP        ┌── status=blocked  (decisionReason set)
                    │
                    ▼
                status=started
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
   status=success  status=error  status=blocked (mid-flight approval denied)
```

- A `blocked` event has `durationMs=0` and a `decisionReason`.
- A `started` event is always paired with one of `success` / `error` /
  `blocked` (mid-flight). The pair forms one logical audit record for the
  caller; the operator's log shipper can pair them by `(mcp, tool,
  inputHash, ts window)`.
- A successful call that returns no body still emits `status=success`.

---

## 5. Storage and retention

- Local storage: `data/audit/<mcp>-<YYYY-MM-DD>.jsonl`, one file per UTC day.
  File mode `0600`, owner = the user running the MCP.
- Rotation: roll at midnight UTC. Keep 30 days locally.
- Shipper: optional. The MCP does not ship logs anywhere. The operator's
  log shipper (Filebeat, Promtail, etc.) reads the rolling files.
- Retention: minimum 30 days local. Long-term retention is the operator's
  policy and is out of scope for v0.6.

---

## 6. Reading the audit log

The CI smoke (`tests/test_mcp_security.py`) reads the MCP source and asserts
the audit emission shape:

- `[audit] ` prefix is present.
- The JSON contains all required fields.
- `inputHash` is hex SHA-256, 64 chars.
- `message` is passed through `redactText` (boundary test).
- `decisionReason` is set for every `blocked` event.

A sample fixture for the audit shape lives at
`tests/fixtures/audit/sample_audit.jsonl`. The smoke loads it and asserts
each line conforms.

---

## 7. What v0.6 does NOT cover

- Audit log signing / hash chain → v0.6 Production Pack.
- Per-call rate-limit metrics → v0.6 Production Pack.
- SIEM integration → operator choice, not v0.6 scope.
- Anonymisation / pseudonymisation of `caller` → v0.6 UAT Pack.

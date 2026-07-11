# A1 Suite — Secrets Redaction Reference (v0.6)

**Status:** Active for v0.6. The single source of truth for which strings
get redacted, where, and how to test it.

**Two layers of redaction:**

1. **`audit.redactText`** — runs on the `message` field of every audit event
   before it leaves the MCP. Lives in `mcp/*/src/audit.ts`.
2. **`security.redactString` / `security.redactObject`** — runs on tool
   results before they cross the MCP boundary to the agent. Lives in
   `mcp/*/src/security/redaction.ts`.

The two layers cover overlapping but distinct surfaces. A pattern missed by
one is caught by the other.

---

## 1. Patterns — secret key names

The following regex patterns match **object keys** whose values are
redacted unconditionally. Match is case-insensitive.

```
/password/i
/pass/i
/token/i
/cookie/i
/viewstate/i
/eventvalidation/i
/authorization/i
```

Any object property whose name matches one of these is replaced with the
string `***REDACTED***` before the object leaves the MCP.

The `pass` pattern is intentionally broad to catch `passPhrase`,
`passCode`, etc. False positives (e.g. a field literally named `passage`
in a document title) are acceptable — over-redaction is the safe failure
mode.

---

## 2. Patterns — secret values in strings

The following patterns are applied **inside string values**:

### 2.1 Query-string and form-style assignments

```
(password|pass|token|cookie|authorization)=([^&\s]+)
```

Replace with `$1=***REDACTED***`. Matches:

- URL query strings: `?password=secret123&user=alice` →
  `?password=***REDACTED***&user=alice`
- Form-encoded bodies: `password=secret123&token=abc` →
  `password=***REDACTED***&token=***REDACTED***`

### 2.2 ASP.NET WebForms payloads

```
(__VIEWSTATE|__EVENTVALIDATION)"?\s+value="[^"]*"
```

Replace with `$1" value="***REDACTED***"`. Matches the embedded
`<input type="hidden" name="__VIEWSTATE" value="..." />` payloads that
ASP.NET WebForms pages use for state.

### 2.3 Bearer / Basic auth headers

The key `authorization` (case-insensitive) is in §1, so a
`{ "Authorization": "Bearer abc123" }` object is fully redacted to
`{ "Authorization": "***REDACTED***" }`. The string-replacement rules in
§2.1 cover the bare header line if it appears as a raw string.

---

## 3. Patterns — audit-message redaction

`audit.redactText` runs on the `message` field only. It applies two passes:

1. Replace any substring matching
   `/(password|passwd|pwd|viewstate|eventvalidation|cookie|token)/gi` with
   the word `redacted`. This catches both standalone mentions
   (`"password"`) and embedded mentions (`"the password field"`).
2. Apply the §2.1 query-string rule.

`message` is the **only** field redacted by `audit.redactText`. The
`inputHash` is the SHA-256 of the canonicalised input, which by definition
never contains the plaintext input — so the hash itself is safe.

---

## 4. What is NOT redacted (intentional)

These are **deliberately not** redacted. They are useful diagnostic
information and do not, by themselves, grant access.

- `mcp` name, `tool` name, `role`, `status`, `durationMs`, `caller`.
- Timestamps.
- Host names (`odooUrl`, `legacyUrl`) — host names are not credentials.
  They are operator-visible configuration and may be needed for debugging.
- Database name (`odooDatabase`) — same.
- Counts and sizes (`recordCount`, `score`, `citation_count`).
- Public URLs (`sourceUrl` in legal documents) — these are public sources.
- Non-secret metadata (`retrievedAt`, `status: "active_index"`).

If you find a case where one of these leaks a secret (e.g. an `odooUrl`
that embeds an API key as a query parameter), the right fix is to scrub
the URL at config-load time, not to broaden the redaction regex.

---

## 5. Boundary tests

The CI smoke `tests/test_mcp_security.py` exercises the following
boundary cases. Each test loads the MCP source and asserts the expected
redaction behaviour using a Python port of the redaction algorithm that
must stay in sync with the TS implementation.

| Test | Input | Expected output |
|------|-------|-----------------|
| `test_redact_query_string_password` | `?password=secret&user=alice` | `?password=***REDACTED***&user=alice` |
| `test_redact_query_string_token` | `?token=abc&x=1` | `?token=***REDACTED***&x=1` |
| `test_redact_viewstate_value` | `__VIEWSTATE" value="dDwxMjM0NTY3ODkw"` | `__VIEWSTATE" value="***REDACTED***"` |
| `test_redact_object_password_key` | `{ user: "alice", password: "secret" }` | `{ user: "alice", password: "***REDACTED***" }` |
| `test_redact_object_token_key` | `{ token: "abc", meta: { cookie: "x" } }` | `{ token: "***REDACTED***", meta: { cookie: "***REDACTED***" } }` |
| `test_redact_audit_message_password` | `"password mismatch on user alice"` | `"redacted mismatch on user alice"` |
| `test_redact_does_not_touch_host` | `{ odooUrl: "https://odoo.local:8069" }` | `{ odooUrl: "https://odoo.local:8069" }` (unchanged) |
| `test_redact_does_not_touch_public_url` | `{ sourceUrl: "https://arlis.am/acts/222875" }` | unchanged |
| `test_redact_inputhash_is_stable` | two `JSON.stringify`-with-sorted-keys of the same input | equal SHA-256 hex |

The TS vitest unit tests mirror these boundary cases in
`mcp/*/tests/redaction.test.ts` for when vitest is installed.

---

## 6. Sample fixture

The audit-shape fixture at `tests/fixtures/audit/sample_audit.jsonl`
contains one line per status (`started`, `success`, `error`, `blocked`).
The `message` field on the `error` line is a redacted string; the
boundary test asserts that the raw string `secret` does not appear
anywhere in the file.

---

## 7. What v0.6 does NOT cover

- TLS-level redaction (e.g. secrets in transit) — that's TLS, not the
  MCP's job.
- Persistent secret scanning of stored data — that's a production pack
  concern (`scripts/check_no_secrets.py` already does this for the repo).
- DLP integration with the agent runtime — out of scope; the agent is
  trusted to follow the model.
- Pattern coverage for non-Latin-script secret formats (e.g. Armenian
  ViewState encoding edge cases) — known gap, deferred to production pack.

# ADR-003: MCP is local-first

## Status
Accepted.

## Decision
A1 MCP servers default to stdio transport. HTTP transport is optional and must bind to localhost/private network only until security review.

## Consequences
- No public MCP exposure templates are enabled by default.
- Write-capable tools require explicit env flags and/or approval gates.
- Tool policy is machine-validated in CI.

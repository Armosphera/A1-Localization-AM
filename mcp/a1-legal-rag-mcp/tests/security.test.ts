import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { redactString, redactObject } from '../src/security/redaction.js';
import { assertReadOnlyTool, assertRoleAllowed, isWriteTool, listAllowedTools } from '../src/security/allowlist.js';
import { loadConfig, redactConfig } from '../src/config.js';

describe('string redaction (Legal RAG parity)', () => {
  it('redacts password in query strings', () => {
    expect(redactString('?password=secret123&user=alice')).toBe('?password=***REDACTED***&user=alice');
  });
  it('redacts token in query strings', () => {
    expect(redactString('?token=abc&x=1')).toBe('?token=***REDACTED***&x=1');
  });
  it('redacts ASP.NET ViewState payloads', () => {
    expect(redactString('__VIEWSTATE" value="dDwxMjM0NTY3ODkw"')).toBe('__VIEWSTATE" value="***REDACTED***"');
  });
  it('does not touch host or public URL strings', () => {
    expect(redactString('https://odoo.local:8069')).toBe('https://odoo.local:8069');
    expect(redactString('https://arlis.am/acts/222875')).toBe('https://arlis.am/acts/222875');
  });
});

describe('object redaction (Legal RAG parity)', () => {
  it('redacts by key name (password, token, cookie)', () => {
    const out = redactObject({ user: 'alice', password: 'secret', token: 'abc', nested: { cookie: 'x' } });
    expect(out).toEqual({ user: 'alice', password: '***REDACTED***', token: '***REDACTED***', nested: { cookie: '***REDACTED***' } });
  });
  it('does not redact non-sensitive keys', () => {
    expect(redactObject({ sourceUrl: 'https://arlis.am/acts/222875', database: 'a1suite' })).toEqual({ sourceUrl: 'https://arlis.am/acts/222875', database: 'a1suite' });
  });
});

describe('write-tool guard', () => {
  it('treats apply/write/update/delete/destroy as write tools', () => {
    expect(isWriteTool('legal.write_source')).toBe(true);
    expect(isWriteTool('legal.update_doc')).toBe(true);
    expect(isWriteTool('legal.delete_doc')).toBe(true);
    expect(isWriteTool('legal.search')).toBe(false);
  });
  it('assertReadOnlyTool throws on write tool names', () => {
    expect(() => assertReadOnlyTool('legal.write_source')).toThrow(/write\/destructive/);
    expect(() => assertReadOnlyTool('legal.search')).not.toThrow();
  });
});

describe('role allowlist', () => {
  it('viewer can call all read tools', () => {
    expect(() => assertRoleAllowed('legal.search', 'viewer')).not.toThrow();
    expect(() => assertRoleAllowed('legal.answer', 'viewer')).not.toThrow();
    expect(() => assertRoleAllowed('legal.list_sources', 'viewer')).not.toThrow();
    expect(() => assertRoleAllowed('legal.discovery_status', 'viewer')).not.toThrow();
    expect(() => assertRoleAllowed('legal.config_redacted', 'viewer')).not.toThrow();
  });
  it('operator can also call read tools', () => {
    expect(() => assertRoleAllowed('legal.search', 'operator')).not.toThrow();
  });
  it('unregistered tool name is denied', () => {
    expect(() => assertRoleAllowed('legal.unknown_tool', 'admin')).toThrow(/not registered/);
  });
  it('listAllowedTools returns the right tools per role', () => {
    const viewer = listAllowedTools('viewer');
    expect(viewer).toContain('legal.search');
    expect(viewer).toContain('legal.answer');
    expect(viewer).toContain('legal.list_sources');
    expect(viewer).toContain('legal.discovery_status');
    expect(viewer).toContain('legal.config_redacted');
  });
});

describe('config load (Legal RAG)', () => {
  const originalEnv = { ...process.env };
  beforeEach(() => {
    // Clear only the keys we test.
    for (const k of ['A1_ROLE', 'MCP_TRANSPORT', 'A1_MCP_NETWORK_EXPOSED', 'A1_MCP_BIND_HOST', 'A1_LEGAL_RAG_CORPUS_MODE', 'A1_LEGAL_RAG_SYNTHETIC_FIXTURE_APPROVED']) {
      delete process.env[k];
    }
  });
  afterEach(() => {
    process.env = { ...originalEnv };
  });

  it('defaults to viewer / stdio / localhost', () => {
    const c = loadConfig();
    expect(c.role).toBe('viewer');
    expect(c.transport).toBe('stdio');
    expect(c.bindHost).toBe('127.0.0.1');
    expect(c.localStudioMode).toBe(true);
    expect(c.corpusMode).toBe('disabled');
    expect(c.syntheticFixtureApproved).toBe(false);
  });

  it('rejects invalid role', () => {
    process.env.A1_ROLE = 'superuser';
    expect(() => loadConfig()).toThrow(/A1_ROLE must be one of/);
  });

  it('rejects streamable_http without network exposed', () => {
    process.env.MCP_TRANSPORT = 'streamable_http';
    expect(() => loadConfig()).toThrow(/requires A1_MCP_NETWORK_EXPOSED=true/);
  });

  it('accepts streamable_http when network exposed', () => {
    process.env.MCP_TRANSPORT = 'streamable_http';
    process.env.A1_MCP_NETWORK_EXPOSED = 'true';
    const c = loadConfig();
    expect(c.transport).toBe('streamable_http');
    expect(c.networkExposed).toBe(true);
  });

  it('rejects non-localhost bind host without network exposed', () => {
    process.env.A1_MCP_BIND_HOST = '0.0.0.0';
    expect(() => loadConfig()).toThrow(/must remain 127.0.0.1\/localhost/);
  });

  it('redactConfig returns a copy with no secrets', () => {
    const c = loadConfig();
    const redacted = redactConfig(c);
    expect(redacted).toEqual(c);
  });

  it('requires explicit approval before loading synthetic fixtures', () => {
    process.env.A1_LEGAL_RAG_CORPUS_MODE = 'synthetic_fixture';
    expect(() => loadConfig()).toThrow(/explicit approval/);
    process.env.A1_LEGAL_RAG_SYNTHETIC_FIXTURE_APPROVED = 'true';
    expect(loadConfig().corpusMode).toBe('synthetic_fixture');
  });
});

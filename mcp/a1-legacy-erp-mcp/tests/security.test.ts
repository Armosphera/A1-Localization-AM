import { describe, expect, it } from 'vitest';
import { redactConfig } from '../src/config.js';
import type { LegacyConfig } from '../src/config.js';
import { redactString, redactObject } from '../src/security/redaction.js';
import { assertReadOnlyTool, assertRoleAllowed, isWriteTool, listAllowedTools } from '../src/security/allowlist.js';
import { assertOdooStagingAllowed } from '../src/security/approval.js';

function cfg(overrides: Partial<LegacyConfig> = {}): LegacyConfig {
  return {
    legacyUrl: 'http://example.local',
    legacyUser: 'Finance',
    legacyPassword: 'secret',
    adapter: 'mock',
    realDiscoveryApproved: false,
    browserAutomationEnabled: false,
    writeToolsEnabled: false,
    odooUrl: 'http://127.0.0.1:8069',
    odooDatabase: 'a1suite',
    odooApiKey: 'secret-api-key',
    odooStagingEnabled: false,
    bindHost: '127.0.0.1',
    port: 7411,
    role: 'viewer',
    transport: 'stdio',
    networkExposed: false,
    localStudioMode: true,
    caller: 'agent-llm',
    ...overrides,
  };
}

describe('config redaction', () => {
  it('does not expose legacy password or Odoo API key', () => {
    const redacted = redactConfig(cfg());
    expect(redacted.legacyPassword).toBe('***REDACTED***');
    expect(redacted.odooApiKey).toBe('***REDACTED***');
  });
});

describe('string redaction', () => {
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

describe('object redaction', () => {
  it('redacts by key name (password, token, cookie)', () => {
    const out = redactObject({ user: 'alice', password: 'secret', token: 'abc', nested: { cookie: 'x' } });
    expect(out).toEqual({ user: 'alice', password: '***REDACTED***', token: '***REDACTED***', nested: { cookie: '***REDACTED***' } });
  });
  it('does not redact non-sensitive keys', () => {
    expect(redactObject({ odooUrl: 'https://odoo.local:8069', database: 'a1suite' })).toEqual({ odooUrl: 'https://odoo.local:8069', database: 'a1suite' });
  });
});

describe('write-tool guard', () => {
  it('treats apply/write/update/delete/destroy as write tools', () => {
    expect(isWriteTool('legacy.apply_records')).toBe(true);
    expect(isWriteTool('legacy.write_record')).toBe(true);
    expect(isWriteTool('odoo.delete_batch')).toBe(true);
    expect(isWriteTool('legacy.search_partner')).toBe(false);
  });
  it('assertReadOnlyTool throws on write tool names', () => {
    expect(() => assertReadOnlyTool('legacy.apply_records')).toThrow(/write\/destructive/);
    expect(() => assertReadOnlyTool('legacy.search_partner')).not.toThrow();
  });
});

describe('role allowlist', () => {
  it('viewer cannot call staging tools', () => {
    expect(() => assertRoleAllowed('odoo.stage_records', 'viewer')).toThrow(/role "viewer" is not in the allowlist/);
  });
  it('operator can call staging tools', () => {
    expect(() => assertRoleAllowed('odoo.stage_records', 'operator')).not.toThrow();
  });
  it('viewer can call read tools', () => {
    expect(() => assertRoleAllowed('legacy.search_partner', 'viewer')).not.toThrow();
  });
  it('unregistered tool name is denied', () => {
    expect(() => assertRoleAllowed('legacy.unknown_tool', 'admin')).toThrow(/not registered/);
  });
  it('listAllowedTools returns the right tools per role', () => {
    const viewer = listAllowedTools('viewer');
    expect(viewer).toContain('legacy.search_partner');
    expect(viewer).not.toContain('odoo.stage_records');
    const operator = listAllowedTools('operator');
    expect(operator).toContain('odoo.stage_records');
  });
});

describe('Odoo staging approval gate', () => {
  it('throws when staging is disabled', () => {
    expect(() => assertOdooStagingAllowed(cfg({ odooStagingEnabled: false }))).toThrow(/staging is disabled/);
  });
  it('throws when api key is unset', () => {
    expect(() => assertOdooStagingAllowed(cfg({ odooStagingEnabled: true, odooApiKey: '' }))).toThrow(/not configured/);
  });
  it('throws when api key is the placeholder', () => {
    expect(() => assertOdooStagingAllowed(cfg({ odooStagingEnabled: true, odooApiKey: 'change_me' }))).toThrow(/not configured/);
  });
  it('passes when staging is enabled and api key is real', () => {
    expect(() => assertOdooStagingAllowed(cfg({ odooStagingEnabled: true, odooApiKey: 'real-key-xyz' }))).not.toThrow();
  });
});

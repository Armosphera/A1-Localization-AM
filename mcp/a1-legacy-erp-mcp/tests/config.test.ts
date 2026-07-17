import { describe, expect, it } from 'vitest';
import { redactConfig, type LegacyConfig } from '../src/config.js';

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
    caller: 'test',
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

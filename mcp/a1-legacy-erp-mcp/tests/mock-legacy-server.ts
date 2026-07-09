import { defaultFixture, MockAdapter } from '../src/adapters/MockAdapter.js';
import { AuditLogger } from '../src/audit.js';
import { loadConfig } from '../src/config.js';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { registerTools } from '../src/tools/index.js';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export interface MockLegacyServer {
  cfg: ReturnType<typeof loadConfig>;
  adapter: MockAdapter;
  audit: AuditLogger;
  server: McpServer;
  auditPath: string;
  tmpdir: string;
  cleanup: () => void;
}

/**
 * Set up a fully wired MockLegacyServer with the canonical v0.1 fixtures:
 *   - partner #42 named "Test Partner LLC"
 *   - product SKU-001
 *   - invoice INV-2026-001
 *   - fragment #5781982 → partner #42
 */
export function startMockLegacyServer(): MockLegacyServer {
  const dir = mkdtempSync(join(tmpdir(), 'a1-mcp-mock-'));
  const auditPath = join(dir, 'audit.log');

  const cfg = loadConfig({
    LEGACY_ERP_URL: 'http://127.0.0.1:0/mock',
    LEGACY_ERP_USER: 'a1mcp_ro',
    LEGACY_ERP_PASSWORD: 'test-pw',
    LEGACY_ERP_ADAPTER: 'mock',
    A1_MCP_TRANSPORT: 'stdio',
    A1_AUDIT_LOG_PATH: auditPath,
    NODE_ENV: 'test',
  });

  const adapter = new MockAdapter({ fixture: defaultFixture() });
  const audit = new AuditLogger({ path: auditPath, password: cfg.LEGACY_ERP_PASSWORD });
  const server = new McpServer({ name: 'a1-legacy-erp-mcp-mock', version: '0.1.0' });
  registerTools(server, adapter, { audit, password: cfg.LEGACY_ERP_PASSWORD });

  return {
    cfg,
    adapter,
    audit,
    server,
    auditPath,
    tmpdir: dir,
    cleanup: () => {
      try {
        rmSync(dir, { recursive: true, force: true });
      } catch {
        // ignore
      }
    },
  };
}
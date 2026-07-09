import { defaultFixture, MockAdapter } from '../src/adapters/MockAdapter.js';
import { AuditLogger } from '../src/audit.js';
import { loadConfig, type LegacyErpConfig } from '../src/config.js';
import { selectAdapter } from '../src/adapters/adapter-priority.js';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { registerTools } from '../src/tools/index.js';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

/**
 * Test fixture: builds a fully wired MCP server on top of a MockAdapter,
 * an AuditLogger pointed at a temp file, and a zod-validated config.
 */
export interface TestRig {
  cfg: LegacyErpConfig;
  adapter: MockAdapter;
  audit: AuditLogger;
  server: McpServer;
  tmpdir: string;
  auditPath: string;
  cleanup: () => void;
}

export function buildRig(opts?: { password?: string; adapterEnvValue?: string }): TestRig {
  const dir = mkdtempSync(join(tmpdir(), 'a1-mcp-test-'));
  const auditPath = join(dir, 'audit.log');
  const password = opts?.password ?? 'secret123';

  const cfg = loadConfig({
    LEGACY_ERP_URL: 'http://127.0.0.1:0/mock',
    LEGACY_ERP_USER: 'a1mcp_ro',
    LEGACY_ERP_PASSWORD: password,
    LEGACY_ERP_ADAPTER: 'mock',
    A1_MCP_TRANSPORT: 'stdio',
    A1_MCP_BIND_HOST: '127.0.0.1',
    A1_MCP_LEGACY_PORT: '7411',
    A1_AUDIT_LOG_PATH: auditPath,
    NODE_ENV: 'test',
  });

  const adapter = new MockAdapter({ fixture: defaultFixture() });
  const audit = new AuditLogger({ path: auditPath, password: cfg.LEGACY_ERP_PASSWORD });
  const server = new McpServer({ name: 'a1-legacy-erp-mcp-test', version: '0.1.0' });
  registerTools(server, adapter, { audit, password: cfg.LEGACY_ERP_PASSWORD });

  return {
    cfg,
    adapter,
    audit,
    server,
    tmpdir: dir,
    auditPath,
    cleanup: () => {
      try {
        rmSync(dir, { recursive: true, force: true });
      } catch {
        // ignore
      }
    },
  };
}

/**
 * Read the audit log file as a JSON array. Returns [] if the file
 * does not exist or is empty.
 */
export async function readAuditLog(path: string): Promise<Array<Record<string, unknown>>> {
  const { readFile } = await import('node:fs/promises');
  try {
    const text = await readFile(path, 'utf8');
    return text
      .split('\n')
      .filter((l) => l.length > 0)
      .map((l) => JSON.parse(l));
  } catch {
    return [];
  }
}

/** Helper to invoke a tool on the rig and return the parsed JSON content. */
export async function callTool<T = unknown>(
  rig: TestRig,
  toolName: string,
  args: Record<string, unknown> = {},
): Promise<T> {
  // The SDK exposes tool handlers via `server._registeredTools`; for
  // tests we use the public `server.tool()` registration which routes
  // through the request handler. We construct a fake JSON-RPC request.
  // Instead of pulling in the full server.connect machinery, we test
  // the tools indirectly via the registered handler.
  //
  // The simpler pattern: import the register* helpers and call them
  // with a stub server that captures handlers. But that needs the
  // SDK shape. Easier: use `server.tool()` handlers via the SDK's
  // internal `_registeredTools` map.
  //
  // Note: SDK internals — best-effort, may break across SDK versions.
  type RegisteredTool = {
    name: string;
    handler?: (args: unknown, extra: unknown) => Promise<{ content: Array<{ type: string; text: string }> }>;
  };
  const regMap = (rig.server as unknown as { _registeredTools?: Record<string, RegisteredTool> })._registeredTools;
  if (!regMap) throw new Error('SDK internals changed; _registeredTools not found');
  const tool = regMap[toolName];
  if (!tool || !tool.handler) throw new Error(`tool not registered: ${toolName}`);
  const out = await tool.handler(args, {});
  // The first content item is JSON; parse it.
  const first = out.content?.[0];
  if (!first || first.type !== 'text') throw new Error(`no text content for ${toolName}`);
  return JSON.parse(first.text) as T;
}

export { selectAdapter, loadConfig };
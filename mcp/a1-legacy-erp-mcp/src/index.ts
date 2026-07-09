import { loadConfig, summarizeConfig, type LegacyErpConfig } from './config.js';
import { AuditLogger } from './audit.js';
import { selectAdapter } from './adapters/adapter-priority.js';
import type { LegacyAdapter } from './adapters/types.js';
import { startStdio } from './transports/stdio.js';
import { startHttp } from './transports/http.js';

/**
 * Entry point — selects an adapter, wires the audit logger, and
 * dispatches to the configured transport.
 *
 * The password is read into a local variable and passed explicitly
 * to `AuditLogger` (for redaction) and to the login-tool's response
 * scrubber. It is never logged in plain text. The summary printed
 * here shows `password_set: true|false` only.
 */
async function main(): Promise<void> {
  const cfg = loadConfig();

  // eslint-disable-next-line no-console
  console.error('[a1-legacy-erp-mcp] config:', JSON.stringify(summarizeConfig(cfg)));

  const audit = new AuditLogger({
    path: cfg.A1_AUDIT_LOG_PATH,
    password: cfg.LEGACY_ERP_PASSWORD,
  });

  const adapter: LegacyAdapter = selectAdapter(cfg);
  // eslint-disable-next-line no-console
  console.error(`[a1-legacy-erp-mcp] adapter selected: ${adapter.name}`);

  if (cfg.A1_MCP_TRANSPORT === 'http') {
    await startHttp({
      host: cfg.A1_MCP_BIND_HOST,
      port: cfg.A1_MCP_LEGACY_PORT,
      adapter,
      audit,
      password: cfg.LEGACY_ERP_PASSWORD,
    });
    return;
  }
  // Default: stdio.
  await startStdio({ adapter, audit, password: cfg.LEGACY_ERP_PASSWORD });
}

/**
 * Programmatic entry — used by tests to spin up the server in-process
 * without going through stdio. Accepts an explicit adapter so tests
 * can inject the MockAdapter.
 */
export async function runWithAdapter(
  cfg: LegacyErpConfig,
  adapter: LegacyAdapter,
): Promise<{ audit_path: string; stop: () => Promise<void> }> {
  const audit = new AuditLogger({
    path: cfg.A1_AUDIT_LOG_PATH,
    password: cfg.LEGACY_ERP_PASSWORD,
  });

  if (cfg.A1_MCP_TRANSPORT === 'http') {
    const http = await startHttp({
      host: cfg.A1_MCP_BIND_HOST,
      port: cfg.A1_MCP_LEGACY_PORT,
      adapter,
      audit,
      password: cfg.LEGACY_ERP_PASSWORD,
    });
    return {
      audit_path: audit.filePath,
      stop: () =>
        new Promise<void>((resolve) => {
          http.close(() => resolve());
        }),
    };
  }

  // stdio: never resolves on its own. Caller should not invoke
  // startStdio in tests; instead, use the per-tool unit tests.
  throw new Error('runWithAdapter does not support stdio mode; use per-tool tests instead');
}

main().catch((err) => {
  // eslint-disable-next-line no-console
  console.error('[a1-legacy-erp-mcp] fatal:', err);
  process.exit(1);
});
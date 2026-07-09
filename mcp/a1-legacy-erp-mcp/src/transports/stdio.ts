import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { registerTools } from '../tools/index.js';

/**
 * Start the MCP server on stdio. Returns once the transport has been
 * connected (which is essentially "forever" in stdio mode).
 */
export async function startStdio(opts: {
  adapter: LegacyAdapter;
  audit: AuditLogger;
  password: string;
}): Promise<void> {
  const server = new McpServer({
    name: 'a1-legacy-erp-mcp',
    version: '0.1.0',
  });
  registerTools(server, opts.adapter, { audit: opts.audit, password: opts.password });

  const transport = new StdioServerTransport();
  await server.connect(transport);
  // Stdio transport runs until stdin closes; never resolve on its own.
  // The process exit signal will tear it down.
  // eslint-disable-next-line no-console
  console.error('[a1-legacy-erp-mcp] stdio transport connected');
}
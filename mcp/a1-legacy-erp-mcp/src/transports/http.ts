import { createServer as createHttpServer, type Server as HttpServer } from 'node:http';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { registerTools } from '../tools/index.js';

/**
 * Hard rule: HTTP transport binds to 127.0.0.1 ONLY.
 *
 * Any attempt to bind to 0.0.0.0 (or a public interface) is refused
 * with a clear error. This is enforced both in config.ts (zod
 * superRefine) and again here at startup as a belt-and-suspenders
 * check.
 */
const ALLOWED_HOSTS = new Set(['127.0.0.1', 'localhost', '::1']);

export async function startHttp(opts: {
  host: string;
  port: number;
  adapter: LegacyAdapter;
  audit: AuditLogger;
  password: string;
}): Promise<HttpServer> {
  if (!ALLOWED_HOSTS.has(opts.host)) {
    throw new Error(
      `Refusing to bind HTTP transport to "${opts.host}". ` +
        `Only loopback hosts are allowed (127.0.0.1, localhost, ::1). ` +
        `Public interfaces must be reached via reverse proxy / SSH tunnel.`,
    );
  }

  const server = new McpServer({
    name: 'a1-legacy-erp-mcp',
    version: '0.1.0',
  });
  registerTools(server, opts.adapter, { audit: opts.audit, password: opts.password });

  // Single-session transport — v0.1 supports one client per process.
  const transport = new StreamableHTTPServerTransport({
    sessionIdGenerator: undefined,
  });
  await server.connect(transport);

  const http = createHttpServer((req, res) => {
    if (!req.url) {
      res.writeHead(400).end('missing url');
      return;
    }
    // Delegate all requests to the transport handler.
    Promise.resolve(transport.handleRequest(req, res)).catch((err) => {
      // eslint-disable-next-line no-console
      console.error('[a1-legacy-erp-mcp] http handler error:', err);
      if (!res.headersSent) {
        res.writeHead(500, { 'content-type': 'application/json' }).end(
          JSON.stringify({ jsonrpc: '2.0', error: { code: -32603, message: 'internal error' } }),
        );
      }
    });
  });

  await new Promise<void>((resolve) => {
    http.listen(opts.port, opts.host, () => resolve());
  });

  // eslint-disable-next-line no-console
  console.error(
    `[a1-legacy-erp-mcp] HTTP transport listening on http://${opts.host}:${opts.port}/mcp`,
  );
  return http;
}
import { createServer } from "node:http";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { registerAllTools, type ToolContext } from "../tools/index.js";

/**
 * Starts the MCP server on a Streamable HTTP transport bound to
 * `bindHost:bindPort`. Refuses any bind host other than 127.0.0.1
 * / localhost / ::1 (the loopback set) — the caller is responsible
 * for putting the host behind a WireGuard/Tailscale tunnel for LAN
 * access.
 *
 * Returns a handle with a `close()` method so callers (notably the
 * test suite) can shut the listener down deterministically.
 */
export interface HttpServerHandle {
  url: string;
  close(): Promise<void>;
}

export async function startHttpServer(
  ctx: ToolContext,
  bindHost: string,
  bindPort: number,
): Promise<HttpServerHandle> {
  if (!isLoopbackHost(bindHost)) {
    throw new Error(
      `http transport refused: bind host '${bindHost}' is not loopback. ` +
        `Use 127.0.0.1 / localhost / ::1 and tunnel via WireGuard/Tailscale.`,
    );
  }

  const server = new McpServer(
    { name: "a1-legal-rag-mcp", version: "0.1.0" },
    { capabilities: { tools: {} } },
  );
  registerAllTools(server, ctx);
  const transport = new StreamableHTTPServerTransport({
    sessionIdGenerator: undefined,
  });

  const httpServer = createServer(async (req, res) => {
    try {
      await transport.handleRequest(req, res);
    } catch (err) {
      res.statusCode = 500;
      res.setHeader("content-type", "application/json");
      res.end(
        JSON.stringify({
          jsonrpc: "2.0",
          error: { code: -32603, message: (err as Error).message },
          id: null,
        }),
      );
    }
  });

  await new Promise<void>((resolve, reject) => {
    httpServer.once("error", reject);
    httpServer.listen(bindPort, bindHost, () => resolve());
  });
  const url = `http://${bindHost}:${bindPort}`;
  return {
    url,
    async close() {
      await new Promise<void>((resolve) => {
        httpServer.close(() => resolve());
      });
      await server.close().catch(() => undefined);
    },
  };
}

function isLoopbackHost(host: string): boolean {
  return (
    host === "127.0.0.1" ||
    host === "localhost" ||
    host === "::1" ||
    host === "[::1]"
  );
}
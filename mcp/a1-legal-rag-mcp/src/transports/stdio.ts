import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { registerAllTools, type ToolContext } from "../tools/index.js";

/**
 * Starts the MCP server on stdio. Returns once `connect()` resolves —
 * the caller is expected to keep the process alive (e.g. `await` or
 * just `process.stdin.resume()`).
 */
export async function startStdioServer(ctx: ToolContext): Promise<void> {
  const server = new McpServer(
    {
      name: "a1-legal-rag-mcp",
      version: "0.1.0",
    },
    {
      capabilities: {
        tools: {},
      },
      instructions:
        "A1 Suite Armenian legal RAG MCP server. All answers carry citations and a " +
        "NOT LEGAL ADVICE disclaimer. Refuses any answer without matching evidence.",
    },
  );
  registerAllTools(server, ctx);

  const transport = new StdioServerTransport();
  await server.connect(transport);
  // Keep the process alive (stdio transport is event-driven; the
  // process would otherwise exit when stdin closes on EOF if we
  // returned).
  process.stdin.resume();
}
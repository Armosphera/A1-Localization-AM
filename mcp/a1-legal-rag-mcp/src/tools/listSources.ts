import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { ToolContext } from "./search.js";

export function registerListSourcesTool(
  server: McpServer,
  ctx: ToolContext,
): void {
  server.registerTool(
    "legal.list_sources",
    {
      title: "List corpus coverage per source",
      description:
        "Returns per-source counts: documents, chunks, in_force / expired / repealed / draft.",
      inputSchema: {
        source_name: z
          .enum([
            "arlis",
            "src_tax",
            "src_customs",
            "ministry_economy",
            "export_docs",
            "national_single_window",
          ])
          .optional()
          .describe("If provided, restricts the response to one source."),
      },
    },
    async ({ source_name }) => {
      let sources = ctx.corpus.listSources();
      if (source_name) {
        sources = sources.filter((s) => s.source_name === source_name);
      }
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify({ sources }, null, 2),
          },
        ],
      };
    },
  );
}
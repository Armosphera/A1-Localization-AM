import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { ToolContext } from "./search.js";
import type { SourceName } from "../schemas/legal-document.js";

export function registerRefreshSourceTool(
  server: McpServer,
  ctx: ToolContext,
): void {
  server.registerTool(
    "legal.refresh_source",
    {
      title: "Re-run ingestion for one source",
      description:
        "v0.1 simply re-reads fixtures. Returns the resulting LegalIngestionRun record.",
      inputSchema: {
        source_name: z.enum([
          "arlis",
          "src_tax",
          "src_customs",
          "ministry_economy",
          "export_docs",
          "national_single_window",
        ]) as unknown as z.ZodEnum<[SourceName, ...SourceName[]]>,
      },
    },
    async ({ source_name }) => {
      const run = await ctx.corpus.refreshSource(source_name as SourceName);
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify({ run }, null, 2),
          },
        ],
      };
    },
  );
}
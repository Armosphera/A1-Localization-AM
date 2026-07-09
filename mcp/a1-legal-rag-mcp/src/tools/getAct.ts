import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { ToolContext } from "./search.js";

export function registerGetActTool(server: McpServer, ctx: ToolContext): void {
  server.registerTool(
    "legal.get_act",
    {
      title: "Look up a document by act number",
      description:
        "Returns the full `LegalDocument` for a given act number (e.g. 'N 39-Ն'). Empty " +
        "result if not indexed.",
      inputSchema: {
        act_number: z
          .string()
          .min(1)
          .describe("Official act number as it appears on the document."),
      },
    },
    async ({ act_number }) => {
      const doc = ctx.corpus.documentByActNumber(act_number);
      if (!doc) {
        return {
          content: [
            {
              type: "text" as const,
              text: JSON.stringify(
                { found: false, act_number },
                null,
                2,
              ),
            },
          ],
        };
      }
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify({ found: true, document: doc }, null, 2),
          },
        ],
      };
    },
  );
}
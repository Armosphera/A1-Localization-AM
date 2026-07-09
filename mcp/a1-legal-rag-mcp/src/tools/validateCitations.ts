import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { CitationValidator } from "../citation.js";
import type { ToolContext } from "./search.js";

export function registerValidateCitationsTool(
  server: McpServer,
  ctx: ToolContext,
): void {
  server.registerTool(
    "legal.validate_citations",
    {
      title: "Validate a list of cited document IDs",
      description:
        "Standalone citation validator. Returns `valid: bool` and a list of `issues`. " +
        "Useful for callers that want to pre-check citations without running the full " +
        "answer engine.",
      inputSchema: {
        document_ids: z
          .array(z.string().min(1))
          .min(1)
          .describe("Document IDs to validate."),
        max_age_days: z
          .number()
          .int()
          .positive()
          .optional()
          .describe("Optional override for the freshness threshold."),
      },
    },
    async ({ document_ids, max_age_days }) => {
      const validator = new CitationValidator(ctx.corpus.allDocuments());
      const result = validator.validate(document_ids, {
        maxAgeDays: max_age_days,
      });
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify(result, null, 2),
          },
        ],
      };
    },
  );
}
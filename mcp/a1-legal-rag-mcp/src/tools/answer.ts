import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { ToolContext } from "./search.js";

export function registerAnswerTool(server: McpServer, ctx: ToolContext): void {
  server.registerTool(
    "legal.answer",
    {
      title: "Generate a citation-validated legal answer",
      description:
        "Retrieve top-k matching chunks, assemble a markdown answer with short conclusion + " +
        "normative basis + practical checklist + risks + sources + 'NOT LEGAL ADVICE' " +
        "disclaimer. Refuses (refused: no evidence) when no matching chunks are found.",
      inputSchema: {
        question: z
          .string()
          .min(1)
          .describe("Natural-language legal question."),
        language_hint: z
          .enum(["hy", "ru", "en", "auto"])
          .optional()
          .describe("Preferred output language (currently informational)."),
      },
    },
    async ({ question, language_hint }) => {
      const result = await ctx.answerEngine.answer(question);
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify(
              { ...result, language_hint: language_hint ?? "auto" },
              null,
              2,
            ),
          },
        ],
      };
    },
  );
}
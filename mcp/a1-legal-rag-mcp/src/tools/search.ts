import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { Corpus } from "../corpus.js";
import type { AnswerEngine } from "../answer.js";

export interface ToolContext {
  corpus: Corpus;
  embedder: import("../embedding/types.js").EmbeddingProvider;
  vectorStore: import("../vector-store/types.js").VectorStore;
  answerEngine: AnswerEngine;
}

export function registerSearchTool(server: McpServer, ctx: ToolContext): void {
  server.registerTool(
    "legal.search",
    {
      title: "Search the Armenian legal corpus",
      description:
        "Vector-search the corpus (no answer generation). Returns the top-k chunks with score, " +
        "article number, act number, and a snippet. Use this when the caller wants raw evidence " +
        "without an LLM-style summary.",
      inputSchema: {
        query: z
          .string()
          .min(1)
          .describe("Natural-language question or keywords."),
        k: z
          .number()
          .int()
          .positive()
          .max(50)
          .default(5)
          .describe("Number of chunks to return (default 5)."),
        language_hint: z
          .enum(["hy", "ru", "en", "auto"])
          .optional()
          .describe("Optional language hint for the query (currently informational)."),
      },
    },
    async ({ query, k, language_hint }) => {
      if (!ctx.corpus.isIndexed()) {
        return {
          content: [
            {
              type: "text" as const,
              text: "corpus not indexed; call legal.refresh_source first",
            },
          ],
        };
      }
      const vec = ctx.embedder.embed(query);
      const top = ctx.vectorStore.query(vec, k ?? 5);
      const results = top.map((r) => {
        const meta = r.metadata;
        return {
          chunk_id: r.id,
          score: r.score,
          document_id: meta.document_id,
          act_number: meta.act_number,
          source_name: meta.source_name,
          authority: meta.authority,
          status: meta.status,
          language: meta.language,
          article_number: meta.article_number,
          section_title: meta.section_title,
          snippet:
            typeof meta.text === "string"
              ? meta.text.slice(0, 240)
              : "",
        };
      });
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify(
              { query, language_hint: language_hint ?? "auto", results },
              null,
              2,
            ),
          },
        ],
      };
    },
  );
}
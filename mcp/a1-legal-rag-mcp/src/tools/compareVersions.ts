import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { ToolContext } from "./search.js";
import type { ContentSection, LegalDocument } from "../schemas/legal-document.js";

interface ArticleDiff {
  article_number: string;
  a_title: string | null;
  b_title: string | null;
  a_text: string | null;
  b_text: string | null;
  status: "unchanged" | "modified" | "added" | "removed";
}

export function registerCompareVersionsTool(
  server: McpServer,
  ctx: ToolContext,
): void {
  server.registerTool(
    "legal.compare_versions",
    {
      title: "Compare two documents article by article",
      description:
        "Diffs two `LegalDocument`s by article number. Useful for spotting changes between " +
        "two versions of the same act.",
      inputSchema: {
        a: z.string().describe("document_id of the first (older) version."),
        b: z.string().describe("document_id of the second (newer) version."),
      },
    },
    async ({ a, b }) => {
      const docA = ctx.corpus.document(a);
      const docB = ctx.corpus.document(b);
      if (!docA || !docB) {
        return {
          content: [
            {
              type: "text" as const,
              text: JSON.stringify(
                {
                  error: "one or both documents not found",
                  a_found: !!docA,
                  b_found: !!docB,
                },
                null,
                2,
              ),
            },
          ],
        };
      }
      const diff = diffByArticle(docA, docB);
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify({ a, b, diff }, null, 2),
          },
        ],
      };
    },
  );
}

function diffByArticle(a: LegalDocument, b: LegalDocument): ArticleDiff[] {
  const mapA = new Map<string, ContentSection>();
  for (const s of a.content_sections) mapA.set(s.article_number, s);
  const mapB = new Map<string, ContentSection>();
  for (const s of b.content_sections) mapB.set(s.article_number, s);

  const keys = new Set<string>([...mapA.keys(), ...mapB.keys()]);
  const sortedKeys = Array.from(keys).sort((x, y) => {
    const nx = Number.parseInt(x, 10);
    const ny = Number.parseInt(y, 10);
    if (Number.isFinite(nx) && Number.isFinite(ny)) return nx - ny;
    return x.localeCompare(y);
  });

  const out: ArticleDiff[] = [];
  for (const k of sortedKeys) {
    const sa = mapA.get(k);
    const sb = mapB.get(k);
    if (sa && sb) {
      out.push({
        article_number: k,
        a_title: sa.section_title,
        b_title: sb.section_title,
        a_text: sa.text,
        b_text: sb.text,
        status: sa.text === sb.text && sa.section_title === sb.section_title
          ? "unchanged"
          : "modified",
      });
    } else if (sa && !sb) {
      out.push({
        article_number: k,
        a_title: sa.section_title,
        b_title: null,
        a_text: sa.text,
        b_text: null,
        status: "removed",
      });
    } else if (!sa && sb) {
      out.push({
        article_number: k,
        a_title: null,
        b_title: sb.section_title,
        a_text: null,
        b_text: sb.text,
        status: "added",
      });
    }
  }
  return out;
}
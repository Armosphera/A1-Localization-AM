import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { ToolContext } from "./search.js";
import type { LegalDocument } from "../schemas/legal-document.js";

export interface ExportChecklistItem {
  source: string;
  document_id: string;
  act_number: string;
  article_number: string;
  section_title: string;
  text: string;
}

export function registerExportChecklistTool(
  server: McpServer,
  ctx: ToolContext,
): void {
  server.registerTool(
    "legal.check_export_requirements",
    {
      title: "Look up export-requirements checklist",
      description:
        "Returns a destination-country checklist from the export_docs corpus. Filters on " +
        "product keyword + country keyword (case-insensitive substring match).",
      inputSchema: {
        product: z.string().min(1).describe("Product keyword (e.g. 'honey', 'wine')."),
        destination_country: z
          .string()
          .min(1)
          .describe("Destination country code or name (e.g. 'RU', 'Russia', 'EU')."),
      },
    },
    async ({ product, destination_country }) => {
      const productLc = product.toLowerCase();
      const countryLc = destination_country.toLowerCase();
      const docs = ctx.corpus.allDocuments().filter((d) => d.source_name === "export_docs");
      const matches: ExportChecklistItem[] = [];
      for (const d of docs) {
        const haystack = `${d.title_en} ${d.title_ru} ${d.title_hy} ${d.act_number} ${d.export_tags.join(" ")}`.toLowerCase();
        const matchesProduct = haystack.includes(productLc);
        const matchesCountry = haystack.includes(countryLc);
        if (!matchesProduct && !matchesCountry) continue;
        for (const s of d.content_sections) {
          matches.push(toChecklistItem(d, s));
        }
      }
      return {
        content: [
          {
            type: "text" as const,
            text: JSON.stringify(
              { product, destination_country, items: matches, count: matches.length },
              null,
              2,
            ),
          },
        ],
      };
    },
  );
}

function toChecklistItem(
  d: LegalDocument,
  s: { article_number: string; section_title: string; text: string },
): ExportChecklistItem {
  return {
    source: d.source_name,
    document_id: d.document_id,
    act_number: d.act_number,
    article_number: s.article_number,
    section_title: s.section_title,
    text: s.text,
  };
}
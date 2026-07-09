import type { SourceName } from "./legal-document.js";

/**
 * TypeScript type for `rag/schemas/legal.source.json`.
 */
export interface LegalSource {
  source_name: SourceName;
  document_count: number;
  chunk_count: number;
  in_force_count: number;
  expired_count: number;
  repealed_count: number;
  draft_count: number;
  last_ingested_at: string;
}
import type { DocumentStatus, Language, SourceName } from "./legal-document.js";

/**
 * TypeScript type for `rag/schemas/legal.chunk.json`.
 */
export interface LegalChunk {
  chunk_id: string;
  document_id: string;
  act_number: string;
  source_name: SourceName;
  authority: string;
  status: DocumentStatus;
  language: Language;
  article_number: string;
  section_title: string;
  text: string;
  token_count: number;
  chunk_index: number;
}
import type { SourceName } from "./legal-document.js";

/**
 * TypeScript type for `rag/schemas/legal.ingestion_run.json`.
 */
export interface LegalIngestionRun {
  run_id: string;
  source_name: SourceName;
  started_at: string;
  finished_at: string;
  status: "ok" | "partial" | "failed";
  document_count: number;
  errors: string[];
}
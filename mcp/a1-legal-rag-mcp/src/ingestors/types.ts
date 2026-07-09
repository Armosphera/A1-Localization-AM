import type { SourceName } from "../schemas/legal-document.js";
import type { LegalDocument } from "../schemas/legal-document.js";

/**
 * Ingestor contract — one implementation per source (arlis, src_tax, etc.).
 *
 * `fetch()` returns the raw JSON records as they sit on disk (a list of
 * partial / non-normalized documents). `normalize()` is responsible for
 * converting each raw record into a fully-typed `LegalDocument` and is
 * typically shared via `DocumentNormalizer`.
 */
export interface Ingestor {
  readonly sourceId: SourceName;
  /** Returns the raw fixture records. v0.1 reads JSON files. */
  fetch(): Promise<RawIngestRecord[]>;
  /** Normalize a single raw record. Pure (no IO beyond validation). */
  normalize(record: RawIngestRecord): LegalDocument;
}

/** Minimal raw shape. Each ingestor may set source-specific extras. */
export interface RawIngestRecord {
  document_id: string;
  [key: string]: unknown;
}

export class IngestorError extends Error {
  readonly code: string;
  constructor(message: string, code = "INGESTOR_ERROR") {
    super(message);
    this.name = "IngestorError";
    this.code = code;
  }
}
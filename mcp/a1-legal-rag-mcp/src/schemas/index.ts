/**
 * Re-export everything from the schema modules.
 */
export type {
  LegalDocument,
  ContentSection,
  SourceName,
  SourceType,
  Jurisdiction,
  DocumentStatus,
  Language,
} from "./legal-document.js";
export { ALL_SOURCE_NAMES } from "./legal-document.js";

export type { LegalChunk } from "./legal-chunk.js";
export type { LegalSource } from "./legal-source.js";
export type { LegalIngestionRun } from "./legal-ingestion-run.js";
export type { LegalAnswerLog, LegalAnswerOutcome, LanguageHint } from "./legal-answer-log.js";
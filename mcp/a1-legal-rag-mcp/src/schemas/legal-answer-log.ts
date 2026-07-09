/**
 * TypeScript type for `rag/schemas/legal.answer_log.json`.
 */
export type LegalAnswerOutcome =
  | "answered"
  | "refused_no_evidence"
  | "refused_invalid_citation"
  | "refused_expired"
  | "refused_internal_error";

export type LanguageHint = "hy" | "ru" | "en" | "auto";

export interface LegalAnswerLog {
  log_id: string;
  timestamp: string;
  question: string;
  language_hint: LanguageHint;
  outcome: LegalAnswerOutcome;
  refusal_reason?: string;
  cited_document_ids: string[];
  retrieved_chunk_count: number;
  warnings: string[];
}
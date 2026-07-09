/**
 * TypeScript type for `rag/schemas/legal.document.json`.
 * Mirrors the JSON Schema 1:1 (excluding `$schema`/`$id`/`title`/`description`).
 */

export type SourceName =
  | "arlis"
  | "src_tax"
  | "src_customs"
  | "ministry_economy"
  | "export_docs"
  | "national_single_window";

export type SourceType = "law" | "decree" | "clarification" | "procedure";
export type Jurisdiction = "RA";
export type DocumentStatus = "in_force" | "repealed" | "expired" | "draft";
export type Language = "hy" | "ru" | "en" | "mixed";

export interface ContentSection {
  article_number: string;
  section_title: string;
  text: string;
}

export interface LegalDocument {
  document_id: string;
  source_name: SourceName;
  source_url: string;
  source_type: SourceType;
  jurisdiction: Jurisdiction;
  authority: string;
  act_number: string;
  title_hy: string;
  title_ru: string;
  title_en: string;
  adopted_date: string;
  effective_date: string;
  status: DocumentStatus;
  version_hash: string;
  language: Language;
  topic_tags: string[];
  export_tags: string[];
  business_function_tags: string[];
  sector_tags: string[];
  retrieved_at: string;
  content_sections: ContentSection[];
}

/** All known source names — exhaustively typed. */
export const ALL_SOURCE_NAMES: readonly SourceName[] = [
  "arlis",
  "src_tax",
  "src_customs",
  "ministry_economy",
  "export_docs",
  "national_single_window",
] as const;
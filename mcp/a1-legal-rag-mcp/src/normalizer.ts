import { createHash } from "node:crypto";
import type {
  ContentSection,
  LegalDocument,
  SourceName,
  DocumentStatus,
  Language,
  SourceType,
  Jurisdiction,
} from "./schemas/legal-document.js";
import type { RawIngestRecord } from "./ingestors/types.js";
import { IngestorError } from "./ingestors/types.js";

/**
 * Converts raw ingestor output into a fully-typed `LegalDocument`.
 *
 * The normalizer:
 *   1. Coerces missing fields to safe defaults (with status=`draft` as
 *      the last-resort fallback).
 *   2. Re-computes `version_hash` from the canonicalized content so
 *      downstream drift detection always agrees with the actual file.
 *   3. Drops any document whose `content_sections` ends up empty.
 */
export class DocumentNormalizer {
  normalize(sourceName: SourceName, record: RawIngestRecord): LegalDocument {
    if (!record || typeof record !== "object") {
      throw new IngestorError("normalize: record is not an object");
    }

    const documentId = stringOr(record.document_id, "");
    if (!documentId) {
      throw new IngestorError("normalize: missing document_id");
    }

    const sections = this.coerceSections(record.content_sections);
    if (sections.length === 0) {
      throw new IngestorError(
        `normalize: document '${documentId}' has no content_sections`,
      );
    }

    const status = this.coerceStatus(record.status);
    const language = this.coerceLanguage(record.language);
    const sourceType = this.coerceSourceType(record.source_type);
    const jurisdiction: Jurisdiction = "RA";

    const canonical = {
      document_id: documentId,
      source_name: sourceName,
      source_url: stringOr(record.source_url, ""),
      source_type: sourceType,
      jurisdiction,
      authority: stringOr(record.authority, "Unknown"),
      act_number: stringOr(record.act_number, documentId),
      title_hy: stringOr(record.title_hy, documentId),
      title_ru: stringOr(record.title_ru, documentId),
      title_en: stringOr(record.title_en, documentId),
      adopted_date: stringOr(record.adopted_date, "1970-01-01"),
      effective_date: stringOr(record.effective_date, "1970-01-01"),
      status,
      language,
      topic_tags: stringArray(record.topic_tags),
      export_tags: stringArray(record.export_tags),
      business_function_tags: stringArray(record.business_function_tags),
      sector_tags: stringArray(record.sector_tags),
      retrieved_at: stringOr(record.retrieved_at, new Date(0).toISOString()),
      content_sections: sections,
    };

    const versionHash = createHash("sha256")
      .update(JSON.stringify(canonical))
      .digest("hex");

    return {
      ...canonical,
      version_hash: versionHash,
    };
  }

  private coerceSections(value: unknown): ContentSection[] {
    if (!Array.isArray(value)) return [];
    const out: ContentSection[] = [];
    for (const item of value) {
      if (!item || typeof item !== "object") continue;
      const obj = item as Record<string, unknown>;
      const text = stringOr(obj.text, "");
      if (!text) continue;
      out.push({
        article_number: stringOr(obj.article_number, "?"),
        section_title: stringOr(obj.section_title, ""),
        text,
      });
    }
    return out;
  }

  private coerceStatus(value: unknown): DocumentStatus {
    if (
      value === "in_force" ||
      value === "repealed" ||
      value === "expired" ||
      value === "draft"
    ) {
      return value;
    }
    return "draft";
  }

  private coerceLanguage(value: unknown): Language {
    if (value === "hy" || value === "ru" || value === "en" || value === "mixed") {
      return value;
    }
    return "mixed";
  }

  private coerceSourceType(value: unknown): SourceType {
    if (
      value === "law" ||
      value === "decree" ||
      value === "clarification" ||
      value === "procedure"
    ) {
      return value;
    }
    return "procedure";
  }
}

function stringOr(value: unknown, fallback: string): string {
  return typeof value === "string" && value.length > 0 ? value : fallback;
}

function stringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((x): x is string => typeof x === "string");
}
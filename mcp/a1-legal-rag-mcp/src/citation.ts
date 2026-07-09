import type { LegalDocument } from "./schemas/legal-document.js";

export interface CitationValidationResult {
  valid: boolean;
  issues: string[];
}

/**
 * Default — refuse anything older than 365 days. Operators can override
 * per call.
 */
export const DEFAULT_MAX_AGE_DAYS = 365;

/**
 * Validates that every cited document ID exists in the document store,
 * that the document's status is not in the rejected list, and that the
 * document is not older than `maxAgeDays`.
 *
 * `citedDocumentIds` may contain repeated IDs — duplicates are ignored.
 * If `citedDocumentIds` is empty, the answer is treated as having NO
 * evidence and is invalid (unless `allowEmpty` is true).
 */
export class CitationValidator {
  private readonly documents: Map<string, LegalDocument>;

  constructor(documents: Iterable<LegalDocument>) {
    this.documents = new Map();
    for (const doc of documents) {
      this.documents.set(doc.document_id, doc);
    }
  }

  validate(
    citedDocumentIds: string[],
    options: {
      maxAgeDays?: number;
      rejectedStatuses?: ReadonlyArray<LegalDocument["status"]>;
      now?: Date;
      allowEmpty?: boolean;
    } = {},
  ): CitationValidationResult {
    const issues: string[] = [];
    const now = options.now ?? new Date();
    const maxAgeDays = options.maxAgeDays ?? DEFAULT_MAX_AGE_DAYS;
    const rejected = options.rejectedStatuses ?? (["repealed", "expired"] as const);

    const seen = new Set<string>();
    for (const id of citedDocumentIds) {
      if (!id || typeof id !== "string") {
        issues.push("citation: empty or non-string document id");
        continue;
      }
      if (seen.has(id)) continue;
      seen.add(id);

      const doc = this.documents.get(id);
      if (!doc) {
        issues.push(`citation: document_id '${id}' not found in corpus`);
        continue;
      }
      if (rejected.includes(doc.status)) {
        issues.push(
          `citation: document '${id}' (${doc.act_number}) is ${doc.status}`,
        );
        continue;
      }
      const ageMs = now.getTime() - Date.parse(doc.retrieved_at);
      if (!Number.isFinite(ageMs)) {
        issues.push(`citation: document '${id}' has invalid retrieved_at`);
        continue;
      }
      const ageDays = ageMs / (1000 * 60 * 60 * 24);
      if (ageDays > maxAgeDays) {
        issues.push(
          `citation: document '${id}' is stale (${Math.round(ageDays)} days > ${maxAgeDays})`,
        );
      }
    }

    if (citedDocumentIds.length === 0 && !options.allowEmpty) {
      issues.push("citation: no documents cited");
    }

    return { valid: issues.length === 0, issues };
  }

  /**
   * Resolve the `LegalDocument` records for the given IDs in order.
   * Unknown IDs are silently dropped — callers that need a strict mode
   * should call `validate()` first.
   */
  resolveAll(citedDocumentIds: string[]): LegalDocument[] {
    const out: LegalDocument[] = [];
    for (const id of citedDocumentIds) {
      const doc = this.documents.get(id);
      if (doc) out.push(doc);
    }
    return out;
  }
}
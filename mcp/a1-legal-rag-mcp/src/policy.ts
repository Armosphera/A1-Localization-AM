import type { LegalDoc } from './sources.js';

export function requireCitations(docs: LegalDoc[]) {
  if (!docs.length) {
    throw new Error('Legal answers require at least one citation.');
  }
  return docs.map(doc => ({
    id: doc.id,
    title: doc.title,
    sourceUrl: doc.sourceUrl,
    authority: doc.authority,
    status: doc.status,
  }));
}

export function legalDisclaimer() {
  return 'This is not legal advice. Validate with Armenian counsel and the official source text before action.';
}

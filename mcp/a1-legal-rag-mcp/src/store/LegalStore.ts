export interface LegalDoc {
  id: string;
  title: string;
  sourceUrl: string;
  sourceType: string;
  authority: string;
  status: string;
  language: 'hy' | 'ru' | 'en' | 'mixed';
  retrievedAt: string;
  text: string;
  tags: string[];
}

export interface LegalHit {
  document: LegalDoc;
  score: number;
  snippet: string;
}

export class LegalStore {
  constructor(private readonly docs: LegalDoc[]) {}

  listSources(): Array<Pick<LegalDoc, 'id' | 'title' | 'sourceUrl' | 'sourceType' | 'authority' | 'status' | 'retrievedAt'>> {
    return this.docs.map(({ id, title, sourceUrl, sourceType, authority, status, retrievedAt }) => ({ id, title, sourceUrl, sourceType, authority, status, retrievedAt }));
  }

  search(query: string, sourceType?: string): LegalHit[] {
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    return this.docs
      .filter((doc) => !sourceType || doc.sourceType === sourceType)
      .map((doc) => {
        const haystack = `${doc.title} ${doc.text} ${doc.tags.join(' ')}`.toLowerCase();
        const score = terms.reduce((acc, term) => acc + (haystack.includes(term) ? 1 : 0), 0);
        const firstIndex = terms.map((term) => haystack.indexOf(term)).filter((idx) => idx >= 0).sort((a, b) => a - b)[0] ?? 0;
        const snippet = doc.text.slice(Math.max(0, firstIndex - 160), firstIndex + 420).trim();
        return { document: doc, score, snippet };
      })
      .filter((hit) => hit.score > 0)
      .sort((a, b) => b.score - a.score);
  }

  answer(question: string): { conclusion: string; citations: Array<Record<string, string>>; snippets: string[]; disclaimer: string } {
    const hits = this.search(question).slice(0, 5);
    if (!hits.length) {
      return {
        conclusion: 'No sufficiently grounded answer found in the indexed fixture corpus. Add or refresh official source documents before answering.',
        citations: [],
        snippets: [],
        disclaimer: 'This is not legal advice. Validate with counsel and official source text before action.'
      };
    }
    return {
      conclusion: 'Fixture-grounded answer only: review the cited official documents before operational use.',
      citations: hits.map(({ document }) => ({ title: document.title, sourceUrl: document.sourceUrl, status: document.status, authority: document.authority })),
      snippets: hits.map((hit) => hit.snippet),
      disclaimer: 'This is not legal advice. Validate with counsel and official source text before action.'
    };
  }
}

export const fixtureDocs: LegalDoc[] = [
  {
    id: 'arlis-39n-2026',
    title: 'ՀՀ ֆինանսների նախարարի 2026-03-19 N 39-Ն հրաման — օրինակելի հաշվային պլան',
    sourceUrl: 'https://old.arlis.am/DocumentView.aspx?docid=222875',
    sourceType: 'official_accounting_reference',
    authority: 'Ministry of Finance of Armenia',
    status: 'գործում է',
    language: 'hy',
    retrievedAt: '2026-07-09',
    tags: ['chart of accounts', 'հաշվային պլան', 'finance', 'accounting'],
    text: 'Official reference chart of accounts. Used as A1 mapping source, not as Odoo legal accounting engine. Includes account classes 1 through 9 and source metadata.'
  },
  {
    id: 'src-tax-customs-index',
    title: 'State Revenue Committee tax and customs legislation index',
    sourceUrl: 'https://www.src.am/en',
    sourceType: 'tax_customs',
    authority: 'State Revenue Committee of Armenia',
    status: 'source_index',
    language: 'en',
    retrievedAt: '2026-07-09',
    tags: ['tax', 'customs', 'VAT', 'export', 'import'],
    text: 'SRC source index for tax legislation, customs legislation, official clarifications, Tax Code, EAEU Customs Code, and related acts.'
  },
  {
    id: 'food-safety-export-docs',
    title: 'Food Safety Inspection Body export documentation references',
    sourceUrl: 'https://snund.am/en/page/evrvopakan-mivouthyvoun/246',
    sourceType: 'export_documentation',
    authority: 'Food Safety Inspection Body of Armenia',
    status: 'source_index',
    language: 'en',
    retrievedAt: '2026-07-09',
    tags: ['export', 'food safety', 'certificate', 'health certificate'],
    text: 'Export-oriented corpus source for product-specific certificates, health certificates, laboratory tests, certificate of origin, declaration of conformity, and National Single Window procedures.'
  }
];

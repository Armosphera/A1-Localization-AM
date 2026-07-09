export interface LegalDoc {
  id: string;
  title: string;
  sourceUrl: string;
  authority: string;
  sourceType: string;
  status: string;
  language: string;
  tags: string[];
  text: string;
}

export const fixtureDocs: LegalDoc[] = [
  {
    id: 'arlis-39n-2026',
    title: 'ՀՀ ֆինանսների նախարարի 2026-03-19 N 39-Ն հրաման — օրինակելի հաշվային պլան',
    sourceUrl: 'https://www.arlis.am/hy/acts/222875',
    authority: 'ՀՀ ֆինանսների նախարար',
    sourceType: 'legal_act',
    status: 'Գործում է',
    language: 'hy',
    tags: ['accounting', 'chart_of_accounts', 'finance_reporting'],
    text: 'The act approves the demonstrative chart of accounts and application instruction. A1 uses it as a reference/mapping layer only.'
  },
  {
    id: 'src-tax-customs-index',
    title: 'State Revenue Committee tax and customs legislation index',
    sourceUrl: 'https://www.src.am/en',
    authority: 'State Revenue Committee of Armenia',
    sourceType: 'official_index',
    status: 'active_index',
    language: 'en',
    tags: ['tax', 'customs', 'exports'],
    text: 'Official SRC index for tax and customs legislation, codes, clarifications and administrative references.'
  },
  {
    id: 'food-safety-export-docs',
    title: 'Food Safety Inspection Body export documentation guidance',
    sourceUrl: 'https://snund.am/en/page/artahanvoum/241',
    authority: 'Food Safety Inspection Body of Armenia',
    sourceType: 'export_guidance',
    status: 'active_index',
    language: 'en',
    tags: ['exports', 'food_safety', 'certificates'],
    text: 'Export checks can include invoice, certificate of origin, conformity and health/veterinary/phytosanitary documents depending on product and destination.'
  }
];

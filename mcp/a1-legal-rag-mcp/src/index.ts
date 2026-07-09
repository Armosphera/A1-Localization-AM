import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { z } from 'zod';
import { fixtureDocs, LegalStore } from './store/LegalStore.js';

const store = new LegalStore(fixtureDocs);
const server = new McpServer({ name: 'a1-legal-rag-mcp', version: '0.3.0' });

server.tool('legal.list_sources', 'List indexed legal source metadata.', {}, async () => {
  return { content: [{ type: 'text', text: JSON.stringify({ sources: store.listSources() }, null, 2) }] };
});

server.tool(
  'legal.search',
  'Search Armenian legal corpus. Returns source-cited snippets only.',
  { query: z.string().min(2), sourceType: z.string().optional() },
  async ({ query, sourceType }) => {
    const hits = store.search(query, sourceType).map((hit) => ({
      score: hit.score,
      snippet: hit.snippet,
      citation: {
        title: hit.document.title,
        sourceUrl: hit.document.sourceUrl,
        status: hit.document.status,
        authority: hit.document.authority,
      }
    }));
    return { content: [{ type: 'text', text: JSON.stringify({ query, hits }, null, 2) }] };
  }
);

server.tool(
  'legal.answer',
  'Answer from legal corpus with mandatory citations and disclaimer.',
  { question: z.string().min(5) },
  async ({ question }) => {
    const answer = store.answer(question);
    if (!answer.citations.length) {
      return { content: [{ type: 'text', text: JSON.stringify({ refusal: true, reason: answer.conclusion, disclaimer: answer.disclaimer }, null, 2) }] };
    }
    return { content: [{ type: 'text', text: JSON.stringify({ question, ...answer }, null, 2) }] };
  }
);

server.tool(
  'legal.check_export_requirements',
  'Create an export documentation checklist from indexed sources. Fixture mode only.',
  { product: z.string().min(2), destinationCountry: z.string().min(2) },
  async ({ product, destinationCountry }) => {
    const exportHits = store.search(`${product} ${destinationCountry} export certificate customs food safety`).slice(0, 5);
    const citations = exportHits.map((hit) => ({ title: hit.document.title, sourceUrl: hit.document.sourceUrl, status: hit.document.status, authority: hit.document.authority }));
    const result = {
      product,
      destinationCountry,
      checklist: [
        'commercial invoice',
        'certificate of origin, if required',
        'customs/export declaration',
        'product-specific certificate or permit, if required',
        'transport documents',
        'importing-country requirements verification',
        'National Single Window submission, if required by product category'
      ],
      citations,
      disclaimer: 'This is not legal advice. Check product-specific and destination-specific requirements.'
    };
    return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
  }
);

server.tool(
  'legal.validate_citations',
  'Validate that a draft legal answer contains citations.',
  { answerJson: z.string().min(2) },
  async ({ answerJson }) => {
    let parsed: unknown;
    try { parsed = JSON.parse(answerJson); } catch { return { content: [{ type: 'text', text: JSON.stringify({ ok: false, reason: 'invalid_json' }) }] }; }
    const citations = (parsed as { citations?: unknown }).citations;
    const ok = Array.isArray(citations) && citations.length > 0;
    return { content: [{ type: 'text', text: JSON.stringify({ ok, citation_count: Array.isArray(citations) ? citations.length : 0 }, null, 2) }] };
  }
);

await server.connect(new StdioServerTransport());

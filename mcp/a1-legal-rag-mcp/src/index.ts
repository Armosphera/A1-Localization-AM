import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { z } from 'zod';
import { audit, stableHash } from './audit.js';
import { loadConfig, redactConfig } from './config.js';
import { assertReadOnlyTool, assertRoleAllowed, discoveryStatus } from './security/allowlist.js';
import { redactObject } from './security/redaction.js';
import { fixtureDocs, LegalStore } from './store/LegalStore.js';

const config = loadConfig();
const store = new LegalStore(config.corpusMode === 'synthetic_fixture' ? fixtureDocs : []);
const server = new McpServer({ name: 'a1-legal-rag-mcp', version: '0.6.0' });

function text(payload: unknown) {
  return { content: [{ type: 'text' as const, text: JSON.stringify(redactObject(payload), null, 2) }] };
}

function safeTool<T extends z.ZodRawShape>(
  name: string,
  description: string,
  schema: T,
  handler: (args: z.infer<z.ZodObject<T>>) => Promise<unknown>,
): void {
  const inputSchema = z.object(schema);
  server.registerTool(name, { description, inputSchema }, async (args) => {
    assertReadOnlyTool(name);
    assertRoleAllowed(name, config.role);
    const start = Date.now();
    audit({ tool: name, role: config.role, status: 'started', inputHash: stableHash(args), caller: config.caller });
    try {
      const result = await handler(args);
      audit({ tool: name, role: config.role, status: 'success', inputHash: stableHash(args), durationMs: Date.now() - start, caller: config.caller });
      return text(result);
    } catch (error) {
      audit({ tool: name, role: config.role, status: 'error', inputHash: stableHash(args), durationMs: Date.now() - start, caller: config.caller, message: error instanceof Error ? error.message : String(error) });
      throw error;
    }
  });
}

safeTool('legal.list_sources', 'List indexed legal source metadata.', {}, async () => store.listSources());

safeTool(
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
    return { query, hits };
  }
);

safeTool(
  'legal.answer',
  'Answer from legal corpus with mandatory citations and disclaimer.',
  { question: z.string().min(5) },
  async ({ question }) => {
    const answer = store.answer(question);
    if (!answer.citations.length) {
      return { refusal: true, reason: answer.conclusion, disclaimer: answer.disclaimer };
    }
    return { question, ...answer };
  }
);

safeTool(
  'legal.check_export_requirements',
  'Create an evaluation-only export documentation checklist from explicitly enabled synthetic fixtures.',
  { product: z.string().min(2), destinationCountry: z.string().min(2) },
  async ({ product, destinationCountry }) => {
    const exportHits = store.search(`${product} ${destinationCountry} export certificate customs food safety`).slice(0, 5);
    const citations = exportHits.map((hit) => ({ title: hit.document.title, sourceUrl: hit.document.sourceUrl, status: hit.document.status, authority: hit.document.authority }));
    if (!citations.length) {
      return {
        refusal: true,
        reason: 'No approved corpus is enabled. The static fixture is disabled by default.',
        citations: [],
        disclaimer: 'This is not legal advice. Check product-specific and destination-specific requirements.'
      };
    }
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
    return result;
  }
);

safeTool(
  'legal.validate_citations',
  'Validate that a draft legal answer contains citations.',
  { answerJson: z.string().min(2) },
  async ({ answerJson }) => {
    let parsed: unknown;
    try { parsed = JSON.parse(answerJson); } catch { return { ok: false, reason: 'invalid_json' }; }
    const citations = (parsed as { citations?: unknown }).citations;
    const ok = Array.isArray(citations) && citations.length > 0;
    return { ok, citation_count: Array.isArray(citations) ? citations.length : 0 };
  }
);

safeTool(
  'legal.discovery_status',
  'Show the MCP allowlist and role-bound tool visibility. No secrets.',
  {},
  async () => discoveryStatus(config),
);

safeTool(
  'legal.config_redacted',
  'Show redacted MCP configuration for diagnostics.',
  {},
  async () => redactConfig(config),
);

// Transport — stdio only by default; streamable_http requires A1_MCP_NETWORK_EXPOSED=true.
if (config.transport === 'streamable_http') {
  throw new Error('streamable_http transport not yet wired in v0.6. Keep MCP_TRANSPORT=stdio for now.');
}

await server.connect(new StdioServerTransport());

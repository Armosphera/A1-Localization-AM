import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { z } from 'zod';
import { audit, stableHash } from './audit.js';
import { loadConfig, redactConfig } from './config.js';
import { createLegacyAdapter } from './adapters/factory.js';
import { assertOdooStagingAllowed } from './security/approval.js';
import { assertReadOnlyTool, assertRoleAllowed, discoveryStatus } from './security/allowlist.js';
import { redactObject } from './security/redaction.js';
import { OdooJson2Client } from './OdooJson2Client.js';

const config = loadConfig();
const adapter = createLegacyAdapter(config);
const odoo = new OdooJson2Client({ baseUrl: config.odooUrl, database: config.odooDatabase, apiKey: config.odooApiKey });

const server = new McpServer({ name: 'a1-legacy-erp-mcp', version: '0.6.0' });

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
      const message = error instanceof Error ? error.message : String(error);
      audit({ tool: name, role: config.role, status: 'error', inputHash: stableHash(args), durationMs: Date.now() - start, caller: config.caller, message });
      throw error;
    }
  });
}

safeTool('legacy.health_check', 'Check local legacy ERP reachability without logging secrets.', {}, async () => adapter.healthCheck());
safeTool('legacy.login_check', 'Check service-account login using the configured adapter.', {}, async () => adapter.loginCheck());
safeTool('legacy.discovery_status', 'Show read-only discovery and approval state.', {}, async () => discoveryStatus(config));
safeTool('legacy.config_redacted', 'Show redacted MCP configuration for diagnostics.', {}, async () => redactConfig(config));

safeTool(
  'legacy.get_record_by_fragment',
  'Read a legacy ERP record by URL fragment, e.g. #5781982. Read-only.',
  { fragment: z.string().min(1) },
  async ({ fragment }) => adapter.getRecordByFragment(fragment),
);

safeTool(
  'legacy.search_partner',
  'Search partner/customer/supplier records in legacy ERP. Read-only.',
  { query: z.string().min(2), limit: z.number().int().positive().max(50).default(10) },
  async ({ query, limit }) => adapter.searchPartner(query, limit),
);

safeTool(
  'legacy.search_product',
  'Search products/items in legacy ERP. Read-only.',
  { query: z.string().min(2), limit: z.number().int().positive().max(50).default(10) },
  async ({ query, limit }) => adapter.searchProduct(query, limit),
);

safeTool(
  'legacy.get_stock_balance',
  'Read stock balance from legacy ERP. Read-only.',
  { productCode: z.string().optional(), warehouseCode: z.string().optional() },
  async ({ productCode, warehouseCode }) => adapter.getStockBalance(productCode, warehouseCode),
);

safeTool(
  'legacy.export_table',
  'Export an approved read-only table sample from legacy ERP. Fixture mode by default.',
  { table: z.string().min(1), format: z.enum(['csv', 'json', 'xml']).default('csv') },
  async ({ table, format }) => adapter.exportTable(table, format),
);

safeTool(
  'odoo.stage_records_preview',
  'Preview Odoo staging payload. Does not write to Odoo.',
  { entity: z.string().min(1), recordsJson: z.string().min(2) },
  async ({ entity, recordsJson }) => {
    const parsed = JSON.parse(recordsJson);
    if (!Array.isArray(parsed)) throw new Error('recordsJson must be a JSON array');
    return { status: 'preview_only', entity, recordCount: parsed.length, note: 'No Odoo write occurs in preview tool.' };
  },
);

safeTool(
  'odoo.stage_records',
  'Stage legacy records into Odoo a1_legacy_bridge via JSON-2. Non-accounting staging only; gated by ODOO_STAGING_ENABLED.',
  { entity: z.string().min(1), recordsJson: z.string().min(2), sourceFragment: z.string().optional(), batchName: z.string().optional() },
  async ({ entity, recordsJson, sourceFragment, batchName }) => {
    assertOdooStagingAllowed(config);
    const parsed = JSON.parse(recordsJson);
    if (!Array.isArray(parsed)) throw new Error('recordsJson must be a JSON array');
    return odoo.stageLegacyRecords(entity, parsed, sourceFragment, batchName);
  },
);

safeTool(
  'odoo.preview_batch',
  'Ask Odoo to mark a staging batch as previewed via JSON-2.',
  { batchId: z.number().int().positive() },
  async ({ batchId }) => {
    assertOdooStagingAllowed(config);
    return odoo.previewBatch(batchId);
  },
);

safeTool(
  'odoo.apply_batch',
  'Guarded placeholder for future non-accounting apply actions. Blocked unless write tools are explicitly enabled.',
  { batchId: z.number().int().positive(), approved: z.boolean().default(false) },
  async ({ batchId, approved }) => {
    assertOdooStagingAllowed(config);
    return odoo.applyBatch(batchId, approved);
  },
);

// Transport — stdio only by default; streamable_http requires A1_MCP_NETWORK_EXPOSED=true.
if (config.transport === 'streamable_http') {
  throw new Error('streamable_http transport not yet wired in v0.6. Keep MCP_TRANSPORT=stdio for now.');
}

await server.connect(new StdioServerTransport());

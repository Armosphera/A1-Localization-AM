import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import type { LegacyErpConfig } from '../config.js';
import { registerHealthTool } from './health.js';
import { registerLoginTool } from './login.js';
import { registerDiscoveryTools } from './discovery.js';
import { registerPartnerTools } from './partners.js';
import { registerProductTools } from './products.js';
import { registerStockTool } from './stock.js';
import { registerSalesTools } from './sales.js';
import { registerExporterTools } from './exporter.js';
import { registerOdooStageTools } from './odooStage.js';

export interface RegisterToolsOptions {
  audit: AuditLogger;
  /** Password for the login tool's response scrubber. */
  password: string;
}

/**
 * Register all MCP tools with the given server.
 *
 * Tool surface (read-only):
 *   - legacy.health_check
 *   - legacy.login_check
 *   - legacy.discover_current_screen
 *   - legacy.get_record_by_fragment
 *   - legacy.search_partner / legacy.get_partner
 *   - legacy.search_product / legacy.get_product
 *   - legacy.get_stock_balance
 *   - legacy.get_sales_orders / legacy.get_shipments / legacy.get_invoices_readonly
 *   - legacy.export_table / legacy.delta_since / legacy.map_preview
 *   - odoo.stage_records / odoo.preview_batch / odoo.apply_batch (stubs)
 */
export function registerTools(
  server: McpServer,
  adapter: LegacyAdapter,
  opts: RegisterToolsOptions,
): void {
  registerHealthTool(server, adapter, opts.audit);
  registerLoginTool(server, adapter, opts.audit, { password: opts.password });
  registerDiscoveryTools(server, adapter, opts.audit);
  registerPartnerTools(server, adapter, opts.audit);
  registerProductTools(server, adapter, opts.audit);
  registerStockTool(server, adapter, opts.audit);
  registerSalesTools(server, adapter, opts.audit);
  registerExporterTools(server, adapter, opts.audit);
  registerOdooStageTools(server, opts.audit);
}

/** Re-export so callers can import `LegacyErpConfig` from `tools/index` if they want. */
export type { LegacyErpConfig };
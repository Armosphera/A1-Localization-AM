import type { LegacyConfig } from '../config.js';
import type { Role } from '../config.js';
import { isWriteTool } from './allowlist.js';

// Re-export for callers that imported from approval.ts before the v0.6 split.
export { isWriteTool };

export function assertReadOnlyTool(toolName: string, _config?: LegacyConfig | Role): void {
  if (isWriteTool(toolName)) {
    throw new Error(`Tool ${toolName} is blocked: write/destructive tools are disabled in A1 Legacy MCP v0.6.`);
  }
}

export function assertOdooStagingAllowed(config: LegacyConfig): void {
  if (!config.odooStagingEnabled) {
    throw new Error('Odoo staging is disabled. Set ODOO_STAGING_ENABLED=true only during an approved local staging test.');
  }
  if (!config.odooApiKey || config.odooApiKey === 'change_me') {
    throw new Error('ODOO_API_KEY is not configured. Use a limited A1 staging service API key.');
  }
}

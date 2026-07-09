import type { LegacyConfig } from '../config.js';

export function assertReadOnlyTool(toolName: string, config: LegacyConfig): void {
  if (toolName.includes('apply') || toolName.includes('write') || toolName.includes('delete') || toolName.includes('update')) {
    if (!config.writeToolsEnabled) {
      throw new Error(`Tool ${toolName} is blocked: write/destructive tools are disabled in A1 Legacy MCP Phase 1/2.`);
    }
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

export function discoveryStatus(config: LegacyConfig): Record<string, unknown> {
  return {
    adapter: config.adapter,
    realDiscoveryApproved: config.realDiscoveryApproved,
    browserAutomationEnabled: config.browserAutomationEnabled,
    writeToolsEnabled: config.writeToolsEnabled,
    odooStagingEnabled: config.odooStagingEnabled,
    allowedMode: config.adapter === 'mock' ? 'mock_only' : 'approved_read_only_discovery',
  };
}

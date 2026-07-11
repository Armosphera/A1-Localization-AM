import type { LegacyConfig, Role } from '../config.js';

const WRITE_PATTERN = /(apply|write|update|delete|destroy)/i;

type ToolGate = {
  allow: Role[];
  reason?: string;
};

const LEGACY_ALLOWLIST: Record<string, ToolGate> = {
  'legacy.health_check': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.login_check': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.discovery_status': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.config_redacted': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.get_record_by_fragment': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.search_partner': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.search_product': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.get_stock_balance': { allow: ['viewer', 'operator', 'admin'] },
  'legacy.export_table': { allow: ['viewer', 'operator', 'admin'] },
  'odoo.stage_records_preview': { allow: ['viewer', 'operator', 'admin'] },
  'odoo.stage_records': { allow: ['operator', 'admin'], reason: 'staging_disabled_unless_enabled' },
  'odoo.preview_batch': { allow: ['operator', 'admin'], reason: 'staging_disabled_unless_enabled' },
  'odoo.apply_batch': { allow: ['operator', 'admin'], reason: 'staging_disabled_unless_enabled' },
};

export function isWriteTool(toolName: string): boolean {
  return WRITE_PATTERN.test(toolName);
}

export function assertRoleAllowed(toolName: string, role: Role): void {
  const gate = LEGACY_ALLOWLIST[toolName];
  if (!gate) {
    throw new Error(`Tool "${toolName}" is not registered in the Legacy ERP MCP allowlist.`);
  }
  if (!gate.allow.includes(role)) {
    throw new Error(`Tool "${toolName}" is blocked: role "${role}" is not in the allowlist [${gate.allow.join(', ')}].`);
  }
}

export function assertReadOnlyTool(toolName: string): void {
  if (isWriteTool(toolName)) {
    throw new Error(`Tool "${toolName}" is blocked: write/destructive tools are disabled in A1 Legacy MCP v0.6.`);
  }
}

export function listAllowedTools(role: Role): string[] {
  return Object.entries(LEGACY_ALLOWLIST)
    .filter(([, gate]) => gate.allow.includes(role))
    .map(([tool]) => tool);
}

export function discoveryStatus(config: LegacyConfig): Record<string, unknown> {
  return {
    adapter: config.adapter,
    realDiscoveryApproved: config.realDiscoveryApproved,
    browserAutomationEnabled: config.browserAutomationEnabled,
    writeToolsEnabled: config.writeToolsEnabled,
    odooStagingEnabled: config.odooStagingEnabled,
    role: config.role,
    transport: config.transport,
    networkExposed: config.networkExposed,
    localStudioMode: config.localStudioMode,
    bindHost: config.bindHost,
    allowedTools: listAllowedTools(config.role),
    allowedMode: config.adapter === 'mock' ? 'mock_only' : 'approved_read_only_discovery',
  };
}

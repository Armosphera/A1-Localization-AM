import 'dotenv/config';

export type LegacyAdapterKind = 'mock' | 'aspnet_webforms' | 'export_file' | 'database';

export interface LegacyConfig {
  legacyUrl: string;
  legacyUser: string;
  legacyPassword: string;
  adapter: LegacyAdapterKind;
  realDiscoveryApproved: boolean;
  browserAutomationEnabled: boolean;
  writeToolsEnabled: boolean;
  odooUrl: string;
  odooDatabase?: string;
  odooApiKey: string;
  odooStagingEnabled: boolean;
  bindHost: string;
  port: number;
}

function boolEnv(name: string, defaultValue = false): boolean {
  const value = process.env[name];
  if (value === undefined) return defaultValue;
  return ['1', 'true', 'yes', 'y'].includes(value.toLowerCase());
}

export function loadConfig(): LegacyConfig {
  const adapter = (process.env.LEGACY_ERP_ADAPTER ?? 'mock') as LegacyAdapterKind;
  const config: LegacyConfig = {
    legacyUrl: process.env.LEGACY_ERP_URL ?? 'http://127.0.0.1/mock-legacy-erp',
    legacyUser: process.env.LEGACY_ERP_USER ?? 'mock',
    legacyPassword: process.env.LEGACY_ERP_PASSWORD ?? '',
    adapter,
    realDiscoveryApproved: boolEnv('LEGACY_ERP_REAL_DISCOVERY_APPROVED'),
    browserAutomationEnabled: boolEnv('LEGACY_ERP_BROWSER_AUTOMATION_ENABLED'),
    writeToolsEnabled: boolEnv('LEGACY_ERP_WRITE_TOOLS_ENABLED'),
    odooUrl: process.env.ODOO_URL ?? 'http://127.0.0.1:8069',
    odooDatabase: process.env.ODOO_DB,
    odooApiKey: process.env.ODOO_API_KEY ?? '',
    odooStagingEnabled: boolEnv('ODOO_STAGING_ENABLED'),
    bindHost: process.env.A1_MCP_BIND_HOST ?? '127.0.0.1',
    port: Number(process.env.A1_MCP_LEGACY_PORT ?? '7411'),
  };
  if (config.adapter !== 'mock' && (!config.legacyUrl || !config.legacyUser || !config.legacyPassword)) {
    throw new Error('Missing legacy ERP configuration for non-mock adapter. Check .env/vault.');
  }
  if (config.adapter !== 'mock' && !config.realDiscoveryApproved) {
    throw new Error('Real legacy ERP discovery is blocked. Set LEGACY_ERP_REAL_DISCOVERY_APPROVED=true only during an approved local discovery window.');
  }
  if (config.bindHost !== '127.0.0.1' && config.bindHost !== 'localhost') {
    throw new Error('MCP HTTP bind host must remain localhost in this package stage.');
  }
  if (config.writeToolsEnabled) {
    throw new Error('Write tools are not allowed in Phase 1/2. Keep LEGACY_ERP_WRITE_TOOLS_ENABLED=false.');
  }
  return config;
}

export function redactConfig(config: LegacyConfig): Omit<LegacyConfig, 'legacyPassword' | 'odooApiKey'> & { legacyPassword: string; odooApiKey: string } {
  return {
    ...config,
    legacyPassword: config.legacyPassword ? '***REDACTED***' : '',
    odooApiKey: config.odooApiKey ? '***REDACTED***' : '',
  };
}

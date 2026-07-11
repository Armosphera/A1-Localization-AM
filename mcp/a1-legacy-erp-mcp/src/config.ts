import 'dotenv/config';

export type Role = 'viewer' | 'operator' | 'admin';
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
  role: Role;
  transport: 'stdio' | 'streamable_http';
  networkExposed: boolean;
  localStudioMode: boolean;
  caller: string;
}

function boolEnv(name: string, defaultValue = false): boolean {
  const value = process.env[name];
  if (value === undefined) return defaultValue;
  return ['1', 'true', 'yes', 'y'].includes(value.toLowerCase());
}

export function loadConfig(): LegacyConfig {
  const adapter = (process.env.LEGACY_ERP_ADAPTER ?? 'mock') as LegacyAdapterKind;
  const role = (process.env.A1_ROLE ?? 'viewer').toLowerCase() as Role;
  const validRoles: Role[] = ['viewer', 'operator', 'admin'];
  if (!validRoles.includes(role)) {
    throw new Error(`A1_ROLE must be one of ${validRoles.join(', ')}. Got "${role}".`);
  }
  const transport = (process.env.MCP_TRANSPORT ?? 'stdio').toLowerCase() as LegacyConfig['transport'];
  if (transport !== 'stdio' && transport !== 'streamable_http') {
    throw new Error(`MCP_TRANSPORT must be "stdio" or "streamable_http". Got "${transport}".`);
  }
  const networkExposed = boolEnv('A1_MCP_NETWORK_EXPOSED');
  if (transport === 'streamable_http' && !networkExposed) {
    throw new Error('MCP_TRANSPORT=streamable_http requires A1_MCP_NETWORK_EXPOSED=true.');
  }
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
    role,
    transport,
    networkExposed,
    localStudioMode: boolEnv('A1_LOCAL_STUDIO_MODE', true),
    caller: process.env.A1_CALLER ?? 'unknown',
  };
  if (config.adapter !== 'mock' && (!config.legacyUrl || !config.legacyUser || !config.legacyPassword)) {
    throw new Error('Missing legacy ERP configuration for non-mock adapter. Check .env/vault.');
  }
  if (config.adapter !== 'mock' && !config.realDiscoveryApproved) {
    throw new Error('Real legacy ERP discovery is blocked. Set LEGACY_ERP_REAL_DISCOVERY_APPROVED=true only during an approved local discovery window.');
  }
  if (config.bindHost !== '127.0.0.1' && config.bindHost !== 'localhost') {
    if (!config.networkExposed) {
      throw new Error('MCP HTTP bind host must remain localhost when A1_MCP_NETWORK_EXPOSED is unset.');
    }
  }
  if (config.writeToolsEnabled) {
    throw new Error('Write tools are not allowed in v0.6. Keep LEGACY_ERP_WRITE_TOOLS_ENABLED=false.');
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

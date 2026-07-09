import type { LegacyConfig } from '../config.js';
import type { LegacyAdapter } from './LegacyAdapter.js';
import { AspNetWebFormsAdapter } from './AspNetWebFormsAdapter.js';
import { MockAdapter } from './MockAdapter.js';

export function createLegacyAdapter(config: LegacyConfig): LegacyAdapter {
  if (config.adapter === 'aspnet_webforms') {
    return new AspNetWebFormsAdapter({
      url: config.legacyUrl,
      username: config.legacyUser,
      password: config.legacyPassword,
      realDiscoveryEnabled: config.realDiscoveryApproved,
    });
  }
  // export_file and database adapters are intentionally not live in v0.5.
  // They must be implemented only after the legacy system owner approves a
  // safer API/DB/export route.
  return new MockAdapter(config.legacyUrl);
}

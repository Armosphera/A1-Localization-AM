import type { LegacyErpConfig } from '../config.js';
import type { LegacyAdapter } from './types.js';
import { ApiAdapter } from './ApiAdapter.js';
import { DatabaseAdapter } from './DatabaseAdapter.js';
import { ExportFileAdapter } from './ExportFileAdapter.js';
import { HttpFormAdapter } from './HttpFormAdapter.js';
import { BrowserAdapter } from './BrowserAdapter.js';
import { MockAdapter } from './MockAdapter.js';

/**
 * Select the highest-priority adapter based on `LEGACY_ERP_ADAPTER`.
 *
 * Order (from config.ts defaults + brief):
 *   1. mock (testing only)
 *   2. api (Priority 1 — vendor API)
 *   3. database (Priority 2 — direct DB)
 *   4. export (Priority 3 — file export)
 *   5. form (Priority 4 — HTTP form scraping)
 *   6. browser (Priority 5 — Playwright; refuses unless approved)
 *
 * If `LEGACY_ERP_ADAPTER` is unset AND `NODE_ENV === 'production'`,
 * emit a warning that the server is using MockAdapter (NOT for
 * production use). Tests can suppress this warning by setting
 * `LEGACY_ERP_ADAPTER=mock` explicitly.
 */
export function selectAdapter(
  cfg: LegacyErpConfig,
  opts?: { allowMock?: boolean },
): LegacyAdapter {
  switch (cfg.LEGACY_ERP_ADAPTER) {
    case 'mock':
      return new MockAdapter();
    case 'api':
      return new ApiAdapter();
    case 'database':
      return new DatabaseAdapter();
    case 'export':
      return new ExportFileAdapter();
    case 'form':
      return new HttpFormAdapter();
    case 'browser':
      return new BrowserAdapter({
        browser_automation_enabled: cfg.LEGACY_ERP_BROWSER_AUTOMATION_ENABLED,
        operator_approved: cfg.LEGACY_ERP_OPERATOR_APPROVED,
      });
    default: {
      // Unknown / unset → mock for tests; warn for production.
      const isProd = cfg.NODE_ENV === 'production';
      if (isProd && !opts?.allowMock) {
        // eslint-disable-next-line no-console
        console.warn(
          '[adapter-priority] LEGACY_ERP_ADAPTER not set in production; defaulting to mock. ' +
            'This is a discovery-mode fallback and NOT safe for real LAN probes.',
        );
      }
      return new MockAdapter();
    }
  }
}

/**
 * List the adapter priority for documentation / `tools/list` purposes.
 */
export function adapterPriorityList(): Array<{
  name: string;
  status: 'ready' | 'stub' | 'gated';
  description: string;
}> {
  return [
    { name: 'mock', status: 'ready', description: 'In-memory fixture for tests.' },
    { name: 'api', status: 'stub', description: 'Priority 1 — vendor API (not yet configured).' },
    {
      name: 'database',
      status: 'stub',
      description: 'Priority 2 — direct read-only DB (not yet configured).',
    },
    {
      name: 'export',
      status: 'stub',
      description: 'Priority 3 — file export (not yet configured).',
    },
    {
      name: 'form',
      status: 'stub',
      description: 'Priority 4 — HTTP form scraping (ships HtmlFormParser only).',
    },
    {
      name: 'browser',
      status: 'gated',
      description: 'Priority 5 — Playwright (refuses unless approved).',
    },
  ];
}
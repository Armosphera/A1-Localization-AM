import type { LegacyAdapter, LegacyExportResult, LegacyHealthResult, LegacyRecord } from './LegacyAdapter.js';

export class MockAdapter implements LegacyAdapter {
  constructor(private readonly url: string) {}

  async healthCheck(): Promise<LegacyHealthResult> {
    return { ok: true, url: this.url, message: 'Mock legacy ERP is reachable. No real LAN call was made.' };
  }

  async loginCheck(): Promise<{ ok: boolean; message: string }> {
    return { ok: true, message: 'Mock login succeeded. No real credentials were used.' };
  }

  async getRecordByFragment(fragment: string): Promise<LegacyRecord | null> {
    if (fragment === '#5781982' || fragment === '5781982') {
      return {
        key: '5781982',
        model: 'unknown_screen_record',
        payload: {
          id: 5781982,
          source: 'mock',
          note: 'Fixture for approved discovery task.',
          recommendedNextStep: 'Run real discovery locally only after approval and credential rotation.',
        },
      };
    }
    return null;
  }

  async searchPartner(query: string, limit = 10): Promise<LegacyRecord[]> {
    return Array.from({ length: Math.min(limit, 3) }, (_, index) => ({
      key: `P-MOCK-${String(index + 1).padStart(3, '0')}`,
      model: 'partner',
      payload: { name: `${query} fixture ${index + 1}`, source: 'mock' },
    }));
  }

  async searchProduct(query: string, limit = 10): Promise<LegacyRecord[]> {
    return Array.from({ length: Math.min(limit, 3) }, (_, index) => ({
      key: `SKU-MOCK-${String(index + 1).padStart(3, '0')}`,
      model: 'product',
      payload: { code: `SKU-${index + 1}`, name: `${query} fixture`, source: 'mock' },
    }));
  }

  async getStockBalance(productCode?: string, warehouseCode?: string): Promise<LegacyRecord[]> {
    return [{
      key: `${warehouseCode ?? 'WH-MOCK'}:${productCode ?? 'SKU-MOCK-001'}`,
      model: 'stock_balance',
      payload: { productCode: productCode ?? 'SKU-MOCK-001', warehouseCode: warehouseCode ?? 'WH-MOCK', qty: 100, uom: 'kg', source: 'mock' },
    }];
  }

  async exportTable(table: string, format: 'csv' | 'json' | 'xml'): Promise<LegacyExportResult> {
    const safeTable = table.replace(/[^a-zA-Z0-9_.-]/g, '');
    const payload = format === 'json'
      ? JSON.stringify([{ id: 'mock-1', table: safeTable }])
      : format === 'xml'
        ? `<rows><row id="mock-1" table="${safeTable}" /></rows>`
        : `id,table\nmock-1,${safeTable}\n`;
    return { table: safeTable, format, rowCount: 1, payload };
  }
}

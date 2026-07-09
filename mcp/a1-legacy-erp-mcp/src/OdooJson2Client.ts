export interface OdooJson2Config {
  baseUrl: string;
  database?: string;
  apiKey: string;
  userAgent?: string;
}

export class OdooJson2Client {
  constructor(private readonly config: OdooJson2Config) {}

  async call<T = unknown>(model: string, method: string, body: Record<string, unknown> = {}): Promise<T> {
    if (!this.config.apiKey || this.config.apiKey === 'change_me') {
      throw new Error('ODOO_API_KEY is not configured');
    }
    const base = this.config.baseUrl.replace(/\/$/, '');
    const json2Base = base.endsWith('/json/2') ? base : `${base}/json/2`;
    const url = `${json2Base}/${encodeURIComponent(model)}/${encodeURIComponent(method)}`;
    const headers: Record<string, string> = {
      'Content-Type': 'application/json; charset=utf-8',
      'Authorization': `bearer ${this.config.apiKey}`,
      'User-Agent': this.config.userAgent || 'a1-legacy-erp-mcp',
    };
    if (this.config.database) {
      headers['X-Odoo-Database'] = this.config.database;
    }
    const response = await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
    });
    const text = await response.text();
    let payload: unknown = text;
    try { payload = text ? JSON.parse(text) : null; } catch { /* keep raw text */ }
    if (!response.ok) {
      throw new Error(`Odoo JSON-2 ${response.status}: ${JSON.stringify(payload)}`);
    }
    return payload as T;
  }

  stageLegacyRecords(entity: string, records: Record<string, unknown>[], sourceFragment?: string, batchName?: string) {
    return this.call('a1.legacy.staging.batch', 'json2_stage_records', {
      entity,
      records,
      source_fragment: sourceFragment,
      batch_name: batchName,
    });
  }

  previewBatch(batchId: number) {
    return this.call('a1.legacy.staging.batch', 'json2_preview_batch', { batch_id: batchId });
  }

  applyBatch(batchId: number, approved = false) {
    return this.call('a1.legacy.staging.batch', 'json2_apply_batch', { batch_id: batchId, approved });
  }
}

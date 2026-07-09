export interface LegacyHealthResult {
  ok: boolean;
  url: string;
  message: string;
}

export interface LegacyRecord {
  key: string;
  model: string;
  payload: Record<string, unknown>;
}

export interface LegacyExportResult {
  table: string;
  format: 'csv' | 'json' | 'xml';
  rowCount: number;
  payload: string;
}

export interface LegacyAdapter {
  healthCheck(): Promise<LegacyHealthResult>;
  loginCheck(): Promise<{ ok: boolean; message: string }>;
  getRecordByFragment(fragment: string): Promise<LegacyRecord | null>;
  searchPartner(query: string, limit?: number): Promise<LegacyRecord[]>;
  searchProduct(query: string, limit?: number): Promise<LegacyRecord[]>;
  getStockBalance(productCode?: string, warehouseCode?: string): Promise<LegacyRecord[]>;
  exportTable(table: string, format: 'csv' | 'json' | 'xml'): Promise<LegacyExportResult>;
}

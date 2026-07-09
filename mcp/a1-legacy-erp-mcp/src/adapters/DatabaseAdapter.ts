import type {
  ExportTableArgs,
  ExportTableResult,
  Invoice,
  LegacyAdapter,
  LegacyHealth,
  Partner,
  Product,
  SalesOrder,
  ScreenInfo,
  Shipment,
  StockBalanceRow,
} from './types.js';

function notConfigured(name: string): never {
  throw new Error(
    `${name} adapter not yet configured; requires vendor blessing + read-only DB credentials. ` +
      `See docs/mcp-discovery-spec-template.md §5 for the discovery checklist.`,
  );
}

export class DatabaseAdapter implements LegacyAdapter {
  readonly name = 'database';

  async health(): Promise<LegacyHealth> {
    return notConfigured('Database');
  }

  async loginCheck(): Promise<{ ok: boolean; detail?: string }> {
    return notConfigured('Database');
  }

  async searchPartner(_query: string, _limit?: number): Promise<Partner[]> {
    return notConfigured('Database');
  }
  async getPartner(_id: string | number): Promise<Partner | null> {
    return notConfigured('Database');
  }

  async searchProduct(_query: string, _limit?: number): Promise<Product[]> {
    return notConfigured('Database');
  }
  async getProduct(_id: string | number): Promise<Product | null> {
    return notConfigured('Database');
  }

  async getStockBalance(_opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]> {
    return notConfigured('Database');
  }
  async getSalesOrders(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]> {
    return notConfigured('Database');
  }
  async getShipments(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]> {
    return notConfigured('Database');
  }
  async getInvoicesReadonly(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]> {
    return notConfigured('Database');
  }

  async exportTable(_args: ExportTableArgs): Promise<ExportTableResult> {
    return notConfigured('Database');
  }
  async getRecordByFragment(
    _fragment: string | number,
  ): Promise<{ entity_kind: string; record: Record<string, unknown> } | null> {
    return notConfigured('Database');
  }
  async discoverCurrentScreen(): Promise<ScreenInfo> {
    return notConfigured('Database');
  }
}
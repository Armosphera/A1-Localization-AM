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
    `${name} adapter not yet configured; requires vendor docs / operator probe completion. ` +
      `See docs/mcp-discovery-spec-template.md for the discovery checklist.`,
  );
}

export class ApiAdapter implements LegacyAdapter {
  readonly name = 'api';

  async health(): Promise<LegacyHealth> {
    return notConfigured('API');
  }

  async loginCheck(): Promise<{ ok: boolean; detail?: string }> {
    return notConfigured('API');
  }

  async searchPartner(_query: string, _limit?: number): Promise<Partner[]> {
    return notConfigured('API');
  }
  async getPartner(_id: string | number): Promise<Partner | null> {
    return notConfigured('API');
  }

  async searchProduct(_query: string, _limit?: number): Promise<Product[]> {
    return notConfigured('API');
  }
  async getProduct(_id: string | number): Promise<Product | null> {
    return notConfigured('API');
  }

  async getStockBalance(_opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]> {
    return notConfigured('API');
  }
  async getSalesOrders(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]> {
    return notConfigured('API');
  }
  async getShipments(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]> {
    return notConfigured('API');
  }
  async getInvoicesReadonly(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]> {
    return notConfigured('API');
  }

  async exportTable(_args: ExportTableArgs): Promise<ExportTableResult> {
    return notConfigured('API');
  }
  async getRecordByFragment(
    _fragment: string | number,
  ): Promise<{ entity_kind: string; record: Record<string, unknown> } | null> {
    return notConfigured('API');
  }
  async discoverCurrentScreen(): Promise<ScreenInfo> {
    return notConfigured('API');
  }
}
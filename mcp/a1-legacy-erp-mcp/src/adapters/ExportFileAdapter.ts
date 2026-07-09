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
    `${name} adapter not yet configured; requires scheduled ERP export + watcher setup. ` +
      `See docs/mcp-discovery-spec-template.md §3 for the export checklist.`,
  );
}

export class ExportFileAdapter implements LegacyAdapter {
  readonly name = 'export';

  async health(): Promise<LegacyHealth> {
    return notConfigured('ExportFile');
  }

  async loginCheck(): Promise<{ ok: boolean; detail?: string }> {
    return notConfigured('ExportFile');
  }

  async searchPartner(_query: string, _limit?: number): Promise<Partner[]> {
    return notConfigured('ExportFile');
  }
  async getPartner(_id: string | number): Promise<Partner | null> {
    return notConfigured('ExportFile');
  }

  async searchProduct(_query: string, _limit?: number): Promise<Product[]> {
    return notConfigured('ExportFile');
  }
  async getProduct(_id: string | number): Promise<Product | null> {
    return notConfigured('ExportFile');
  }

  async getStockBalance(_opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]> {
    return notConfigured('ExportFile');
  }
  async getSalesOrders(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]> {
    return notConfigured('ExportFile');
  }
  async getShipments(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]> {
    return notConfigured('ExportFile');
  }
  async getInvoicesReadonly(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]> {
    return notConfigured('ExportFile');
  }

  async exportTable(_args: ExportTableArgs): Promise<ExportTableResult> {
    return notConfigured('ExportFile');
  }
  async getRecordByFragment(
    _fragment: string | number,
  ): Promise<{ entity_kind: string; record: Record<string, unknown> } | null> {
    return notConfigured('ExportFile');
  }
  async discoverCurrentScreen(): Promise<ScreenInfo> {
    return notConfigured('ExportFile');
  }
}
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

export class BrowserAdapterDisabledError extends Error {
  constructor() {
    super(
      'browser automation disabled - set LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=true ' +
        'and LEGACY_ERP_OPERATOR_APPROVED=true to enable. Accept the risk of ' +
        'full browser-side state mutation before proceeding.',
    );
    this.name = 'BrowserAdapterDisabledError';
  }
}

const PLAYWRIGHT_NOT_WIRED = 'BrowserAdapter: Playwright not wired in v0.1';

export class BrowserAdapter implements LegacyAdapter {
  readonly name = 'browser';

  constructor(
    private readonly opts: {
      browser_automation_enabled: boolean;
      operator_approved: boolean;
    },
  ) {}

  private checkGate(): void {
    if (!this.opts.browser_automation_enabled || !this.opts.operator_approved) {
      throw new BrowserAdapterDisabledError();
    }
  }

  async health(): Promise<LegacyHealth> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async loginCheck(): Promise<{ ok: boolean; detail?: string }> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async searchPartner(_query: string, _limit?: number): Promise<Partner[]> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getPartner(_id: string | number): Promise<Partner | null> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async searchProduct(_query: string, _limit?: number): Promise<Product[]> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getProduct(_id: string | number): Promise<Product | null> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getStockBalance(_opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getSalesOrders(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getShipments(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getInvoicesReadonly(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async exportTable(_args: ExportTableArgs): Promise<ExportTableResult> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async getRecordByFragment(
    _fragment: string | number,
  ): Promise<{ entity_kind: string; record: Record<string, unknown> } | null> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }

  async discoverCurrentScreen(): Promise<ScreenInfo> {
    this.checkGate();
    throw new Error(PLAYWRIGHT_NOT_WIRED);
  }
}
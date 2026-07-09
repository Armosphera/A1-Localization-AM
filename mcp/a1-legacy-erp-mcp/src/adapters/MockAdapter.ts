import type {
  DeltaCheckpoint,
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

/**
 * In-memory fixture-backed adapter. Used as the default in tests and
 * in any environment where the operator has not yet configured a real
 * LAN probe.
 *
 * The fixture data includes the canonical sample from the v0.1 brief:
 *   - fragment #5781982  →  partner #42  named "Test Partner LLC"
 *   - product SKU-001
 *   - invoice INV-2026-001
 *   - stock on hand for SKU-001
 */
export interface MockFixture {
  partners: Partner[];
  products: Product[];
  stock: StockBalanceRow[];
  salesOrders: SalesOrder[];
  shipments: Shipment[];
  invoices: Invoice[];
  /** Map of URL fragment → {entity_kind, record}. */
  fragments: Record<string, { entity_kind: string; record: Record<string, unknown> }>;
}

export function defaultFixture(): MockFixture {
  const partner42: Partner = {
    id: 42,
    name: 'Test Partner LLC',
    tax_id: '01538921',
    vat_number: '01538921',
    address: '12 Abovyan St, Yerevan 0001, Armenia',
    phone: '+374 11 555 0102',
    email: 'accounts@testpartner.am',
    fragment: 5781982,
  };

  const sku1: Product = {
    id: 'SKU-001',
    sku: 'SKU-001',
    name: 'Standard Office Chair',
    uom: 'pcs',
    list_price: 45000,
    fragment: 'sku-001',
  };

  return {
    partners: [partner42, {
      id: 43,
      name: 'Alpha Holding CJSC',
      tax_id: '01022345',
      vat_number: '01022345',
      address: '5 Baghramyan Ave, Yerevan',
      phone: '+374 11 222 333',
      email: 'info@alpha.am',
    }],
    products: [sku1, {
      id: 'SKU-002',
      sku: 'SKU-002',
      name: 'Ergonomic Desk',
      uom: 'pcs',
      list_price: 120000,
    }],
    stock: [
      { product_id: 'SKU-001', sku: 'SKU-001', warehouse: 'MAIN', quantity: 24, as_of: '2026-07-09T10:00:00Z' },
      { product_id: 'SKU-002', sku: 'SKU-002', warehouse: 'MAIN', quantity: 7, as_of: '2026-07-09T10:00:00Z' },
    ],
    salesOrders: [{
      id: 'SO-1001',
      number: 'SO-1001',
      date: '2026-07-05',
      partner_id: 42,
      partner_name: 'Test Partner LLC',
      amount_total: 450000,
      currency: 'AMD',
      state: 'confirmed',
    }],
    shipments: [{
      id: 'SH-5001',
      number: 'SH-5001',
      date: '2026-07-07',
      sales_order_id: 'SO-1001',
      partner_id: 42,
      state: 'delivered',
    }],
    invoices: [{
      id: 'INV-2026-001',
      number: 'INV-2026-001',
      date: '2026-07-08',
      partner_id: 42,
      amount_total: 495000,
      amount_tax: 45000,
      currency: 'AMD',
      state: 'posted',
    }],
    fragments: {
      '5781982': {
        entity_kind: 'partner',
        record: { ...partner42 },
      },
    },
  };
}

export class MockAdapter implements LegacyAdapter {
  readonly name = 'mock';
  private fixture: MockFixture;
  private credentialsOk: boolean;

  constructor(opts?: { fixture?: MockFixture; credentialsOk?: boolean }) {
    this.fixture = opts?.fixture ?? defaultFixture();
    this.credentialsOk = opts?.credentialsOk ?? true;
  }

  /** Test helper: replace fixture data. */
  setFixture(fixture: MockFixture): void {
    this.fixture = fixture;
  }

  async health(): Promise<LegacyHealth> {
    return {
      ok: this.credentialsOk,
      adapter: this.name,
      detail: this.credentialsOk ? 'mock fixture ready' : 'mock credentials not configured',
      timestamp: new Date().toISOString(),
    };
  }

  async loginCheck(): Promise<{ ok: boolean; detail?: string }> {
    return {
      ok: this.credentialsOk,
      detail: this.credentialsOk ? 'mock login ok' : 'mock credentials refused',
    };
  }

  async searchPartner(query: string, limit = 10): Promise<Partner[]> {
    const q = (query || '').toLowerCase();
    return this.fixture.partners
      .filter((p) =>
        p.name.toLowerCase().includes(q) ||
        (p.tax_id ?? '').includes(q) ||
        (p.email ?? '').toLowerCase().includes(q),
      )
      .slice(0, limit);
  }

  async getPartner(id: string | number): Promise<Partner | null> {
    return this.fixture.partners.find((p) => String(p.id) === String(id)) ?? null;
  }

  async searchProduct(query: string, limit = 10): Promise<Product[]> {
    const q = (query || '').toLowerCase();
    return this.fixture.products
      .filter((p) => p.sku.toLowerCase().includes(q) || p.name.toLowerCase().includes(q))
      .slice(0, limit);
  }

  async getProduct(id: string | number): Promise<Product | null> {
    return this.fixture.products.find((p) => String(p.id) === String(id)) ?? null;
  }

  async getStockBalance(opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]> {
    return this.fixture.stock.filter((s) => {
      if (opts?.warehouse && s.warehouse !== opts.warehouse) return false;
      if (opts?.sku && s.sku !== opts.sku) return false;
      return true;
    });
  }

  async getSalesOrders(opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]> {
    return this.fixture.salesOrders
      .filter((o) => {
        if (opts?.date_from && o.date < opts.date_from) return false;
        if (opts?.date_to && o.date > opts.date_to) return false;
        return true;
      })
      .slice(0, opts?.limit ?? 100);
  }

  async getShipments(opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]> {
    return this.fixture.shipments
      .filter((s) => {
        if (opts?.date_from && s.date < opts.date_from) return false;
        if (opts?.date_to && s.date > opts.date_to) return false;
        return true;
      })
      .slice(0, opts?.limit ?? 100);
  }

  async getInvoicesReadonly(opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]> {
    return this.fixture.invoices
      .filter((i) => {
        if (opts?.date_from && i.date < opts.date_from) return false;
        if (opts?.date_to && i.date > opts.date_to) return false;
        return true;
      })
      .slice(0, opts?.limit ?? 100);
  }

  async exportTable(args: ExportTableArgs): Promise<ExportTableResult> {
    const table = (args.table || '').toLowerCase();
    const limit = args.limit ?? 100;
    let rows: Record<string, unknown>[] = [];
    if (table === 'partners') rows = this.fixture.partners as unknown as Record<string, unknown>[];
    else if (table === 'products')
      rows = this.fixture.products as unknown as Record<string, unknown>[];
    else if (table === 'stock')
      rows = this.fixture.stock as unknown as Record<string, unknown>[];
    else if (table === 'sales_orders' || table === 'sale_orders' || table === 'so')
      rows = this.fixture.salesOrders as unknown as Record<string, unknown>[];
    else if (table === 'shipments')
      rows = this.fixture.shipments as unknown as Record<string, unknown>[];
    else if (table === 'invoices')
      rows = this.fixture.invoices as unknown as Record<string, unknown>[];
    else throw new Error(`unknown table: ${args.table}`);

    if (args.columns && args.columns.length > 0) {
      rows = rows.map((r) => {
        const filtered: Record<string, unknown> = {};
        for (const c of args.columns!) {
          if (c in r) filtered[c] = r[c];
        }
        return filtered;
      });
    }
    rows = rows.slice(0, limit);

    return {
      format: args.format ?? 'json',
      row_count: rows.length,
      rows: args.format === 'csv' ? rows : rows,
      generated_at: new Date().toISOString(),
    };
  }

  async getRecordByFragment(fragment: string | number): Promise<{
    entity_kind: string;
    record: Record<string, unknown>;
  } | null> {
    return this.fixture.fragments[String(fragment)] ?? null;
  }

  async discoverCurrentScreen(): Promise<ScreenInfo> {
    return {
      screen: 'home',
      url: 'mock://home',
      entity_kind: undefined,
    };
  }

  /**
   * Compute a delta since the given checkpoint timestamp. Mock: returns
   * all records whose id matches `since` is irrelevant in v0.1; the
   * method is here so `legacy.delta_since` is wired end-to-end.
   */
  async deltaSince(args: { table: string; since: string }): Promise<DeltaCheckpoint> {
    const result = await this.exportTable({ table: args.table, format: 'json' });
    return {
      since: args.since,
      table: args.table,
      changes: result.rows,
    };
  }
}
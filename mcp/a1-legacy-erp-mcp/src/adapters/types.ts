/**
 * Legacy adapter interface.
 *
 * Each implementation (ApiAdapter, DatabaseAdapter, ExportFileAdapter,
 * HttpFormAdapter, BrowserAdapter, MockAdapter) MUST expose this
 * surface area. v0.1 ships only MockAdapter as a working
 * implementation; all real adapters are stubs that throw.
 *
 * The interface is intentionally read-only. There is no `create*` or
 * `update*` or `delete*` method. Anything that mutates the legacy
 * ERP is out of scope for the discovery phase.
 */

export interface LegacyHealth {
  ok: boolean;
  adapter: string;
  detail?: string;
  timestamp: string;
}

export interface Partner {
  id: string | number;
  name: string;
  tax_id?: string;
  vat_number?: string;
  address?: string;
  phone?: string;
  email?: string;
  fragment?: string | number;
}

export interface Product {
  id: string | number;
  sku: string;
  name: string;
  uom?: string;
  list_price?: number;
  fragment?: string | number;
}

export interface StockBalanceRow {
  product_id: string | number;
  sku: string;
  warehouse?: string;
  quantity: number;
  as_of: string; // ISO timestamp
}

export interface SalesOrder {
  id: string | number;
  number: string;
  date: string;
  partner_id: string | number;
  partner_name?: string;
  amount_total?: number;
  currency?: string;
  state?: string;
}

export interface Shipment {
  id: string | number;
  number: string;
  date: string;
  sales_order_id?: string | number;
  partner_id: string | number;
  state?: string;
}

export interface Invoice {
  id: string | number;
  number: string;
  date: string;
  partner_id: string | number;
  amount_total?: number;
  amount_tax?: number;
  currency?: string;
  state?: string;
}

export interface ExportTableArgs {
  table: string;
  /** Optional column whitelist. */
  columns?: string[];
  /** Optional date range filter (ISO date strings). */
  date_from?: string;
  date_to?: string;
  /** Output format. */
  format?: 'csv' | 'json';
  limit?: number;
}

export interface ExportTableResult {
  format: 'csv' | 'json';
  row_count: number;
  rows: Record<string, unknown>[];
  generated_at: string;
}

export interface ScreenInfo {
  screen: string;
  url?: string;
  /** Detected entity (partner, product, invoice, etc.). */
  entity_kind?: string;
  /** Detected record id, if any. */
  record_id?: string | number;
  /** Detected record fragment (URL hash), if any. */
  fragment?: string | number;
}

export interface DeltaCheckpoint {
  since: string;
  table: string;
  changes: Record<string, unknown>[];
}

export interface ColumnMapping {
  source_column: string;
  target_column: string;
  transform?: string;
}

export interface LegacyAdapter {
  /** Human-readable adapter name (used in audit log + capability report). */
  readonly name: string;

  health(): Promise<LegacyHealth>;
  loginCheck(): Promise<{ ok: boolean; detail?: string }>;

  searchPartner(query: string, limit?: number): Promise<Partner[]>;
  getPartner(id: string | number): Promise<Partner | null>;

  searchProduct(query: string, limit?: number): Promise<Product[]>;
  getProduct(id: string | number): Promise<Product | null>;

  getStockBalance(opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]>;

  getSalesOrders(opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]>;

  getShipments(opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]>;

  getInvoicesReadonly(opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]>;

  exportTable(args: ExportTableArgs): Promise<ExportTableResult>;

  /** Resolve a record by URL fragment, e.g. #5781982. */
  getRecordByFragment(fragment: string | number): Promise<{
    entity_kind: string;
    record: Record<string, unknown>;
  } | null>;

  /** Detect what screen the operator is currently on. */
  discoverCurrentScreen(): Promise<ScreenInfo>;
}
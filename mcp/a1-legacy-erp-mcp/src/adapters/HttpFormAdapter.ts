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
    `${name} adapter not yet configured; requires authenticated ASP.NET WebForms session. ` +
      `See docs/mcp-discovery-spec-template.md §1, §2 for the form discovery checklist. ` +
      `HtmlFormParser utility is bundled for offline analysis of captured HTML.`,
  );
}

/**
 * Utility for parsing ASP.NET WebForms payloads.
 *
 * Extracts hidden form fields (__VIEWSTATE, __EVENTVALIDATION,
 * __VIEWSTATEGENERATOR, __EVENTTARGET, __EVENTARGUMENT) and
 * named form fields from raw HTML, without performing any
 * network I/O. Useful for analyzing captured HTML offline.
 */
export class HtmlFormParser {
  /**
   * Extract all `<input ...>` fields by `name`. Hidden fields included.
   */
  static extractInputs(html: string): Record<string, string> {
    if (!html) return {};
    const result: Record<string, string> = {};
    const re = /<input\b[^>]*>/gi;
    let m: RegExpExecArray | null;
    while ((m = re.exec(html)) !== null) {
      const tag = m[0];
      const name = HtmlFormParser.attr(tag, 'name');
      if (!name) continue;
      const value = HtmlFormParser.attr(tag, 'value') ?? '';
      result[name] = value;
    }
    return result;
  }

  /**
   * Extract the standard ASP.NET WebForms hidden fields.
   */
  static extractWebFormsFields(html: string): {
    __VIEWSTATE?: string;
    __VIEWSTATEGENERATOR?: string;
    __EVENTVALIDATION?: string;
    __EVENTTARGET?: string;
    __EVENTARGUMENT?: string;
    other: Record<string, string>;
  } {
    const inputs = HtmlFormParser.extractInputs(html);
    const known = [
      '__VIEWSTATE',
      '__VIEWSTATEGENERATOR',
      '__EVENTVALIDATION',
      '__EVENTTARGET',
      '__EVENTARGUMENT',
    ] as const;
    const out: {
      __VIEWSTATE?: string;
      __VIEWSTATEGENERATOR?: string;
      __EVENTVALIDATION?: string;
      __EVENTTARGET?: string;
      __EVENTARGUMENT?: string;
      other: Record<string, string>;
    } = { other: {} };
    for (const k of known) {
      if (typeof inputs[k] === 'string') {
        (out as Record<string, unknown>)[k] = inputs[k];
      }
    }
    for (const [k, v] of Object.entries(inputs)) {
      if (!known.includes(k as (typeof known)[number])) {
        out.other[k] = v;
      }
    }
    return out;
  }

  /**
   * Extract `<form ... action="...">` URL.
   */
  static extractFormAction(html: string): string | undefined {
    const m = /<form\b[^>]*>/i.exec(html);
    if (!m) return undefined;
    return HtmlFormParser.attr(m[0], 'action');
  }

  private static attr(tag: string, name: string): string | undefined {
    const re = new RegExp(`\\b${name}\\s*=\\s*"([^"]*)"`, 'i');
    const m = re.exec(tag);
    if (m) return decodeHtmlEntities(m[1]);
    const re2 = new RegExp(`\\b${name}\\s*=\\s*'([^']*)'`, 'i');
    const m2 = re2.exec(tag);
    if (m2) return decodeHtmlEntities(m2[1]);
    return undefined;
  }
}

function decodeHtmlEntities(s: string): string {
  return s
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'");
}

export class HttpFormAdapter implements LegacyAdapter {
  readonly name = 'form';

  async health(): Promise<LegacyHealth> {
    return notConfigured('HttpForm');
  }

  async loginCheck(): Promise<{ ok: boolean; detail?: string }> {
    return notConfigured('HttpForm');
  }

  async searchPartner(_query: string, _limit?: number): Promise<Partner[]> {
    return notConfigured('HttpForm');
  }
  async getPartner(_id: string | number): Promise<Partner | null> {
    return notConfigured('HttpForm');
  }

  async searchProduct(_query: string, _limit?: number): Promise<Product[]> {
    return notConfigured('HttpForm');
  }
  async getProduct(_id: string | number): Promise<Product | null> {
    return notConfigured('HttpForm');
  }

  async getStockBalance(_opts?: { warehouse?: string; sku?: string }): Promise<StockBalanceRow[]> {
    return notConfigured('HttpForm');
  }
  async getSalesOrders(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<SalesOrder[]> {
    return notConfigured('HttpForm');
  }
  async getShipments(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Shipment[]> {
    return notConfigured('HttpForm');
  }
  async getInvoicesReadonly(_opts?: {
    date_from?: string;
    date_to?: string;
    limit?: number;
  }): Promise<Invoice[]> {
    return notConfigured('HttpForm');
  }

  async exportTable(_args: ExportTableArgs): Promise<ExportTableResult> {
    return notConfigured('HttpForm');
  }
  async getRecordByFragment(
    _fragment: string | number,
  ): Promise<{ entity_kind: string; record: Record<string, unknown> } | null> {
    return notConfigured('HttpForm');
  }
  async discoverCurrentScreen(): Promise<ScreenInfo> {
    return notConfigured('HttpForm');
  }
}
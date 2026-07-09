import type { LegacyAdapter, LegacyExportResult, LegacyHealthResult, LegacyRecord } from './LegacyAdapter.js';
import { redactString } from '../security/redaction.js';

export interface AspNetWebFormsConfig {
  url: string;
  username: string;
  password: string;
  realDiscoveryEnabled: boolean;
}

export interface HiddenFormFields {
  viewState?: string;
  eventValidation?: string;
  viewStateGenerator?: string;
  [key: string]: string | undefined;
}

export function extractHiddenFields(html: string): HiddenFormFields {
  const fields: HiddenFormFields = {};
  const inputRe = /<input\b[^>]*type=["']hidden["'][^>]*>/gi;
  const nameRe = /name=["']([^"']+)["']/i;
  const valueRe = /value=["']([^"']*)["']/i;
  for (const match of html.matchAll(inputRe)) {
    const tag = match[0];
    const name = nameRe.exec(tag)?.[1];
    const value = valueRe.exec(tag)?.[1] ?? '';
    if (!name) continue;
    fields[name] = value;
    if (name === '__VIEWSTATE') fields.viewState = value;
    if (name === '__EVENTVALIDATION') fields.eventValidation = value;
    if (name === '__VIEWSTATEGENERATOR') fields.viewStateGenerator = value;
  }
  return fields;
}

export function extractNavigationLinks(html: string): Array<{ href: string; text: string }> {
  const links: Array<{ href: string; text: string }> = [];
  const linkRe = /<a\b[^>]*href=["']([^"']+)["'][^>]*>(.*?)<\/a>/gis;
  for (const match of html.matchAll(linkRe)) {
    const href = match[1].trim();
    const text = match[2].replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
    links.push({ href, text });
  }
  return links;
}

export function summarizeFormControls(html: string): Array<Record<string, string | boolean>> {
  const controls: Array<Record<string, string | boolean>> = [];
  const inputRe = /<(input|select|textarea|button)\b([^>]*)>/gi;
  const attrRe = /([a-zA-Z_:][-a-zA-Z0-9_:.]*)=["']([^"']*)["']/g;
  for (const match of html.matchAll(inputRe)) {
    const tag = match[1].toLowerCase();
    const attrText = match[2];
    const attrs: Record<string, string> = {};
    for (const attr of attrText.matchAll(attrRe)) attrs[attr[1].toLowerCase()] = attr[2];
    const name = attrs.name || attrs.id || '';
    controls.push({
      tag,
      name,
      id: attrs.id || '',
      type: tag === 'input' ? (attrs.type || 'text') : tag,
      hidden: tag === 'input' && (attrs.type || '').toLowerCase() === 'hidden',
      hasValue: Boolean(attrs.value),
    });
  }
  return controls;
}

export class AspNetWebFormsAdapter implements LegacyAdapter {
  constructor(private readonly config: AspNetWebFormsConfig) {}

  private ensureEnabled(): void {
    if (!this.config.realDiscoveryEnabled) {
      throw new Error('Real legacy ERP discovery is disabled. Set LEGACY_ERP_REAL_DISCOVERY_APPROVED=true only during an approved local LAN discovery session.');
    }
  }

  private async fetchHtml(url = this.config.url): Promise<{ response: Response; html: string }> {
    this.ensureEnabled();
    const response = await fetch(url, { method: 'GET', headers: { 'User-Agent': 'A1-Legacy-MCP/0.5' } });
    const html = await response.text();
    return { response, html };
  }

  async healthCheck(): Promise<LegacyHealthResult> {
    const { response } = await this.fetchHtml(this.config.url);
    return {
      ok: response.ok,
      url: this.config.url,
      message: `HTTP ${response.status} ${response.statusText}`,
    };
  }

  async loginCheck(): Promise<{ ok: boolean; message: string }> {
    // Phase 1 intentionally fetches and parses the login page only. A real POST
    // must be added after field names are confirmed during supervised discovery.
    const { response, html } = await this.fetchHtml(this.config.url);
    const hidden = extractHiddenFields(html);
    const linkCount = extractNavigationLinks(html).length;
    const controlCount = summarizeFormControls(html).length;
    return {
      ok: response.ok,
      message: redactString(`Fetched login page. hidden_field_count=${Object.keys(hidden).length}, link_count=${linkCount}, control_count=${controlCount}`),
    };
  }

  async getRecordByFragment(fragment: string): Promise<LegacyRecord | null> {
    const clean = fragment.startsWith('#') ? fragment : `#${fragment}`;
    // Browser fragments are not sent to HTTP servers. We fetch main.aspx and
    // preserve the fragment as screen context until a supervised browser adapter
    // is approved.
    const { response, html } = await this.fetchHtml(this.config.url);
    return {
      key: clean.replace('#', ''),
      model: 'aspnet_webforms_screen',
      payload: {
        httpStatus: response.status,
        fragmentContext: clean,
        redactedHtmlPreview: redactString(html.slice(0, 2000)),
        hiddenFieldNames: Object.keys(extractHiddenFields(html)).filter((name) => !/^viewstate$/i.test(name)),
        formControls: summarizeFormControls(html).slice(0, 100),
        navigationLinks: extractNavigationLinks(html).slice(0, 25),
      },
    };
  }

  async searchPartner(query: string): Promise<LegacyRecord[]> {
    this.ensureEnabled();
    return [{ key: `pending:${query}`, model: 'partner_search', payload: { status: 'requires_approved_screen_mapping' } }];
  }

  async searchProduct(query: string): Promise<LegacyRecord[]> {
    this.ensureEnabled();
    return [{ key: `pending:${query}`, model: 'product_search', payload: { status: 'requires_approved_screen_mapping' } }];
  }

  async getStockBalance(productCode?: string, warehouseCode?: string): Promise<LegacyRecord[]> {
    this.ensureEnabled();
    return [{ key: `${warehouseCode || 'pending'}:${productCode || 'pending'}`, model: 'stock_balance', payload: { status: 'requires_approved_screen_mapping' } }];
  }

  async exportTable(table: string, format: 'csv' | 'json' | 'xml'): Promise<LegacyExportResult> {
    this.ensureEnabled();
    const safeTable = table.replace(/[^a-zA-Z0-9_.-]/g, '');
    const payload = format === 'json'
      ? JSON.stringify([{ table: safeTable, status: 'requires_approved_export_mapping' }])
      : format === 'xml'
        ? `<rows><row table="${safeTable}" status="requires_approved_export_mapping" /></rows>`
        : `table,status\n${safeTable},requires_approved_export_mapping\n`;
    return { table: safeTable, format, rowCount: 1, payload };
  }
}

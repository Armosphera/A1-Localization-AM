import type { Ingestor } from "./types.js";
import { ArlisIngestor } from "./arlis.js";
import { SrcTaxIngestor } from "./srcTax.js";
import { SrcCustomsIngestor } from "./srcCustoms.js";
import { MinistryEconomyIngestor } from "./ministryEconomy.js";
import { ExportDocsIngestor } from "./exportDocs.js";
import { NationalSingleWindowIngestor } from "./nationalSingleWindow.js";
import type { SourceName } from "../schemas/legal-document.js";

/**
 * Returns the full set of 6 ingestors. v0.1 keeps them all behind the
 * `FixtureFileIngestor` base class — each is a stub for the eventual
 * live scraper/API client.
 */
export function createAllIngestors(fixturesPath: string): Record<SourceName, Ingestor> {
  return {
    arlis: new ArlisIngestor(fixturesPath),
    src_tax: new SrcTaxIngestor(fixturesPath),
    src_customs: new SrcCustomsIngestor(fixturesPath),
    ministry_economy: new MinistryEconomyIngestor(fixturesPath),
    export_docs: new ExportDocsIngestor(fixturesPath),
    national_single_window: new NationalSingleWindowIngestor(fixturesPath),
  };
}
import { FixtureFileIngestor } from "./base.js";

/**
 * Export Promotion Agency of Armenia — destination-country checklists.
 */
export class ExportDocsIngestor extends FixtureFileIngestor {
  readonly sourceId = "export_docs" as const;
  constructor(fixturesPath: string) {
    super(fixturesPath, "export_docs");
  }
}
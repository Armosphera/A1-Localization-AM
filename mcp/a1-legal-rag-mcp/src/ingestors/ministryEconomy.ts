import { FixtureFileIngestor } from "./base.js";

/**
 * Ministry of Economy of RA — SME support procedures and grant programs.
 */
export class MinistryEconomyIngestor extends FixtureFileIngestor {
  readonly sourceId = "ministry_economy" as const;
  constructor(fixturesPath: string) {
    super(fixturesPath, "ministry_economy");
  }
}
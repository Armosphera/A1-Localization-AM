import { FixtureFileIngestor } from "./base.js";

/**
 * National Single Window — permit types and licensing procedures.
 */
export class NationalSingleWindowIngestor extends FixtureFileIngestor {
  readonly sourceId = "national_single_window" as const;
  constructor(fixturesPath: string) {
    super(fixturesPath, "national_single_window");
  }
}
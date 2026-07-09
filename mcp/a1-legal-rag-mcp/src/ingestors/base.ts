import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { Ingestor, IngestorError, RawIngestRecord } from "./types.js";
import { SourceName } from "../schemas/legal-document.js";
import { DocumentNormalizer } from "../normalizer.js";

/**
 * Base class for a fixture-file-backed ingestor. Reads all `*.json` files
 * from `<fixturesPath>/<sourceFolder>/` and normalizes each one through
 * the shared `DocumentNormalizer`. Real-network ingest lives in the
 * concrete subclass (not implemented in v0.1).
 */
export abstract class FixtureFileIngestor implements Ingestor {
  abstract readonly sourceId: SourceName;
  protected readonly sourceFolder: string;
  protected readonly fixturesPath: string;
  protected readonly normalizer: DocumentNormalizer;

  constructor(fixturesPath: string, sourceFolder: string) {
    this.fixturesPath = fixturesPath;
    this.sourceFolder = sourceFolder;
    this.normalizer = new DocumentNormalizer();
  }

  async fetch(): Promise<RawIngestRecord[]> {
    const folder = join(this.fixturesPath, this.sourceFolder);
    let files: string[];
    try {
      files = await readdir(folder);
    } catch (err) {
      throw new IngestorError(
        `Could not read fixtures directory '${folder}': ${(err as Error).message}`,
        "INGESTOR_FIXTURE_DIR_MISSING",
      );
    }
    const jsonFiles = files.filter((f) => f.endsWith(".json"));
    if (jsonFiles.length === 0) {
      throw new IngestorError(
        `No fixture files (*.json) found in '${folder}'`,
        "INGESTOR_NO_FIXTURES",
      );
    }
    const records: RawIngestRecord[] = [];
    for (const file of jsonFiles) {
      const filePath = join(folder, file);
      const text = await readFile(filePath, "utf-8");
      let parsed: unknown;
      try {
        parsed = JSON.parse(text);
      } catch (err) {
        throw new IngestorError(
          `Fixture file '${filePath}' is not valid JSON: ${(err as Error).message}`,
          "INGESTOR_INVALID_JSON",
        );
      }
      if (typeof parsed !== "object" || parsed === null) {
        throw new IngestorError(
          `Fixture file '${filePath}' did not contain a JSON object`,
          "INGESTOR_INVALID_SHAPE",
        );
      }
      records.push(parsed as RawIngestRecord);
    }
    return records;
  }

  normalize(record: RawIngestRecord) {
    return this.normalizer.normalize(this.sourceId, record);
  }
}
/**
 * Loads all fixtures from the rag/fixtures tree and returns a flat list of
 * raw records. Tests use this to verify ingestion + schema validation.
 */
import { readdir, readFile } from "node:fs/promises";
import { join, resolve as resolvePath } from "node:path";
import { fileURLToPath } from "node:url";
import { dirname } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));

export const FIXTURES_ROOT = resolvePath(
  __dirname,
  "..",
  "..",
  "..",
  "rag",
  "fixtures",
);

export const ALL_SOURCE_DIRS = [
  "arlis",
  "src_tax",
  "src_customs",
  "ministry_economy",
  "export_docs",
  "national_single_window",
] as const;

export interface LoadedFixture {
  sourceDir: string;
  file: string;
  record: Record<string, unknown>;
}

export async function loadAllFixtures(
  root: string = FIXTURES_ROOT,
): Promise<LoadedFixture[]> {
  const out: LoadedFixture[] = [];
  for (const dir of ALL_SOURCE_DIRS) {
    const folder = join(root, dir);
    const files = (await readdir(folder)).filter((f) => f.endsWith(".json"));
    for (const file of files) {
      const text = await readFile(join(folder, file), "utf-8");
      const record = JSON.parse(text) as Record<string, unknown>;
      out.push({ sourceDir: dir, file, record });
    }
  }
  return out;
}
export interface StagedRecord {
  sourceSystem: string;
  sourceModel: string;
  sourceId: string;
  targetModel: string;
  payload: Record<string, unknown>;
  operation: 'create' | 'update' | 'skip';
  reason?: string;
}

export function previewStage(records: StagedRecord[]) {
  const summary = records.reduce<Record<string, number>>((acc, r) => {
    acc[r.operation] = (acc[r.operation] || 0) + 1;
    return acc;
  }, {});
  return { count: records.length, summary, records };
}

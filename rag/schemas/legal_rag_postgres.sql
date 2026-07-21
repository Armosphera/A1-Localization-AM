-- A1 Legal RAG normalized read model. Raw captures and their signed manifest
-- remain immutable files; this database is a rebuildable projection.
-- Enable pgvector only after an exact embedding model/dimension is certified.

CREATE TABLE IF NOT EXISTS legal_corpus_snapshot (
    corpus_sha256 TEXT PRIMARY KEY CHECK (corpus_sha256 ~ '^[0-9a-f]{64}$'),
    corpus_id TEXT NOT NULL,
    corpus_kind TEXT NOT NULL CHECK (corpus_kind IN ('synthetic_test', 'controlled_development', 'production')),
    source_policy_sha256 TEXT NOT NULL CHECK (source_policy_sha256 ~ '^[0-9a-f]{64}$'),
    manifest_json JSONB NOT NULL,
    as_of_date DATE NOT NULL,
    generated_at DATE NOT NULL,
    production_approved BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS legal_source (
    source_key TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    authority TEXT NOT NULL,
    authority_class TEXT NOT NULL,
    source_type TEXT NOT NULL,
    precedence INTEGER NOT NULL CHECK (precedence > 0),
    max_freshness_days INTEGER NOT NULL CHECK (max_freshness_days BETWEEN 1 AND 366),
    can_support_answers BOOLEAN NOT NULL,
    can_support_high_impact BOOLEAN NOT NULL,
    policy_sha256 TEXT NOT NULL CHECK (policy_sha256 ~ '^[0-9a-f]{64}$')
);

CREATE TABLE IF NOT EXISTS legal_document_version (
    corpus_sha256 TEXT NOT NULL REFERENCES legal_corpus_snapshot(corpus_sha256),
    document_id TEXT NOT NULL,
    source_key TEXT NOT NULL REFERENCES legal_source(source_key),
    source_url TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'repealed', 'superseded', 'draft', 'unknown', 'source_index')),
    language TEXT NOT NULL CHECK (language IN ('hy', 'ru', 'en', 'mixed')),
    retrieved_at DATE NOT NULL,
    status_checked_at DATE NOT NULL,
    effective_from DATE,
    effective_to DATE,
    act_number TEXT NOT NULL DEFAULT '',
    version_label TEXT NOT NULL,
    citation_anchor TEXT NOT NULL,
    content_sha256 TEXT NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    tags TEXT[] NOT NULL DEFAULT '{}',
    conflict_group TEXT NOT NULL DEFAULT '',
    position_key TEXT NOT NULL DEFAULT '',
    conflict_resolved BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (corpus_sha256, document_id),
    CHECK ((conflict_group = '') = (position_key = '')),
    CHECK (effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from)
);

CREATE TABLE IF NOT EXISTS legal_chunk (
    corpus_sha256 TEXT NOT NULL,
    document_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    article_number TEXT NOT NULL DEFAULT '',
    section_title TEXT NOT NULL DEFAULT '',
    chunk_text TEXT NOT NULL,
    chunk_sha256 TEXT NOT NULL CHECK (chunk_sha256 ~ '^[0-9a-f]{64}$'),
    citation_anchor TEXT NOT NULL,
    tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(chunk_text, ''))) STORED,
    PRIMARY KEY (corpus_sha256, document_id, chunk_index),
    FOREIGN KEY (corpus_sha256, document_id)
        REFERENCES legal_document_version(corpus_sha256, document_id)
);

CREATE INDEX IF NOT EXISTS legal_chunk_tsv_idx ON legal_chunk USING GIN (tsv);
CREATE INDEX IF NOT EXISTS legal_document_source_idx ON legal_document_version(source_key);
CREATE INDEX IF NOT EXISTS legal_document_status_idx ON legal_document_version(status, status_checked_at);

CREATE TABLE IF NOT EXISTS legal_answer_audit (
    request_id TEXT PRIMARY KEY,
    actor_id BIGINT NOT NULL,
    company_id BIGINT NOT NULL,
    request_sha256 TEXT NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
    result_sha256 TEXT NOT NULL CHECK (result_sha256 ~ '^[0-9a-f]{64}$'),
    corpus_sha256 TEXT NOT NULL REFERENCES legal_corpus_snapshot(corpus_sha256),
    as_of_date DATE NOT NULL,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('normal', 'high')),
    refusal BOOLEAN NOT NULL,
    reason_code TEXT NOT NULL,
    cited_document_ids TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION a1_legal_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'A1 legal corpus rows are immutable; publish a new corpus snapshot';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS legal_corpus_snapshot_immutable ON legal_corpus_snapshot;
CREATE TRIGGER legal_corpus_snapshot_immutable
BEFORE UPDATE OR DELETE ON legal_corpus_snapshot
FOR EACH ROW EXECUTE FUNCTION a1_legal_immutable();

DROP TRIGGER IF EXISTS legal_document_version_immutable ON legal_document_version;
CREATE TRIGGER legal_document_version_immutable
BEFORE UPDATE OR DELETE ON legal_document_version
FOR EACH ROW EXECUTE FUNCTION a1_legal_immutable();

DROP TRIGGER IF EXISTS legal_chunk_immutable ON legal_chunk;
CREATE TRIGGER legal_chunk_immutable
BEFORE UPDATE OR DELETE ON legal_chunk
FOR EACH ROW EXECUTE FUNCTION a1_legal_immutable();

DROP TRIGGER IF EXISTS legal_answer_audit_immutable ON legal_answer_audit;
CREATE TRIGGER legal_answer_audit_immutable
BEFORE UPDATE OR DELETE ON legal_answer_audit
FOR EACH ROW EXECUTE FUNCTION a1_legal_immutable();

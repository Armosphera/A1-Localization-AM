-- A1 Legal RAG MCP PostgreSQL schema skeleton.
-- Production should enable pgvector before using embeddings:
-- CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS legal_source (
    id BIGSERIAL PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    source_name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    authority TEXT,
    jurisdiction TEXT DEFAULT 'AM',
    source_type TEXT NOT NULL,
    update_policy TEXT DEFAULT 'manual',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS legal_ingestion_run (
    id BIGSERIAL PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES legal_source(id),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'running',
    fetched_count INTEGER NOT NULL DEFAULT 0,
    error_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS legal_document (
    id BIGSERIAL PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES legal_source(id),
    ingestion_run_id BIGINT REFERENCES legal_ingestion_run(id),
    source_url TEXT NOT NULL,
    source_type TEXT NOT NULL,
    jurisdiction TEXT DEFAULT 'AM',
    authority TEXT,
    act_number TEXT,
    title_hy TEXT,
    title_ru TEXT,
    title_en TEXT,
    adopted_date DATE,
    effective_date DATE,
    status TEXT,
    version_hash TEXT NOT NULL,
    language TEXT,
    topic_tags TEXT[] DEFAULT '{}',
    export_tags TEXT[] DEFAULT '{}',
    business_function_tags TEXT[] DEFAULT '{}',
    sector_tags TEXT[] DEFAULT '{}',
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(source_url, version_hash)
);

CREATE TABLE IF NOT EXISTS legal_chunk (
    id BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL REFERENCES legal_document(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    article_number TEXT,
    section_title TEXT,
    chunk_text TEXT NOT NULL,
    citation_anchor TEXT,
    page_number INTEGER,
    paragraph_number INTEGER,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(chunk_text, ''))) STORED,
    -- embedding vector(1536), -- enable after pgvector dimension is selected
    UNIQUE(document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS legal_chunk_tsv_idx ON legal_chunk USING GIN (tsv);
CREATE INDEX IF NOT EXISTS legal_document_source_idx ON legal_document(source_id);
CREATE INDEX IF NOT EXISTS legal_document_status_idx ON legal_document(status);

CREATE TABLE IF NOT EXISTS legal_answer_log (
    id BIGSERIAL PRIMARY KEY,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    cited_document_ids BIGINT[] NOT NULL DEFAULT '{}',
    model TEXT,
    risk_level TEXT DEFAULT 'normal',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

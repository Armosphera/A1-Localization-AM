# Legal source acquisition

This runbook covers the development-only C4 acquisition layer for the A1
Community Copilot. It does not approve a production corpus, public
redistribution, model training, or a sold connector bundle.

## Source profiles

| Source | Source key | Capture profile | Current boundary |
|---|---|---|---|
| ARLIS | `arlis` | Protected official content | One allowlisted act per request; raw body remains owner-only. |
| SRC / Petekamutner | `src-tax-customs` | Protected official content | One allowlisted public item per request; content-scope review is mandatory. |
| DataLex | `datalex` | Metadata only | Privacy and precedential-status review are mandatory; page body is discarded. |
| Accountant.am | `accountant-am` | Metadata only | Title, description and canonical link only; article body and embedding are disabled. |

The exact machine contracts are:

- `data/governance/legal_rag_source_policy_v1.json` for runtime authority and
  precedence;
- `data/governance/legal_source_development_policy.json` for acquisition modes
  and content classes; and
- `data/governance/legal_source_terms_registry_v1.json` for source-specific
  rights dispositions and evidence bindings; and
- `data/governance/legal_source_rights_evidence_v1.json` for the value-free,
  dated terms/robots capture manifest.

## Preflight

Create one exact-schema request outside tracked paths or below ignored
`private/`. Never place downloaded source text, extracted text, passages, or
credentials in Git.

```bash
python3 scripts/legal_source_intake_policy.py --request private/legal_sources/intake/request.json
```

The preflight rejects unknown hosts, URL credentials, non-HTTPS URLs,
ambiguous encoded paths, unregistered content classes, bulk crawling, personal
data outside the exact review rule, training, redistribution, and production
activation.

## Official raw capture

Use only for an ARLIS or SRC request whose mode is
`single_document_https`:

```bash
python3 scripts/acquire_legal_source.py \
  --request private/legal_sources/intake/request.json
```

The transport resolves and pins a public IP, preserves TLS hostname
verification, rejects private/link-local/reserved addresses, revalidates every
redirect, accepts only bounded allowlisted media types, retries transient
failures at most three times, and atomically writes mode-0600 evidence below a
mode-0700 source directory. Cookies and arbitrary headers are not retained.

For ARLIS HTML, extract only the verified act body:

```bash
python3 scripts/extract_arlis_act.py \
  --acquisition private/legal_sources/arlis_am/<acquisition-id>
```

Extraction remains `machine_extracted_unreviewed` until the exact text and
metadata are reviewed. A changed source creates a new immutable acquisition;
accepted evidence is never edited in place.

## Metadata-only capture

Use for DataLex or Accountant.am requests whose mode is
`single_document_metadata_https`:

```bash
python3 scripts/acquire_legal_source_metadata.py \
  --request private/legal_sources/intake/request.json
```

The fetch is bounded in memory. Only the normalized title, description,
canonical URL, page language, response hash and value-free receipt are stored.
The fetched page body is never written. This output supports discovery and
official-source cross-checking only; it cannot be promoted as answer text.

## Verification

```bash
make copilot-source-validate
python3 scripts/acquire_legal_source.py --verify <raw-acquisition-directory>
python3 scripts/acquire_legal_source_metadata.py --verify <metadata-acquisition-directory>
python3 scripts/legal_corpus_snapshot.py --verify <protected-snapshot-directory>
```

Do not publish a runtime index until the exact corpus passes the immutable
legal-RAG manifest, temporal/status/conflict checks, Armenian evaluation,
source-specific rights snapshots, review, native-Linux provider certification,
and a separately signed provider tuple.

## Current hold

All four sources remain `HOLD` for production corpus distribution. The current
terms registry binds the completed 2026-07-19 source-specific terms and robots
evidence and keeps `body_promotion_permitted` false. ARLIS and DataLex had no
root robots file; SRC and Accountant.am exposed allow-all crawl signals. Those
signals do not grant commercial reuse or redistribution rights. Owner
authorization permits controlled development; it does not replace written
source rights or an accepted legal basis for a sold corpus.

See `docs/runbooks/legal_source_rights_evidence.md` for recapture and
verification instructions.

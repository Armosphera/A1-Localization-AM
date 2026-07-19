# Community Copilot C2 Corpus Foundation

**Status:** optional post-RC3 development-only foundation

**Release effect:** none; RC3, every release graph, runtime integration, and
production release remain unchanged and disabled.

## Result

The C2 tooling now converts already acquired and policy-approved local source
files into deterministic, protected corpus snapshots. It does not fetch a URL,
call a model, connect to Odoo, or grant a source right. No external source body
was acquired or committed for this checkpoint; the acceptance fixture is
A1-authored synthetic Armenian text.

The implementation is `scripts/legal_corpus_snapshot.py`. Its `build` command:

1. validates the exact C1D owner authorization and development policy;
2. evaluates one intake request per document and rejects bulk crawling, model
   training, redistribution, personal data, unknown hosts, and unapproved uses;
3. requires non-synthetic source bodies and build specs to stay outside Git or
   below ignored `private/`;
4. hashes and retains the original bytes without transforming them;
5. normalizes separately extracted strict UTF-8 text to NFC and deterministic
   paragraph boundaries;
6. creates bounded content-addressed passages without splitting away the
   document's authority, effective-date, or version metadata;
7. binds publication dates, effective periods, and closed non-overlapping
   supersession lineage;
8. writes one atomic snapshot with canonical `manifest.json`, complete
   `checksums.sha256`, policy/authorization hashes, original objects, normalized
   text objects, and document payloads; and
9. applies owner-only directory and file modes and verifies the result before
   returning it.

Rebuilding the same synthetic spec yields snapshot
`b20255b78b9bcb2ff7213de7760761d47db8540146d34d92bda8b9ca00904bd4`
and manifest SHA-256
`0c7b9a0fbd381b5e805830de08eafc517dadeb89980fb86e03b95ac226351fbe`.

## Verification

`make copilot-source-validate` proves:

- byte-identical and idempotent rebuilds;
- one synthetic document and two bounded passages;
- complete file, object, document, policy, and aggregate hash verification;
- rejection after object tampering;
- rejection of model-training, redistribution, bulk-crawl, and production flags;
- rejection of symlink source inputs and tracked non-synthetic source bodies;
- owner-only directory/file modes;
- canonical UTF-8 normalization and deterministic long-passage splitting; and
- closed, acyclic, non-overlapping supersession lineage.

## Boundaries

- No external source body, snippet, embedding, or generated summary enters Git.
- No network or model library is imported by the builder.
- The builder accepts source files only after C1D intake-policy approval.
- A successful snapshot is development evidence, not permission to distribute
  or activate the corpus in a sold product.
- Model training and fine-tuning remain prohibited.
- Runtime integration remains disabled; production release remains disabled.
- Source-specific terms and robots snapshots, a rights-cleared production
  corpus, exact content review, full Armenian evaluation, native-Linux provider
  evidence, and a signed provider tuple remain open.

## Next Evidence

For the first real development document, the operator must place the source,
extracted text, intake request, and corpus spec under the protected ignored
store, record exact authority/effective-date metadata, run the policy preflight,
build the snapshot, and inspect its metadata-only receipt. That action must stay
inside the existing C1D content-class allowlist and cannot promote the snapshot
to production.

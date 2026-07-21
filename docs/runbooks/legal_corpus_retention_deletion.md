# Legal Corpus Retention And Deletion

This runbook applies to optional post-RC3 legal-corpus snapshots created below
the ignored protected store. It does not authorize source acquisition,
production activation, model training, or deletion by automation.

## Retention Contract

1. Keep each corpus snapshot in a separate owner-only directory under an
   encrypted local volume. Production deployments must use a separately
   approved encrypted storage location and key custodian.
2. Retain the original source object, normalized UTF-8 object, document payload,
   canonical manifest, and checksum inventory as one indivisible snapshot.
3. Never edit a snapshot in place. An amendment, corrected extraction, changed
   effective period, or policy version produces a new snapshot and explicit
   supersession lineage.
4. Keep external source bodies, passages, and embeddings out of Git, release
   bundles, support tickets, telemetry, and model-training datasets.
5. Review retention when source permission changes, an act is withdrawn, a
   correction request is received, the deployment ends, or the approved review
   date arrives.

## Freeze And Identify

1. Disable the snapshot in the separate active-corpus registry before removal.
2. Run the verifier and retain only its metadata result:

   ```bash
   .venv/bin/python scripts/legal_corpus_snapshot.py verify \
     --snapshot private/legal_corpus/<exact-snapshot-directory>
   ```

3. Record the exact snapshot ID, manifest SHA-256, corpus/version, document IDs,
   source IDs, authority classes, effective periods, reason, requester,
   approver, operator, and planned deletion timestamp. Do not copy passage text
   into the record.
4. Confirm that no running MCP, gateway, evaluation, or Odoo process references
   the snapshot.

## Remove Copies

Deletion is an explicit operator action after approval; the corpus tool does not
offer a recursive delete command.

1. Remove the exact snapshot directory from the active encrypted store.
2. Remove derived vector indexes, lexical indexes, caches, temporary extraction
   files, and local evaluation copies that cite the same snapshot ID.
3. **Backup copies** must be handled under the backup retention policy. Record
   either their exact expiry date or the approved backup-set destruction event.
4. For SSDs and copy-on-write filesystems, file overwrite is not reliable.
   **Cryptographic erasure** by destroying or rotating the snapshot-specific
   encryption key is the required high-assurance method when the deployment
   storage architecture provides one.
5. Do not delete a shared volume key if it would destroy unrelated customer or
   product data. Escalate to the operator's approved storage procedure.

## Verify And Receipt

1. Confirm the snapshot path and every derived index path are absent.
2. Search metadata registries by snapshot ID and ensure none remains active.
3. Restart the model-off retrieval service and prove that a request naming the
   removed snapshot fails closed without falling back to another version.
4. Create a value-free **deletion receipt** containing the pre-deletion
   manifest SHA-256, snapshot ID, removal timestamp, operator, approval
   identity, reason, derived-copy status, backup expiry/destruction status, and
   verification result.
5. Store the receipt under protected release/legal evidence. A receipt may be
   tracked only when it contains no source body, passage, personal data,
   credentials, private path, or customer secret.

Deletion is complete only when active storage, derived indexes, caches, and the
applicable backup-retention obligation are all resolved. A deleted source may
not be silently reacquired; it must pass a new C1D intake decision and create a
new immutable snapshot.

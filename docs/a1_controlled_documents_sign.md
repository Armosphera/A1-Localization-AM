# A1 Controlled Documents and Sign-Off

## Product boundary

`a1_suite_documents_sign` is the A1-owned Community baseline for controlled
documents and authenticated internal sign-off. It replaces neither a qualified
trust service nor a full collaborative DMS. It contains no Odoo Enterprise
source and does not install the held OCA `sign_oca` module.

The default product graph provides:

- company-scoped folders and categories;
- owner-controlled publication and archiving;
- immutable file versions with exact byte length, MIME contract, content
  SHA-256, evidence UUID, and evidence hash;
- separate latest and published version identities;
- authenticated internal sign-off requests bound to exactly one published
  version;
- explicit consent, typed-name acknowledgement, expiry, decline, cancellation,
  and supersession behavior;
- hash-chained, append-only audit events;
- Armenian and Russian catalogs generated from the exact Odoo export; and
- zero native accounting, payment, bank, analytic, or valuation writes.

## Roles

| Role | Authority |
|---|---|
| Document User | Read company documents, create owned drafts, add immutable versions to owned drafts, and decide only sign-offs assigned to that user. |
| Document Manager | Configure folders/categories, manage company drafts, and create internal sign-off requests. |
| Document Owner Approver | All manager rights plus final publication, archive, and restore-to-draft authority. |

Every model is restricted to the user's allowed companies. A sign-off is
visible only to its signer, requester, or a document manager in that company.
The model method verifies the authenticated Odoo user again, so visibility does
not grant authority to decide for another signer.

## Evidence lifecycle

1. A user creates a draft document.
2. The owner or a document manager uploads an approved MIME type. A1 decodes
   the base64 payload, enforces the 16 MiB limit, checks the file signature,
   computes the content and evidence hashes, and appends a `version_added`
   audit event.
3. A Document Owner Approver publishes the latest version. The published
   identity remains separate from any later draft version.
4. A manager requests an internal sign-off for a company user. The request
   copies the exact content and evidence hashes and receives a unique pending
   identity.
5. Only the assigned authenticated user may sign or decline. The decision hash
   binds the request UUID, user identity, exact version hashes, time, assurance
   policy, consent, and typed name or decline reason.
6. Publishing a newer version cancels every pending request for the previous
   version without rewriting signed evidence. Expired requests are closed by a
   deterministic hourly cron.

Document, version, request, and audit rows cannot be deleted through the
application. Published metadata, all versions, decisions, and audit events are
immutable. Workflow writes use in-process sentinel objects that cannot be
forged through JSON-RPC context. Unique database constraints prevent concurrent
pending-request duplication and audit-chain branching.

## File boundary

The first certified baseline accepts:

- PDF;
- UTF-8 text and CSV;
- DOCX and XLSX OpenXML containers; and
- PNG and JPEG images.

Path-like file names, invalid base64, MIME/signature mismatches, duplicate
bytes for the same document, and payloads over 16 MiB fail closed. Files are
stored on the immutable version model rather than as mutable chatter
attachments.

## Legal and parity limits

A1 internal sign-off records authenticated acknowledgement inside the customer's
Odoo deployment. It is **not a qualified electronic signature** and must not be
marketed as one. The current module has no public token, portal route, reusable
access secret, external signer, OTP, certificate, biometric, or remote trust
provider surface.

External/customer signatures, Armenian qualified-signature legal validation,
certificate and timestamp authority integration, public document requests,
OCR, collaborative editing, check-in/check-out, and external sharing require
separate security, privacy, legal, native-Linux, and release certification.
The six critical findings recorded in
`docs/oca_documents_sign_security_hold.md` continue to keep `sign_oca` outside
every A1 product graph.

## Verification

The module's Odoo tests cover owner-only publication, immutable evidence,
chained audit hashes, exact-version supersession, signer impersonation denial,
cross-company isolation, decline/expiration, file-contract rejection,
client-context spoofing, and zero native accounting rows.

Run the default clean and clone-upgrade gates through:

```bash
python3 scripts/run_odoo_install_harness.py --mode docker
python3 scripts/run_odoo_install_harness.py --mode docker-upgrade
```

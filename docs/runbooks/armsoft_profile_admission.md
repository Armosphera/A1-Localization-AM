# Armsoft Exact Profile Admission

## Purpose

This gate decides whether one exact customer Armsoft product and build may move
forward to customer-specific adapter certification. It is not a compatibility
guess and it never enables production.

The public, hash-locked policy is
`connectors/a1_armsoft_mirror/profile_admission_policy.json`. Requests and
receipts stay under the customer's ignored `private/` namespace. They must be
canonical JSON, stored in an owner-only directory, and use file mode `0600`.
Do not put credentials, database names, people, phone numbers, or raw customer
data in either file.

## Admission Classes

`recent_vendor_supported_candidate` requires:

- exact product family, product, edition, version, and build;
- an evidenced release date no earlier than two calendar years before the
  evaluation date and not in the future;
- distinct hashes for product identity, vendor support, source rights,
  interface entitlement, and a read-only capability probe;
- the exact selected mode, adapter ID, and current adapter-contract hash.

`legacy_customer_exact_profile_candidate` requires the same exact identity and
evidence plus a distinct customer-specific legacy-exception evidence hash. It
does not require a public release date when one cannot be established. Legacy
Accountant profiles are admitted only for `file_import` or `database_mirror`.
They cannot use `online_api` or `hybrid`.

The confirmed Accountant 7.3.33 build `R18 6C0E0755` is therefore a legacy
candidate. This records what the customer actually runs; it does not claim
that every 7.3.33 database has the same schema or is already compatible.

## Request

Use the exact keys enforced by `ProfileAdmissionRequest`. The request includes:

- stable request/profile IDs and profile generation;
- product family plus exact product, edition, version, build, and optional
  release date;
- `vendor_supported` or `legacy_customer_exception`;
- selected mode, adapter ID, source-profile hash, and adapter-contract hash;
- separate SHA-256 evidence identities for capability, product identity,
  support, source rights, entitlement, and any legacy exception;
- a current UTC request timestamp;
- the fixed controls `approved_read_only=true`, `network_exposed=false`,
  `automatic_failover=false`, `source_writes=false`, and
  `native_odoo_accounting_writes=false`.

The request is valid for no more than 31 days. Placeholder version values such
as `unknown` or `pending`, reused evidence hashes, permissive files, symlinks,
non-canonical JSON, stale requests, and mismatched adapter contracts fail
closed.

## Generate A Candidate Receipt

```sh
chmod 700 /absolute/private/customer/admission
chmod 600 /absolute/private/customer/admission/profile-admission-request.json

PYTHONPATH=connectors/a1_armsoft_mirror \
  python3 -m a1_armsoft_mirror \
    --admit-profile \
      /absolute/private/customer/admission/profile-admission-request.json \
    --admission-output \
      /absolute/private/customer/admission/profile-admission-receipt.json
```

The output file must not already exist. The command creates it with mode
`0600`. Its validity is limited to 31 days and it contains hashes rather than
raw request/profile IDs. Recreate the request and receipt after any profile,
mode, adapter, policy, contract, support, entitlement, or evidence change.

## What Admission Does Not Do

A passing receipt means only `PASS_PROFILE_ADMISSION_CANDIDATE`. It does not:

- load or test a credential;
- connect to Armsoft;
- expose a service to the network;
- start a file watcher, SQL worker, API acquisition, hybrid comparison, or
  schedule;
- advance any cursor;
- publish a mirror, report, supplier balance, cash flow, or P&L;
- create native Odoo accounting, stock, payment, bank, asset, or valuation
  records;
- replace H5, source-rights, customer Linux, full source-to-A1 reconciliation,
  or signed release/activation evidence.

The admission receipt becomes one evidence input to those later gates. Runtime
activation must continue to fail closed until the exact customer profile has
passed every mode-specific and common gate listed in the policy.

## Bind The Selection And Activation

While the candidate receipt is valid, create a schema-v2 source selection that
binds the exact adapter-profile file hash plus the policy hash, semantic request
hash, canonical receipt-file hash, and `source_identity_sha256` from the
receipt. Keep the request, receipt, selection, and adapter profile owner-only at
mode `0600`; none may contain credentials.

SQL and online activation validate the request and receipt again, prove that
their exact product/version/mode/profile identity matches the selected adapter,
and include the complete source-selection binding in the signed activation
body. An activation cannot outlive the admission receipt. Inferred legacy SQL
selection and explicit schema-v1 selection remain migration/lab inputs only and
are rejected at reconciliation and signed-activation boundaries.

## Official Interface References

- [Accountant 9 REST API](https://online.armsoft.am/acc7/rest_api.htm)
- [Accountant 9 API-key setup](https://online.armsoft.am/acc7/rest_api_getting_key.htm)
- [Accountant 7 SOAP end of support](https://online.armsoft.am/acc7/web-service.htm)

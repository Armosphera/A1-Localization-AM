# v0.3 UAT Test Plan

## Goal

Confirm that the prototype obeys the approved project boundaries before moving to local discovery or Odoo installation work.

## Test 1 — Finance validator accepts balanced file

Input: `tests/fixtures/armsoft_balanced_journal.csv`.

Expected: status `validated`, zero errors, debit total equals credit total.

## Test 2 — Finance validator quarantines unbalanced file

Input: `tests/fixtures/armsoft_unbalanced_journal.csv`.

Expected: status `quarantined`, error code `unbalanced_batch`.

## Test 3 — Odoo import wizard stages only

Input: same balanced CSV through `a1.armsoft.import.wizard`.

Expected: batch created in `draft`; no legal accounting entry posted; user manually runs validation.

## Test 4 — Reporting ledger is import-controlled

Expected: normal users can read reporting ledger but cannot create/edit/delete lines.

## Test 5 — Legacy ERP MCP mock mode

Expected: `legacy.health_check`, `legacy.login_check`, and `legacy.get_record_by_fragment` return mock results only; no LAN call is made.

## Test 6 — Legacy ERP real discovery blocked

Expected: non-mock adapter fails unless `LEGACY_ERP_REAL_DISCOVERY_APPROVED=true`.

## Test 7 — Legal RAG citations

Expected: `legal.answer` or offline `legal_rag_engine.py answer` returns citations for indexed topics and refuses unindexed topics.

## Test 8 — Secret scan

Expected: repository contains no real legacy password.

## Pass criteria

All tests pass through `bash scripts/test.sh`. Any secret leak, real ERP call, accounting posting, or uncited legal answer is a hard failure.

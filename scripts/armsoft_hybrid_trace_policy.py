#!/usr/bin/env python3
"""Validate one owner-only Armsoft REST-to-SQL hybrid trace policy."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantApiProfile,
    HybridTraceCoveragePolicy,
    HybridTraceProjectionContract,
)
from a1_armsoft_mirror.errors import ArmsoftMirrorError  # noqa: E402


def validate_policy(*, profile_path: Path, policy_path: Path) -> dict:
    online_contract = AccountantApiContract.load()
    profile = AccountantApiProfile.load(profile_path, contract=online_contract)
    projection_contract = HybridTraceProjectionContract.load()
    policy = HybridTraceCoveragePolicy.load(
        policy_path,
        profile=profile,
        projection_contract=projection_contract,
    )
    dispositions = {"exact-trace-required": 0, "sql-journal-only": 0}
    route_authority_count = 0
    for control in policy.document_types.values():
        dispositions[control.disposition] += 1
        route_authority_count += control.route_authority_sha256 is not None
    return {
        "status": "PASS_NONPUBLISHING_HYBRID_TRACE_POLICY",
        "policy_id": policy.policy_id,
        "policy_generation": policy.policy_generation,
        "policy_sha256": policy.digest,
        "profile_id": profile.profile_id,
        "profile_generation": profile.profile_generation,
        "profile_sha256": profile.digest,
        "projection_contract_sha256": projection_contract.digest,
        "document_type_count": len(policy.document_types),
        "dispositions": dispositions,
        "route_authority_count": route_authority_count,
        "financial_source": "authoritative_sql_mirror",
        "online_projection": "trace_only",
        "production_publication_eligible": False,
        "production_cursor_advanced": False,
        "native_odoo_accounting_writes": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        result = validate_policy(profile_path=arguments.profile, policy_path=arguments.policy)
    except (ArmsoftMirrorError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

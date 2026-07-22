#!/usr/bin/env python3
"""Validate one owner-only, exact-version Armsoft hybrid route authority."""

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
    AccountantDocumentDetailContract,
    AccountantDocumentDetailProfile,
    HybridReconciliationContract,
    HybridRouteAuthority,
    MirrorContract,
)
from a1_armsoft_mirror.canonical import digest  # noqa: E402
from a1_armsoft_mirror.errors import ArmsoftMirrorError  # noqa: E402


def validate_authority(*, profile_path: Path, document_profile_path: Path, authority_path: Path) -> dict:
    online_contract = AccountantApiContract.load()
    mirror_contract = MirrorContract.load()
    document_contract = AccountantDocumentDetailContract.load()
    profile = AccountantApiProfile.load(profile_path, contract=online_contract)
    document_profile = AccountantDocumentDetailProfile.load(
        document_profile_path,
        base_profile=profile,
        contract=document_contract,
    )
    hybrid_contract = HybridReconciliationContract.load(
        online_contract=online_contract,
        document_contract=document_contract,
        mirror_contract=mirror_contract,
    )
    authority = HybridRouteAuthority.load(
        authority_path,
        document_profile=document_profile,
        contract=hybrid_contract,
    )
    return {
        "status": "PASS_NONPUBLISHING_ROUTE_AUTHORITY",
        "authority_sha256": authority.digest,
        "profile_identity_sha256": digest(
            {
                "profile_id": profile.profile_id,
                "profile_generation": profile.profile_generation,
                "source_company_code": profile.source_company_code,
                "source_product": profile.source_product,
                "source_edition": profile.source_edition,
                "source_version": profile.source_version,
                "source_build": profile.source_build,
            }
        ),
        "document_profile_sha256": document_profile.digest,
        "hybrid_contract_sha256": hybrid_contract.digest,
        "route_count": len(authority.route_bindings),
        "document_type_count": sum(len(item.document_types) for item in authority.route_bindings.values()),
        "routes": sorted(authority.route_bindings),
        "candidate_projection_only": True,
        "production_publication_eligible": False,
        "native_odoo_accounting_writes": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--document-profile", type=Path, required=True)
    parser.add_argument("--authority", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        result = validate_authority(
            profile_path=arguments.profile,
            document_profile_path=arguments.document_profile,
            authority_path=arguments.authority,
        )
    except (ArmsoftMirrorError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Fail-closed owner, profile, transport, and local-storage policy."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from a1_armsoft_mirror.errors import AuthorizationError, ContractError

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
TOOLS = frozenset(
    {
        "a1.armsoft.reconcile",
        "a1.armsoft.request_source_mode",
        "a1.armsoft.supplier_balances",
        "a1.armsoft.sync_now",
        "a1.armsoft.sync_status",
        "a1.armsoft.source_mode_status",
        "a1.armsoft.trace_document",
        "a1.armsoft.trace_supplier",
        "a1.armsoft.unmapped_records",
    }
)


def _disabled(values: Mapping[str, str], key: str) -> bool:
    return values.get(key, "false").strip().casefold() in {"0", "false", "no", "off"}


@dataclass(frozen=True)
class RuntimePolicy:
    actor: str
    role: str
    profile_id: str
    allowed_profiles: frozenset[str]
    mirror_database: Path
    odoo_company_id: int | None = None
    odoo_owner_user_ids: frozenset[int] = frozenset()
    odoo_peer_uid: int | None = None
    display_labels_file: Path | None = None
    online_application_database: Path | None = None
    online_application_queue_database: Path | None = None
    hybrid_trace_database: Path | None = None
    hybrid_publication_database: Path | None = None

    @classmethod
    def from_env(cls, environment: Mapping[str, str] | None = None) -> RuntimePolicy:
        values = os.environ if environment is None else environment
        actor = values.get("A1_MCP_ACTOR", "").strip()
        role = values.get("A1_MCP_ROLE", "").strip()
        profile_id = values.get("A1_ARMSOFT_PROFILE", "").strip()
        allowed = frozenset(
            part.strip()
            for part in values.get("A1_ARMSOFT_ALLOWED_PROFILES", "").split(",")
            if part.strip()
        )
        database_value = values.get("A1_ARMSOFT_MIRROR_DB", "").strip()
        company_value = values.get("A1_ARMSOFT_ODOO_COMPANY_ID", "").strip()
        owner_user_values = [
            value.strip()
            for value in values.get("A1_ARMSOFT_ODOO_OWNER_USER_IDS", "").split(",")
            if value.strip()
        ]
        peer_uid_value = values.get("A1_ARMSOFT_ODOO_PEER_UID", "").strip()
        labels_value = values.get("A1_ARMSOFT_DISPLAY_LABELS", "").strip()
        online_application_value = values.get("A1_ARMSOFT_ONLINE_APPLICATION_DB", "").strip()
        online_queue_value = values.get("A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB", "").strip()
        hybrid_trace_value = values.get("A1_ARMSOFT_HYBRID_TRACE_DB", "").strip()
        hybrid_publication_value = values.get("A1_ARMSOFT_HYBRID_PUBLICATION_DB", "").strip()
        if not SAFE_ID.fullmatch(actor) or not SAFE_ID.fullmatch(profile_id):
            raise ContractError("Armsoft MCP actor and profile must be explicit safe identifiers")
        if role != "armsoft_owner":
            raise AuthorizationError("Armsoft MCP requires the owner role")
        if not allowed or profile_id not in allowed or any(not SAFE_ID.fullmatch(item) for item in allowed):
            raise AuthorizationError("Armsoft MCP profile is outside the process allowlist")
        if values.get("A1_MCP_TRANSPORT", "stdio") != "stdio":
            raise ContractError("Armsoft MCP permits stdio transport only")
        disabled = (
            "A1_MCP_NETWORK_EXPOSED",
            "A1_ARMSOFT_WRITE_ENABLED",
            "A1_ARMSOFT_RAW_PAYLOAD_ENABLED",
            "A1_ARMSOFT_MODEL_ENABLED",
            "A1_ARMSOFT_MCP_BULK_FETCH_ENABLED",
        )
        if any(not _disabled(values, key) for key in disabled):
            raise ContractError("Armsoft MCP network, write, raw, model, and bulk-fetch controls must stay disabled")
        if not database_value:
            raise ContractError("Armsoft MCP requires an explicit local mirror database")
        if company_value:
            try:
                company_id = int(company_value)
            except ValueError as exc:
                raise ContractError("Armsoft Odoo company identity is invalid") from exc
            if company_id <= 0:
                raise ContractError("Armsoft Odoo company identity is invalid")
        else:
            company_id = None
        try:
            owner_user_ids = frozenset(int(value) for value in owner_user_values)
        except ValueError as exc:
            raise ContractError("Armsoft Odoo owner user allowlist is invalid") from exc
        try:
            peer_uid = int(peer_uid_value) if peer_uid_value else None
        except ValueError as exc:
            raise ContractError("Armsoft Odoo peer UID is invalid") from exc
        if (
            len(owner_user_ids) != len(owner_user_values)
            or len(owner_user_ids) > 32
            or any(value <= 0 or value > 2_147_483_647 for value in owner_user_ids)
            or (company_id is not None and not owner_user_ids)
            or (company_id is None and owner_user_ids)
            or (peer_uid is not None and not 1 <= peer_uid <= 4_294_967_294)
            or (company_id is not None and peer_uid is None)
            or (company_id is None and peer_uid is not None)
        ):
            raise ContractError("Armsoft Odoo owner and peer allowlist is invalid")
        candidate = Path(database_value).expanduser()
        if not candidate.is_absolute() or candidate.is_symlink():
            raise ContractError("Armsoft MCP mirror database must be an absolute non-symlink path")
        labels = Path(labels_value).expanduser() if labels_value else None
        if labels is not None and (not labels.is_absolute() or labels.is_symlink()):
            raise ContractError("Armsoft display-label catalog must use an absolute non-symlink path")
        if bool(online_application_value) is not bool(online_queue_value):
            raise ContractError("Armsoft online application status requires both local database paths")
        online_application = Path(online_application_value).expanduser() if online_application_value else None
        online_queue = Path(online_queue_value).expanduser() if online_queue_value else None
        hybrid_trace = Path(hybrid_trace_value).expanduser() if hybrid_trace_value else None
        hybrid_publication = Path(hybrid_publication_value).expanduser() if hybrid_publication_value else None
        if any(
            path is not None and (not path.is_absolute() or path.is_symlink())
            for path in (online_application, online_queue, hybrid_trace, hybrid_publication)
        ):
            raise ContractError("Armsoft optional status paths must be absolute non-symlink paths")
        if hybrid_publication is not None and (
            hybrid_trace is None
            or hybrid_publication.resolve(strict=False) != hybrid_trace.resolve(strict=False)
        ):
            raise ContractError("Armsoft hybrid publication must share the exact candidate database")
        return cls(
            actor=actor,
            role=role,
            profile_id=profile_id,
            allowed_profiles=allowed,
            mirror_database=candidate.resolve(strict=False),
            odoo_company_id=company_id,
            odoo_owner_user_ids=owner_user_ids,
            odoo_peer_uid=peer_uid,
            display_labels_file=labels.resolve(strict=False) if labels is not None else None,
            online_application_database=(
                online_application.resolve(strict=False) if online_application is not None else None
            ),
            online_application_queue_database=(
                online_queue.resolve(strict=False) if online_queue is not None else None
            ),
            hybrid_trace_database=(hybrid_trace.resolve(strict=False) if hybrid_trace is not None else None),
            hybrid_publication_database=(
                hybrid_publication.resolve(strict=False) if hybrid_publication is not None else None
            ),
        )

    def authorize(self, tool: str) -> None:
        if tool not in TOOLS:
            raise AuthorizationError("Armsoft MCP tool is outside the exact allowlist")
        if self.role != "armsoft_owner" or self.profile_id not in self.allowed_profiles:
            raise AuthorizationError("Armsoft MCP process identity is not authorized")

    def authorize_company(self, company_id: int) -> None:
        if (
            isinstance(company_id, bool)
            or not isinstance(company_id, int)
            or company_id <= 0
            or self.odoo_company_id is None
            or company_id != self.odoo_company_id
        ):
            raise AuthorizationError("Armsoft gateway company is outside the process boundary")

    def authorize_odoo_actor(self, actor_id: int) -> None:
        if (
            isinstance(actor_id, bool)
            or not isinstance(actor_id, int)
            or actor_id <= 0
            or actor_id not in self.odoo_owner_user_ids
        ):
            raise AuthorizationError("Armsoft gateway actor is outside the owner allowlist")

    def authorize_peer_uid(self, peer_uid: int | None) -> None:
        if (
            isinstance(peer_uid, bool)
            or not isinstance(peer_uid, int)
            or self.odoo_peer_uid is None
            or peer_uid != self.odoo_peer_uid
        ):
            raise AuthorizationError("Armsoft gateway operating-system peer is not authorized")

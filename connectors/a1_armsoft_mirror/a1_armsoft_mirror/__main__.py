"""Queue the approved daily request or run one durable synchronization attempt."""

import argparse
import datetime as dt
import json
from pathlib import Path

from .errors import ContractError
from .online_application_worker import (
    enqueue_daily_online_pipeline_from_env,
    run_online_application_worker_once_from_env,
)
from .online_worker import run_online_worker_once_from_env
from .profile_admission import admit_profile_request
from .source_modes import source_mode_status
from .worker import enqueue_daily_from_env, worker_from_env


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--enqueue-daily", action="store_true")
    modes.add_argument("--worker-once", action="store_true")
    modes.add_argument("--source-mode-status", action="store_true")
    modes.add_argument("--online-enqueue-daily", action="store_true")
    modes.add_argument("--online-worker-once", action="store_true")
    modes.add_argument("--online-application-worker-once", action="store_true")
    modes.add_argument("--admit-profile", metavar="REQUEST")
    parser.add_argument("--admission-output", metavar="RECEIPT")
    parser.add_argument("--evaluated-at", metavar="UTC_TIMESTAMP")
    arguments = parser.parse_args(argv)
    if arguments.admit_profile:
        if not arguments.admission_output:
            parser.error("--admit-profile requires --admission-output")
        evaluated_at = None
        if arguments.evaluated_at:
            try:
                evaluated_at = dt.datetime.fromisoformat(arguments.evaluated_at.replace("Z", "+00:00"))
            except ValueError:
                parser.error("--evaluated-at must be an ISO timestamp")
            if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
                parser.error("--evaluated-at must include a timezone")
        try:
            receipt = admit_profile_request(
                Path(arguments.admit_profile),
                Path(arguments.admission_output),
                evaluated_at=evaluated_at,
            )
        except ContractError as exc:
            parser.error(str(exc))
        print(
            json.dumps(
                {
                    "admission_class": receipt["admission_class"],
                    "policy_sha256": receipt["policy_sha256"],
                    "production_enabled": False,
                    "request_sha256": receipt["request_sha256"],
                    "status": receipt["status"],
                },
                sort_keys=True,
            )
        )
        return 0
    if arguments.admission_output or arguments.evaluated_at:
        parser.error("--admission-output and --evaluated-at require --admit-profile")
    if arguments.source_mode_status:
        print(json.dumps(source_mode_status(), ensure_ascii=False, sort_keys=True))
        return 0
    if arguments.enqueue_daily:
        enqueue_daily_from_env()
        return 0
    if arguments.online_enqueue_daily:
        result = enqueue_daily_online_pipeline_from_env()
        print(json.dumps(dict(result), ensure_ascii=False, sort_keys=True))
        return 0
    if arguments.online_worker_once:
        result = run_online_worker_once_from_env()
        print(json.dumps(dict(result), ensure_ascii=False, sort_keys=True))
        return 0 if result["state"] in {"idle", "received"} else 1
    if arguments.online_application_worker_once:
        result = run_online_application_worker_once_from_env()
        print(json.dumps(dict(result), ensure_ascii=False, sort_keys=True))
        return 0 if result["state"] in {"contended", "idle", "staged", "waiting"} else 1
    result = worker_from_env().run_once()
    return 0 if result["state"] in {"idle", "published"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

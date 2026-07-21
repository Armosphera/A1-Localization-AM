"""Queue the approved daily request or run one durable synchronization attempt."""

import argparse
import json

from .online_application_worker import (
    enqueue_daily_online_pipeline_from_env,
    run_online_application_worker_once_from_env,
)
from .online_worker import run_online_worker_once_from_env
from .source_modes import source_mode_status
from .worker import enqueue_daily_from_env, worker_from_env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--enqueue-daily", action="store_true")
    modes.add_argument("--worker-once", action="store_true")
    modes.add_argument("--source-mode-status", action="store_true")
    modes.add_argument("--online-enqueue-daily", action="store_true")
    modes.add_argument("--online-worker-once", action="store_true")
    modes.add_argument("--online-application-worker-once", action="store_true")
    arguments = parser.parse_args()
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

"""Queue the approved daily request or run one durable synchronization attempt."""

import argparse

from .worker import enqueue_daily_from_env, worker_from_env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--enqueue-daily", action="store_true")
    modes.add_argument("--worker-once", action="store_true")
    arguments = parser.parse_args()
    if arguments.enqueue_daily:
        enqueue_daily_from_env()
        return 0
    result = worker_from_env().run_once()
    return 0 if result["state"] in {"idle", "published"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

import argparse
import logging
import os

from app.data.job_sources import run_sync_loop, sync_jobs


def main() -> None:
    parser = argparse.ArgumentParser(description="Synchronize public job boards.")
    parser.add_argument(
        "--loop",
        action="store_true",
        help="repeat synchronization at the configured interval",
    )
    arguments = parser.parse_args()
    logging.basicConfig(level=os.environ.get("CAREERPILOT_LOG_LEVEL", "INFO"))

    if arguments.loop:
        interval = int(os.environ.get("CAREERPILOT_JOB_SYNC_INTERVAL_SECONDS", "3600"))
        if interval < 60:
            parser.error("CAREERPILOT_JOB_SYNC_INTERVAL_SECONDS must be at least 60.")
        run_sync_loop(interval)
    else:
        print(f"Synchronized {sync_jobs()} active job listings.")


if __name__ == "__main__":
    main()

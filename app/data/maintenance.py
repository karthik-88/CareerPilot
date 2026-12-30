import argparse
import logging
import os
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, bindparam, text

from app.data.store import connect


def purge_expired_chat() -> int:
    try:
        retention_days = int(
            os.environ.get("CAREERPILOT_CHAT_RETENTION_DAYS", "90")
        )
    except ValueError as error:
        raise RuntimeError(
            "CAREERPILOT_CHAT_RETENTION_DAYS must be an integer."
        ) from error
    if retention_days < 1:
        raise RuntimeError("CAREERPILOT_CHAT_RETENTION_DAYS must be positive.")
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    with connect() as connection:
        result = connection.execute(
            text(
                "DELETE FROM chat_messages WHERE created_at < :cutoff"
            ).bindparams(bindparam("cutoff", type_=DateTime(timezone=True))),
            {"cutoff": cutoff},
        )
    return result.rowcount


def main() -> None:
    parser = argparse.ArgumentParser(description="Run periodic data cleanup.")
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=os.environ.get("CAREERPILOT_LOG_LEVEL", "INFO"))
    while True:
        removed = purge_expired_chat()
        logging.info("Removed %d expired chat messages", removed)
        if not args.loop:
            return
        time.sleep(3600)


if __name__ == "__main__":
    main()

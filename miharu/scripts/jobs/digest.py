"""Daily: save yesterday's logs cleaned, with a summary, and send the summary.

  miharu jobs digest                       # yesterday (UTC), saved and sent: what the timer runs
  miharu jobs digest --day 2026-12-24      # another day the journal still holds
  miharu jobs digest --no-send             # save and print only

The summary goes to the first notifier in miharu.toml that takes it.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta

from miharu import digest
from miharu.config import load_config
from miharu.files import data_dir
from miharu.logger import logger
from miharu.send import arrived, describe, tell


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--day", type=date.fromisoformat, help="YYYY-MM-DD, default yesterday")
    parser.add_argument("--no-send", action="store_true", help="save and print, send nothing")
    args = parser.parse_args()
    today = datetime.now(UTC).date()
    day = args.day or today - timedelta(days=1)
    config, root = load_config(), data_dir() / "digest"
    message = digest.run(config, root, day)
    digest.prune(root, today, config.digest.keep_days)
    print(message)
    if args.no_send:
        return 0
    results = tell(config, f"Daily summary, {day:%d %b %Y} (UTC)", message, first_only=True)
    logger.info(f"summary sent: {describe(results)}")
    return 0 if arrived(results) else 1


if __name__ == "__main__":
    sys.exit(main())

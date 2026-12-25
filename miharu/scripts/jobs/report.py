"""Daily, after the summary: let an AI look into yesterday and send what it found.

  miharu jobs report                       # yesterday (UTC), saved and sent: what the timer runs
  miharu jobs report --day 2026-12-24      # another day that jobs digest has saved
  miharu jobs report --no-send             # save and print only (it still costs money)

Off until [report] is filled in in miharu.toml. It sends cleaned logs to the AI's provider.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta

from miharu import analysis
from miharu.config import load_config
from miharu.exceptions.errors import AIFailed
from miharu.files import data_dir
from miharu.logger import logger, report_error
from miharu.send import arrived, describe, tell


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--day", type=date.fromisoformat, help="YYYY-MM-DD, default yesterday")
    parser.add_argument("--no-send", action="store_true", help="save and print, send nothing")
    args = parser.parse_args()
    day = args.day or datetime.now(UTC).date() - timedelta(days=1)
    config, failed = load_config(), False
    try:
        text = analysis.run(config, data_dir() / "digest", day)
    except AIFailed as exc:  # say so: no report must not look like nothing to report
        report_error("the AI report failed", exc, context=f"report: {day}")
        text, failed = f"There is no AI report today: {exc}.", True
    print(text)
    if args.no_send:
        return int(failed)
    results = tell(config, f"AI report, {day:%d %b %Y} (UTC)", text, first_only=True)
    logger.info(f"report sent: {describe(results)}")
    return 0 if arrived(results) and not failed else 1


if __name__ == "__main__":
    sys.exit(main())

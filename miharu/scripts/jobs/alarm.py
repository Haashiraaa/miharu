"""Every minute: is everything working? Says so when it is not, and when it is again.

  miharu jobs alarm            # what the timer runs

With MIHARU_HEARTBEAT_URL set it then tells the service outside that it is still watching, unless
it had something to tell you and could not: then that service's silence alarm is the way left.
With [watch] in miharu.toml it also reads the new log lines, and tells about errors never seen before.
To see what the checks find without sending anything: miharu check now
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from miharu import alarm, heartbeat, watch
from miharu.config import load_config
from miharu.files import data_dir


def main() -> int:
    argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0]).parse_args()
    config = load_config()
    told = alarm.run(config, data_dir() / "alarm.json", datetime.now(UTC))
    if told:
        heartbeat.beat()
    if config.watch:  # last: a flood of lines must never hold up the alarm
        told = watch.run(config, config.watch, datetime.now(UTC)) and told
    return 0 if told else 1


if __name__ == "__main__":
    sys.exit(main())

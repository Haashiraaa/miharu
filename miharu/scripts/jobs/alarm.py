"""Every minute: is everything working? Says so when it is not, and when it is again.

  miharu jobs alarm            # what the timer runs

To see what the checks find without sending anything: miharu check now
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from miharu import alarm
from miharu.config import load_config
from miharu.files import data_dir


def main() -> int:
    argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0]).parse_args()
    told = alarm.run(load_config(), data_dir() / "alarm.json", datetime.now(UTC))
    return 0 if told else 1


if __name__ == "__main__":
    sys.exit(main())

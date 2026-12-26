"""Daily, before the summary: run your own tests, and let the alarm tell you when one fails.

  miharu jobs tests            # what the timer runs; also the way to try again after a fix

Off until [tests] is filled in in miharu.toml. It sends nothing itself: the alarm does, within a
few minutes, and says so when the test works again.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from miharu import daily_tests
from miharu.config import load_config
from miharu.exceptions.errors import ConfigError
from miharu.text import Cleaner


def main() -> int:
    argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0]).parse_args()
    config = load_config()
    if config.tests is None:
        raise ConfigError("there are no daily tests: fill in [tests.commands] in miharu.toml")
    cleaner = Cleaner(config.clean, config.alike)
    results = daily_tests.run(config.tests, cleaner, lambda: datetime.now(UTC))
    for name, wrong in results.items():
        print(f"{name}: {wrong or 'passed'}")
    print(f"What they printed is in {daily_tests.folder()}")
    return 1 if any(results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())

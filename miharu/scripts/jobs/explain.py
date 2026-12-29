"""Every minute: let the AI look into what the alarm has just told you, and send the likely cause.

  miharu jobs explain            # what the timer runs; does nothing when there is no new problem
  miharu jobs explain --try      # explains a made-up problem now, prints it and sends nothing (it costs money)

Off until [explain] is in miharu.toml, beside [report]. It sends cleaned logs to the AI's provider.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from miharu import explain
from miharu.config import load_config
from miharu.exceptions.errors import ConfigError

MADE_UP = {"try": "This is a test, nothing is broken. Say in one problem what stands out in the log just now."}


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--try", dest="trial", action="store_true", help="explain a made-up problem, send nothing")
    args = parser.parse_args()
    config, now = load_config(), datetime.now(UTC)
    if not config.explain or not config.report:
        raise ConfigError("explanations are off: add [explain] to miharu.toml")
    if args.trial:
        print(explain.write(config, config.explain, config.report, MADE_UP, now)[0])
        return 0
    return 0 if explain.run(config, config.explain, config.report, now) else 1


if __name__ == "__main__":
    sys.exit(main())

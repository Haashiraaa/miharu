"""Show the server's numbers beside what is usual for them. Reads what the alarm last measured."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from miharu.config import load_config
from miharu.exceptions.errors import ConfigError
from miharu.normal import numbers_text


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    config = load_config()
    if not config.normal:
        raise ConfigError("nothing is measured: add [normal] to miharu.toml")
    print(numbers_text(config, datetime.now(UTC)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

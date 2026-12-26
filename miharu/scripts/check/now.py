"""Run every check once and print what is wrong. Sends and saves nothing."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from miharu import alarm
from miharu.config import load_config
from miharu.files import data_dir, load_json


def look() -> int:
    state = load_json(data_dir() / "alarm.json") or {}
    problems = alarm.look(load_config(), state, datetime.now(UTC))
    print("\n".join(problems.values()) or "Everything is working.")
    return 1 if problems else 0


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    return look()


if __name__ == "__main__":
    sys.exit(main())

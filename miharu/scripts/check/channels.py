"""Send a test message on every notifier, and say which ones took it."""

from __future__ import annotations

import argparse
import sys

from miharu.config import load_config
from miharu.send import SENT, tell


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    results = tell(load_config(), "Test", "This is a test. Real alarms arrive like this one.")
    if not results:
        print("No notifier is set up: add a [[notifiers]] block to miharu.toml")
        return 1
    for name, result in results:
        print(f"{name}: {result}")
    return 0 if all(result == SENT for _, result in results) else 1


if __name__ == "__main__":
    sys.exit(main())

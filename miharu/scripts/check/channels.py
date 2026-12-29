"""Send a test message on every notifier, ping the heartbeat, and say which ones worked."""

from __future__ import annotations

import argparse
import sys

from miharu import heartbeat
from miharu.config import load_config
from miharu.schemas import Message
from miharu.send import SENT, tell

TEST = Message("Test", "This is a test. Real alarms arrive like this one.", kind="It works", tone="good")


def test() -> int:
    results = tell(load_config(), TEST)
    if not results:
        print("No notifier is set up: add a [[notifiers]] block to miharu.toml")
        return 1
    if (beat := heartbeat.beat()) is not None:
        results.append(("heartbeat", beat))
    for name, result in results:
        print(f"{name}: {result}")
    return 0 if all(result == SENT for _, result in results) else 1


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    return test()


if __name__ == "__main__":
    sys.exit(main())

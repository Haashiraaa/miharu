"""Write only a commented miharu.toml to fill in by hand. Never replaces one that is there."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from miharu.config import get_settings

EXAMPLE = Path(__file__).with_name("example.toml")


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    path = get_settings().config.expanduser().resolve()
    try:
        with path.open("x", encoding="utf-8") as out:
            out.write(EXAMPLE.read_text(encoding="utf-8"))
    except FileExistsError:
        print(f"{path} is already there: nothing changed")
        return 1
    print(f"wrote {path}: say in it what to watch, then run: miharu check now")
    return 0


if __name__ == "__main__":
    sys.exit(main())

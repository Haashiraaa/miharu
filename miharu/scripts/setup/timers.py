"""Write the systemd units that run the alarm and the summary, and print how to install them.

  miharu setup timers                  # writes to <data>/systemd/, for the folder you are in
  miharu setup timers --at 05:30       # when the daily summary goes out (UTC)

It changes nothing on the system: installing needs root, so those commands are left to you.
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from datetime import time
from pathlib import Path

from miharu.config import load_config
from miharu.exceptions.errors import ConfigError
from miharu.files import data_dir

SERVICE = """\
[Unit]
Description=miharu {job}

[Service]
Type=oneshot
User={user}
SupplementaryGroups=systemd-journal
WorkingDirectory={folder}
ExecStart={program} jobs {job}
TimeoutStartSec={limit}
Nice=10
"""
TIMER = """\
[Unit]
Description=miharu {job}

[Timer]
OnCalendar={when}
AccuracySec=5s
Persistent={catch_up}

[Install]
WantedBy=timers.target
"""


def plain(path: Path) -> Path:
    """systemd reads spaces, quotes and % in a unit file in its own way: refuse them."""
    if not re.fullmatch(r"[\w/.+@:-]+", str(path)):
        raise ConfigError(f"{path} has a space or a special character, which a unit file can't hold")
    return path


def units(folder: Path, program: Path, user: str, at: time) -> dict[str, str]:
    found: dict[str, str] = {}
    for job, when, limit, catch_up in (
        ("alarm", "minutely", 120, "false"),
        ("digest", f"*-*-* {at:%H:%M}:00 UTC", 900, "true"),
    ):
        found[f"miharu-{job}.service"] = SERVICE.format(
            job=job, user=user, folder=plain(folder), program=plain(program), limit=limit
        )
        found[f"miharu-{job}.timer"] = TIMER.format(job=job, when=when, catch_up=catch_up)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--at", type=time.fromisoformat, default=time(6), help="HH:MM UTC, default 06:00")
    args = parser.parse_args()
    load_config()  # a mistake in it should show now, not in a timer
    program = Path(sys.executable).parent / "miharu"
    out = data_dir() / "systemd"
    out.mkdir(exist_ok=True)
    for name, content in units(Path.cwd(), program, getpass.getuser(), args.at).items():
        (out / name).write_text(content, encoding="utf-8")
    print(
        f"Wrote the units to {out}. Look at them, then install and start them with:\n\n"
        f"  sudo cp {out}/miharu-* /etc/systemd/system/\n"
        "  sudo systemctl daemon-reload\n"
        "  sudo systemctl enable --now miharu-alarm.timer miharu-digest.timer\n\n"
        "Then try both once:\n\n"
        "  sudo systemctl start miharu-alarm.service miharu-digest.service\n"
        "  sudo journalctl -u 'miharu-*' -n 40 --no-pager"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

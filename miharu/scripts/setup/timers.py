"""Write the systemd units that run the jobs, and print how to install them.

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

from haashi.utility import FileHandler

from miharu.config import load_config
from miharu.exceptions.errors import ConfigError
from miharu.files import data_dir

REPORT_LATER = 20  # minutes after the summary, which takes 15 at most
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


def daily(at: time, minutes_later: int = 0) -> str:
    minutes = (at.hour * 60 + at.minute + minutes_later) % (24 * 60)
    return f"*-*-* {minutes // 60:02}:{minutes % 60:02}:00 UTC"


def units(folder: Path, program: Path, user: str, at: time, *, report: bool) -> dict[str, str]:
    jobs = [("alarm", "minutely", 120, "false"), ("digest", daily(at), 900, "true")]
    if report:
        jobs.append(("report", daily(at, REPORT_LATER), 1800, "true"))
    found: dict[str, str] = {}
    for job, when, limit, catch_up in jobs:
        found[f"miharu-{job}.service"] = SERVICE.format(
            job=job, user=user, folder=plain(folder), program=plain(program), limit=limit
        )
        found[f"miharu-{job}.timer"] = TIMER.format(job=job, when=when, catch_up=catch_up)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--at", type=time.fromisoformat, default=time(6), help="HH:MM UTC, default 06:00")
    args = parser.parse_args()
    config = load_config()
    program = Path(sys.executable).parent / "miharu"
    out = data_dir() / "systemd"
    found = units(Path.cwd(), program, getpass.getuser(), args.at, report=config.report is not None)
    for name, content in found.items():
        FileHandler().save_txt(content, out / name)
    timers = " ".join(name for name in found if name.endswith(".timer"))
    print(
        f"Wrote the units to {out}. Look at them, then install and start them with:\n\n"
        f"  sudo cp {out}/miharu-* /etc/systemd/system/\n"
        "  sudo systemctl daemon-reload\n"
        f"  sudo systemctl enable --now {timers}\n\n"
        "Then try the first two once:\n\n"
        "  sudo systemctl start miharu-alarm.service miharu-digest.service\n"
        "  sudo journalctl -u 'miharu-*' -n 40 --no-pager"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

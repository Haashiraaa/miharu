"""Write the systemd units that run the jobs, and install them if you say so.

  miharu setup timers                  # writes to <data>/systemd/, and prints how to install them
  miharu setup timers --install        # installs them too: sudo asks for your password
  miharu setup timers --at 05:30       # when the daily summary goes out (UTC)

The units run in the folder you are in. Without --install nothing on the system changes.
"""

from __future__ import annotations

import argparse
import getpass
import grp
import re
import shlex
import subprocess
import sys
from datetime import time
from pathlib import Path

from haashi.utility import FileHandler

from miharu.config import load_config
from miharu.exceptions.errors import ConfigError
from miharu.files import data_dir
from miharu.schemas import Config

SUMMARY_AT = time(6)
TESTS_EARLIER = 60  # minutes before the summary
REPORT_LATER = 20  # minutes after the summary, which takes 15 at most
SERVICE = """\
[Unit]
Description=miharu {job}

[Service]
Type=oneshot
User={user}
SupplementaryGroups={groups}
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


# ---------- writing them ----------


def plain(path: Path) -> Path:
    """systemd reads spaces, quotes and % in a unit file in its own way: refuse them."""
    if not re.fullmatch(r"[\w/.+@:-]+", str(path)):
        raise ConfigError(f"{path} has a space or a special character, which a unit file can't hold")
    return path


def has_group(name: str) -> bool:
    """A unit that names a group which isn't there does not start at all."""
    try:
        grp.getgrnam(name)
    except KeyError:
        return False
    return True


def daily(at: time, minutes_later: int = 0) -> str:
    minutes = (at.hour * 60 + at.minute + minutes_later) % (24 * 60)
    return f"*-*-* {minutes // 60:02}:{minutes % 60:02}:00 UTC"


def units(folder: Path, program: Path, user: str, at: time, config: Config) -> dict[str, str]:
    jobs = [("alarm", "minutely", 120, "false"), ("digest", daily(at), 900, "true")]
    if config.tests:
        limit = len(config.tests.commands) * config.tests.minutes * 60 + 60
        jobs.append(("tests", daily(at, -TESTS_EARLIER), limit, "true"))
    if config.explain:
        jobs.append(("explain", "minutely", 900, "false"))
    if config.report:
        jobs.append(("report", daily(at, REPORT_LATER), 1800, "true"))
    groups = " ".join(["systemd-journal", *(["docker"] if config.containers and has_group("docker") else [])])
    found: dict[str, str] = {}
    for job, when, limit, catch_up in jobs:
        found[f"miharu-{job}.service"] = SERVICE.format(
            job=job, user=user, groups=groups, folder=plain(folder), program=plain(program), limit=limit
        )
        found[f"miharu-{job}.timer"] = TIMER.format(job=job, when=when, catch_up=catch_up)
    return found


def last_time(out: Path) -> time:
    """The time chosen when the units were last written, so that writing them again keeps it."""
    file = out / "miharu-digest.timer"
    found = re.search(r"(\d\d:\d\d):00 UTC", file.read_text(encoding="utf-8")) if file.is_file() else None
    return time.fromisoformat(found.group(1)) if found else SUMMARY_AT


def write(config: Config, at: time | None = None) -> list[Path]:
    """Write the units to <data>/systemd/ and return the files."""
    program = Path(sys.executable).parent / "miharu"
    out = data_dir() / "systemd"
    found = units(Path.cwd(), program, getpass.getuser(), at or last_time(out), config)
    for name, content in found.items():
        FileHandler().save_txt(content, out / name)
    return [out / name for name in found]


# ---------- installing them ----------


def commands(files: list[Path]) -> list[list[str]]:
    timers = [file.name for file in files if file.suffix == ".timer"]
    return [
        ["sudo", "cp", *map(str, files), "/etc/systemd/system/"],
        ["sudo", "systemctl", "daemon-reload"],
        ["sudo", "systemctl", "enable", "--now", *timers],
    ]


def show(files: list[Path]) -> str:
    return "\n".join(f"  {shlex.join(command)}" for command in commands(files))


def install(files: list[Path]) -> bool:
    """Run the commands, stopping at the first that does not work."""
    for command in commands(files):
        try:
            code = subprocess.run(command).returncode
        except OSError as exc:
            print(f"{command[0]} could not be started ({exc.strerror})")
            return False
        if code:
            print(f"This did not work: {shlex.join(command)}")
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--at", type=time.fromisoformat, help="HH:MM UTC, at first 06:00")
    parser.add_argument("--install", action="store_true", help="install and start them, with sudo")
    args = parser.parse_args()
    files = write(load_config(), args.at)
    print(f"Wrote the units to {files[0].parent}.")
    if not args.install:
        print(f"Look at them, then install and start them with:\n\n{show(files)}\n\nor: miharu setup timers --install")
        return 0
    if not install(files):
        return 1
    print("The timers are running. See them with: systemctl list-timers 'miharu-*' --no-pager")
    return 0


if __name__ == "__main__":
    sys.exit(main())

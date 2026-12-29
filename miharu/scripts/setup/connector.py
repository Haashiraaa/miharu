"""Let Claude read the cleaned logs: makes the password and the service, and says what is left.

  miharu setup connector                    # asks for the address, or keeps the one there
  miharu setup connector --install          # installs and starts the service too, with sudo
  miharu setup connector --new-password     # and signs out everything that is connected

Needs miharu[connector]. The service runs as a user of its own that can read the journal and the
saved days, and can't see your .env or the rest of your home folder.
"""

from __future__ import annotations

import argparse
import grp
import importlib.util
import os
import shlex
import subprocess
import sys
from pathlib import Path

from haashi.utility import FileHandler
from pydantic import ValidationError

from miharu.config import config_path, load_reading_config
from miharu.exceptions.errors import ConfigError
from miharu.files import data_dir
from miharu.plugins import explain
from miharu.schemas import ConnectorConfig
from miharu.scripts.setup._answers import ask
from miharu.scripts.setup.timers import plain

NAME = "miharu-connector.service"
USER = 'u miharu-connector - "miharu connector"'  # in the words of systemd-sysusers
SERVICE = """\
[Unit]
Description=miharu connector: lets Claude read the cleaned logs
After=network.target

[Service]
ExecStart={program} jobs connector
Environment=MIHARU_CONFIG={config} MIHARU_DATA_DIR={data}
Restart=always
RestartSec=10

# a user of its own that may read the journal. systemd takes the one that the set-up made: the system's
# message bus hangs up on a user that exists only while this runs, so `systemctl show` would fail
DynamicUser=yes
User=miharu-connector
SupplementaryGroups=systemd-journal {group}
StateDirectory=miharu-connector
StateDirectoryMode=0700
WorkingDirectory=/var/lib/miharu-connector

# home folders are empty to it, except for these
ProtectHome=tmpfs
BindReadOnlyPaths={visible}
InaccessiblePaths=-{folder}/.env -/run/postgresql -/run/mysqld -/run/docker.sock

# it talks to nobody but the web server in front of it
IPAddressDeny=any
IPAddressAllow=localhost
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6

NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectSystem=strict
ProtectProc=invisible
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
PrivateTmp=yes
PrivateDevices=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
MemoryMax=400M
Nice=10

[Install]
WantedBy=multi-user.target
"""


# ---------- the address ----------


def checked(url: str) -> ConnectorConfig:
    url = url.strip().rstrip("/").removesuffix("/mcp").lower()
    if "://" not in url:
        url = f"https://{url}"
    try:
        return ConnectorConfig(url=url)
    except ValidationError as exc:
        raise ConfigError(f"[connector] {explain(exc)}. An address looks like miharu.example.com") from None


def turn_on(path: Path, given: str | None) -> ConnectorConfig:
    """Adds [connector] at the end of miharu.toml, unless it is there: that one is kept."""
    if (known := load_reading_config().connector) is not None:
        if given and checked(given).url != known.url:
            raise ConfigError(f"{path.name} has {known.url} already: change `url` under [connector] there")
        return known
    print("Claude needs an address that leads to this server, such as miharu.example.com.")
    print("Make it first where you manage your domain: an A record with this server's IP address.")
    new = checked(given or ask("The address"))
    with path.open("a", encoding="utf-8") as out:
        out.write(f'\n# ---------- the connector: Claude reads the cleaned logs when you ask it ----------\n\n[connector]\nurl = "{new.url}"\n')
    print(f"Added [connector] to {path}.")
    return new


# ---------- the service ----------


def visible(config: Path, data: Path) -> list[Path]:
    """What the service may see of a home folder: the program, the settings and the saved days."""
    python = Path(sys.base_prefix).resolve()  # not in /usr when pyenv or uv installed it
    paths = [Path(sys.prefix), config, data / "digest", data / "connector"]
    return [*paths, *([python] if python.is_relative_to("/home") or python.is_relative_to("/root") else [])]


def write() -> Path:
    config, data = config_path(), data_dir()
    for name in ("digest", "connector"):
        (data / name).mkdir(exist_ok=True)
    unit = SERVICE.format(
        program=plain(Path(sys.executable).parent / "miharu"),
        config=plain(config),
        data=plain(data),
        folder=plain(config.parent),
        group=grp.getgrgid(os.getgid()).gr_name,
        visible=" ".join(str(plain(path)) for path in visible(config, data)),
    )
    path = data / "systemd" / NAME
    FileHandler().save_txt(unit, path)
    return path


def commands(unit: Path) -> list[list[str]]:
    """It is stopped before its user is made: while it runs without one, systemd says the user is there."""
    return [
        ["sudo", "cp", str(unit), "/etc/systemd/system/"],
        ["sudo", "systemctl", "daemon-reload"],
        ["sudo", "systemctl", "enable", NAME],
        ["sudo", "systemctl", "stop", NAME],
        ["sudo", "systemd-sysusers", "--inline", USER],
        ["sudo", "systemctl", "restart", NAME],
    ]


def install(unit: Path) -> bool:
    for command in commands(unit):
        if subprocess.run(command).returncode:
            print(f"This did not work: {shlex.join(command)}")
            return False
    return True


# ---------- what is left ----------


def next_steps(rules: ConnectorConfig, unit: Path, installed: bool) -> str:
    host = rules.url.removeprefix("https://")
    start = f"The service is running. See it with: systemctl status {NAME}"
    if not installed:
        start = "Install and start the service:\n\n" + "\n".join(f"  {shlex.join(c)}" for c in commands(unit))
    return f"""
What is left:

1. {start}

2. Give it its address. With Caddy, add this to /etc/caddy/Caddyfile, then: sudo systemctl reload caddy

  {host} {{
      reverse_proxy 127.0.0.1:{rules.port}
  }}

3. In Claude, open https://claude.ai/customize/connectors, add a custom connector with this address,
   and type the password on the page that opens:

  {rules.url}/mcp

The guide: https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/connect-claude.md"""


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--address", help="such as miharu.example.com")
    parser.add_argument("--new-password", action="store_true", help="and sign out what is connected")
    parser.add_argument("--install", action="store_true", help="install and start the service, with sudo")
    args = parser.parse_args()
    if importlib.util.find_spec("mcp") is None:
        raise ConfigError('a part is missing. Install it first: pip install "miharu[connector]"')
    from miharu.connector.password import Password

    rules = turn_on(config_path(), args.address)
    unit = write()
    password = Password(data_dir() / "connector")
    if args.new_password or not password.exists():
        print(f"\nThe connector's password, shown only this once. Keep it in a password manager:\n\n  {password.make()}")
    installed = args.install and install(unit)
    print(next_steps(rules, unit, installed))
    return 1 if args.install and not installed else 0


if __name__ == "__main__":
    sys.exit(main())

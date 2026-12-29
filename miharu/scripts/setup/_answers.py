"""Asking for what the settings need, checking each answer, and saving it."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from getpass import getpass
from pathlib import Path

from dotenv import dotenv_values
from pydantic import ValidationError

from miharu import containers, heartbeat
from miharu.checks.systemd import read_services, watched
from miharu.exceptions.errors import ConfigError, SourceError
from miharu.notifiers.email import Email
from miharu.plugins import explain
from miharu.schemas import Config, EmailSettings
from miharu.scripts.check.channels import TEST
from miharu.send import SENT, deliver

EXAMPLE = Path(__file__).with_name("example.toml")
UNITS = Path("/etc/systemd/system")  # where a server's owner puts their own services
PASSWORD = "SMTP_PASSWORD"
NONE = "-"
HEARTBEAT = "MIHARU_HEARTBEAT_URL"
MAIL_SERVERS = {
    "gmail.com": "smtp.gmail.com",
    "googlemail.com": "smtp.gmail.com",
    "zohomail.com": "smtp.zoho.com",
    "yahoo.com": "smtp.mail.yahoo.com",
}


def ask(question: str, default: str = "") -> str:
    """Enter takes the default. Asked again while there is neither."""
    while True:
        if answer := input(f"{question}{f' [{default}]' if default else ''}: ").strip() or default:
            return answer


def yes(question: str) -> bool:
    return input(f"{question} [Y/n]: ").strip().lower() in ("", "y", "yes")


# ---------- what to watch ----------


def running(services: list[str]) -> list[str]:
    """The enabled services these names match, in systemd's own words."""
    try:
        found = watched(read_services(services)) if services else []
    except (OSError, subprocess.SubprocessError) as exc:
        raise ConfigError(f"systemd could not be asked ({type(exc).__name__}): miharu needs it") from None
    return [unit["Id"].removesuffix(".service") for unit in found]


def own_services() -> list[str]:
    """Services added to this server by hand, which are most likely the ones to watch."""
    files = [f for f in UNITS.glob("*.service") if f.is_file() and not f.is_symlink()]
    names = [f.stem for f in files if "@" not in f.stem and not f.stem.startswith("miharu-")]
    return sorted(running(names))


def own_containers() -> list[str]:
    """The containers that run now. None without Docker, which is nothing wrong."""
    if shutil.which("docker") is None:
        return []
    try:
        return [c.name for c in containers.matching(["*"]) if c.status == "running"]
    except SourceError as exc:
        print(f"Docker is installed, but {exc} So containers are left out. See docs/deployment/docker.md")
        return []


def ask_containers(name: str) -> list[str]:
    """Only asked where containers run. Empty when none of them is to be watched."""
    if not (here := own_containers()):
        return []
    while True:
        given = ask(f"Docker containers to watch, with a space between (shop-* means all that start with shop-, {NONE} means none)", " ".join(here))
        if given == NONE:
            return []
        wanted = given.replace(",", " ").split()
        try:
            found = containers.matching(Config(name=name, containers=wanted).containers)
        except ValidationError as exc:
            print(f"  {explain(exc)}")
            continue
        if found:
            print(f"  Watching {', '.join(c.name for c in found)}.")
            return wanted
        print("  No container has such a name. See: docker ps -a")


def ask_services(name: str, *, may_be_none: bool = False) -> list[str]:
    suggested = " ".join(own_services()) or (NONE if may_be_none else "")
    none = f", {NONE} means none" if may_be_none else ""
    while True:
        given = ask(f"Services to watch, with a space between (shop-* means all that start with shop-{none})", suggested)
        if may_be_none and given == NONE:
            return []
        services = given.replace(",", " ").split()
        try:
            found = running(Config(name=name, services=services).services)
        except ValidationError as exc:
            print(f"  {explain(exc)}")
            continue
        if found:
            print(f"  Watching {', '.join(found)}.")
            return services
        print("  No enabled service has such a name. See: systemctl list-unit-files --type=service")


# ---------- email ----------


def ask_email(name: str, saved_password: str | None) -> EmailSettings:
    """Ask until a test message was sent."""
    user, host, port = "", "", "465"
    while True:
        user = ask("Send from this email address", user)
        domain = user.rpartition("@")[2]
        host = ask("Its mail server (SMTP)", host or MAIL_SERVERS.get(domain, f"smtp.{domain}"))
        port = ask("Port", port)
        password = saved_password or getpass("App password (not your normal one; nothing shows as you type): ")
        to = ask("Send to", user)
        try:
            settings = EmailSettings.model_validate(
                {"host": host, "port": port, "user": user, "password": password, "to": to}
            )
        except ValidationError as exc:
            print(f"  {explain(exc)}")
            continue
        result = deliver(Email(settings), replace(TEST, subject=f"[{name}] Test", title="Test", app=name))
        print(f"  Test message: {result}")
        if result == SENT:
            return settings
        saved_password = None
        print("  Let's try again. Ctrl+C stops, and nothing is saved.")


# ---------- the server itself ----------


def ask_heartbeat() -> str:
    print(
        "\nWhen the whole server is off, miharu is off too. A free service outside can tell you then:\n"
        "make a check at https://healthchecks.io with a period of 1 minute and a grace time of 5\n"
        "minutes, and copy its ping address."
    )
    while url := input("Ping address (Enter to leave it out): ").strip():
        result = heartbeat.ping(url)
        print(f"  Heartbeat: {result}")
        if result == SENT:
            break
    return url


# ---------- saving ----------


def save_secret(path: Path, name: str, value: str) -> None:
    """Add a variable at the end of .env. What is there stays as it is; the last one counts."""
    path.touch(mode=0o600, exist_ok=True)
    before = path.read_text(encoding="utf-8")
    start = "" if not before or before.endswith("\n") else "\n"
    quoted = value.replace("\\", "\\\\").replace("'", "\\'")
    with path.open("a", encoding="utf-8") as out:
        out.write(f"{start}{name}='{quoted}'\n")
    if dotenv_values(path).get(name) != value:
        path.write_text(before, encoding="utf-8")
        raise ConfigError(f"{name} has characters that can't be saved in {path}: choose another one")


def settings_file(name: str, services: list[str], watched: list[str], email: EmailSettings) -> str:
    """The commented example with the answers in it."""

    def quote(value: object) -> str:
        return json.dumps(value, ensure_ascii=False)  # TOML writes text and lists the same way

    mail = (
        f"{{ host = {quote(email.host)}, port = {email.port}, user = {quote(email.user)}, "
        f'password = "env:{PASSWORD}", to = {quote(email.to)} }}'
    )
    text = EXAMPLE.read_text(encoding="utf-8")
    for old, new in (
        ('name = "My app"', f"name = {quote(name)}"),
        ('services = ["myapp-*"]', f"services = {quote(services)}"),
        *([('# containers = ["myapp-*"]  ', f"containers = {quote(watched)}  ")] if watched else []),
        (
            'name = "console"                      # only prints: replace it with this one',
            f'name = "email"\nsettings = {mail}',
        ),
    ):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text

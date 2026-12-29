"""Set miharu up from start to end: asks what to watch, tests the email, starts the timers.

  miharu setup all         # in the folder that miharu should live in

Safe to run again, for example after an update: it keeps the miharu.toml and .env that are there,
asks only for what is missing, and brings the timers up to date.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import dotenv_values

from miharu.config import get_settings, load_config
from miharu.scripts.check import channels, now
from miharu.scripts.setup import _answers as answers
from miharu.scripts.setup import timers


def make_settings(path: Path) -> None:
    """Asks everything first and saves last, so that stopping halfway leaves nothing behind."""
    name = answers.ask("What is your app called")
    watched = answers.ask_containers(name)
    services = answers.ask_services(name, may_be_none=bool(watched))
    print("\nWhere should messages go? Gmail and most others need an app password:")
    print("https://support.google.com/accounts/answer/185833")
    env = path.parent / ".env"
    saved = dotenv_values(env).get(answers.PASSWORD) if env.is_file() else None
    if saved:
        print(f"Using the {answers.PASSWORD} that is already in {env}.")
    email = answers.ask_email(name, saved)
    password = email.password.get_secret_value()
    if password != saved:
        answers.save_secret(env, answers.PASSWORD, password)
    with path.open("x", encoding="utf-8") as out:
        out.write(answers.settings_file(name, services, watched, email))
    print(f"Saved {path}. Every other setting is explained in it.")


def add_heartbeat() -> None:
    if get_settings().heartbeat_url.get_secret_value():
        return
    if url := answers.ask_heartbeat():
        answers.save_secret(Path(".env"), answers.HEARTBEAT, url)
        get_settings.cache_clear()


def start_timers() -> int:
    files = timers.write(load_config())
    print(f"\nThe last step makes miharu run by itself. It needs sudo, for these commands:\n\n{timers.show(files)}\n")
    if not answers.yes("Run them now"):
        print("Nothing was installed. Run them yourself, or: miharu setup timers --install")
        return 1
    if not timers.install(files):
        return 1
    print("\nDone: miharu is keeping watch. The alarm looks every minute, and the summary\ncomes once a day. See when: systemctl list-timers 'miharu-*' --no-pager")
    return 0


def set_up() -> int:
    path = get_settings().config.expanduser().resolve()
    print(f"Setting up miharu in {timers.plain(Path.cwd())}\n")
    is_new = not path.exists()
    if is_new:
        make_settings(path)
    else:
        print(f"Using the settings in {path}.")
        load_config()  # a mistake in them is said before anything is asked
    add_heartbeat()
    print("\nLooking once:")
    now.look()
    if not is_new:
        print("\nTesting where messages go:")
        channels.test()
    return start_timers()


def main() -> int:
    argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0]).parse_args()
    try:
        return set_up()
    except (EOFError, KeyboardInterrupt):
        print("\nStopped. Run miharu setup all again to go on.")
        return 1


if __name__ == "__main__":
    sys.exit(main())

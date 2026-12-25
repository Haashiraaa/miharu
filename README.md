# miharu

Watches the services on one Linux server and tells you when something is wrong. The name is from
the Japanese 見張る, to keep watch.

- **Alarm, every minute.** Messages you when a service is down or keeps crashing, or an address stops
  answering. It waits for three bad looks in a row, so a deploy is not an alarm, reminds you every 6
  hours, and says when it is over.
- **Daily summary.** Yesterday's errors, warnings, restarts and crashes beside the two days before,
  with the new kinds of problem first.
- **Cleaned logs.** Each day's log is saved with private data taken out, so days can be compared and
  a log can be read without passing on your users' details.

- **AI report, if you want one.** A model reads the summaries, looks further into the logs, and says
  what is wrong, the likely cause and what to do. Off until you set it up.

It only reads: it never restarts a service or changes anything outside its own data folder. Without
the AI report, nothing leaves the server except the messages you set up.

A summary looks like this:

```
[Shop] Daily summary, 24 Dec 2026 (UTC)

Errors: 9 (the day before 0, two days before 4)
Warnings: 1 (the day before 0, two days before 0)
Service starts: shop-worker 1
Web requests: 1204, failed (5xx): 3

Most important kinds of error and warning:
- NEW warning x1 shop-worker: slow order=N
- error x9 shop-worker: claim failed
```

## Install

You need Linux with systemd, and Python 3.11 or newer. Run it as an ordinary user, not root.

```bash
mkdir ~/miharu && cd ~/miharu
python3 -m venv .venv && . .venv/bin/activate
pip install miharu
miharu setup config          # writes miharu.toml, with a comment on every setting
```

Say in `miharu.toml` which services to watch and where to send. Secrets go in `.env` beside it, and
the settings point at them by name (`"env:SMTP_PASSWORD"`). Then:

```bash
miharu check now             # runs every check once, sends nothing
miharu check channels        # sends a test message on every channel
miharu setup timers          # writes the systemd timers, and prints how to install them
```

`miharu` alone lists the groups, `miharu jobs` the scripts in one, and `-h` a script's own help.

**Stopping a service on purpose?** Pause the alarm first with
`sudo systemctl stop miharu-alarm.timer`, and `start` it again afterwards.

**What it cannot see:** the server itself being off, because miharu is off with it. Use an uptime
monitor somewhere else for that.

## The AI report

```bash
pip install "miharu[claude]"
```

Put an [Anthropic API key](https://platform.claude.com) in `.env` as `ANTHROPIC_API_KEY`, fill in
`[report]` in `miharu.toml`, and try it on a day that `miharu jobs digest` has saved:

```bash
miharu jobs report --no-send     # prints it; costs what a real one costs
miharu setup timers              # again, to add the report's timer
```

**What it may do.** Search and read the cleaned logs; run the commands you name in the settings,
exactly as you wrote them; and, if you set `code_dir`, read the files git tracks there, except ones
that sound like secrets. There is no shell and nothing that writes. Only name commands that read.

**What leaves your server.** Cleaned logs, the output of those commands and that code go to the AI's
provider. Cleaning can't catch everything (see below), so read a few saved logs first, and name the
provider in your app's privacy policy if it has users.

**What it costs.** `max_usd` (0.50 by default) limits one report, estimated from the prices in the
settings. Each report ends with its own cost. Set a spending limit at the provider too.

**How far to trust it.** Anyone who can make your app log something can write to the model, so it is
told to treat logs as data, its look-ups can't change anything, and links are taken out of the
report. It can still be wrong or misled: check before you act.

## Apps that use haashi

If your app saves its errors with [haashi](https://pypi.org/project/haashi/)'s `JsonlErrorLogger`, add
the `errors` section with the path of its `errors_log.jsonl`. The summary then counts them by kind,
and the AI report gets the traceback of each kind, not just the one line in the journal.

## Private data

Before a line is saved or sent, miharu replaces emails, IP addresses, phone-length numbers, Telegram
names, keys, tokens, passwords, link queries and the values a database error quotes.

**This can't catch everything.** It works on known shapes, and a customer's name printed as plain text
looks like any other word. Read a saved `data/digest/<day>/log.txt` yourself, add `[[clean]]` rules for
what your app prints, and treat the data folder as private.

## Plug-ins

Every part you may want to swap is a plug-in, picked by name in `miharu.toml`:

| Kind | What it does | Built in |
|---|---|---|
| source | reads a day of logs | `journald` |
| check | what the alarm looks at | `systemd`, `http` |
| section | extra lines in the summary | `requests`, `errors` |
| notifier | where messages go | `email`, `console` |
| ai | writes the report | `claude` |

Your own is a Python file beside `miharu.toml` (or any installed module), listed under `plugins`:

```python
# my_checks.py, with plugins = ["my_checks"] and [[checks]] name = "queue" in miharu.toml
from pathlib import Path

from miharu.checks.base import Check


class Queue(Check):
    name = "queue"

    def run(self, services, state, now):
        waiting = len(list(Path("/srv/shop/queue").iterdir()))
        return {"long": f"{waiting} orders are waiting."} if waiting > 50 else {}
```

A check or section that breaks is reported and never stops the others. A plug-in runs with miharu's
rights, so only list code you trust.

## Development

```bash
pip install -e ".[dev]"
ruff check . && pyright && pytest -n auto
```

The tests need no network, systemd or journal. Use only made-up log lines in tests and issues.

Every push runs CI (`.github/workflows/ci.yml`): ruff, pyright and the tests, only when code changed.
`ci-ok` is the one check to require on `main`. Pull requests are squash-merged with a Conventional
Commits title (`feat: ...`, `fix: ...`, `chore: ...`), and release-please turns those into the
changelog, version and tags. See [docs/releasing.md](https://github.com/Haashiraaa/miharu/blob/main/docs/releasing.md).

## Layout

```
miharu/
  plugins.py     the base every plug-in builds on (registry by name, settings)
  sources/       journald.py              checks/     systemd.py, http.py
  sections/      requests.py, errors.py   notifiers/  email.py, console.py
  alarm.py       runs the checks, decides what to say and when
  digest.py      one day: cleans, counts, saves       report.py  the summary as text
  ai/            claude.py
  analysis.py    the AI report            lookup.py   what the AI may look at
  text.py        takes private data out, finds the level and the kind of a line
  send.py        one message through the notifiers    files.py   the data folder
  config/        settings.py (MIHARU_* variables), loader.py (miharu.toml, secrets, plug-ins)
  exceptions/    errors.py: every custom error
  schemas.py     every settings model and shared data type
  logger.py      the shared logger and the error log (haashi)
  scripts/       cli.py, and one folder per group of commands: setup/, check/, jobs/
tests/           laid out like the package
```

## Licence

[Apache 2.0](https://github.com/Haashiraaa/miharu/blob/main/LICENSE)

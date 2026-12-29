# Development

```bash
git clone https://github.com/Haashiraaa/miharu && cd miharu
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && pyright && pytest -n auto
```

The tests need no network, systemd or journal. Use only made-up log lines in tests and issues.

## Pull requests

Every push runs CI (`.github/workflows/ci.yml`): ruff, pyright and the tests, only when code changed.
`ci-ok` is the one check to require on `main`.

Pull requests are squash-merged with a Conventional Commits title (`feat: ...`, `fix: ...`,
`docs: ...`), and release-please turns those into the changelog, version and tags. See
[Releasing](releasing.md).

A change to a command, a setting or a message also changes the page in `docs/` that shows it. The
README is shown on PyPI too, so its links must be full addresses.

## Layout

```
miharu/
  plugins.py     the base every plug-in builds on (registry by name, settings)
  sources/       journald.py, docker.py, all.py (both as one)   checks/   systemd.py, docker.py, http.py
  sections/      requests.py, errors.py, counts.py   notifiers/  email.py, console.py
  alarm.py       runs the checks, decides what to say and when
  containers.py  asks Docker about containers
  watch.py       reads the new log lines, tells about new errors and jumps
  normal.py      learns what is usual for the numbers of meters/ (disk, memory, cpu, http, command)
  releases.py    notices a new release, says what came after one
  heartbeat.py   the sign of life to a service outside
  daily_tests.py runs your own tests, and the check that tells about them
  digest.py      one day: cleans, counts, saves       report.py  the summary as text
  ai/            claude.py
  analysis.py    the AI report            lookup.py   what the AI may look at
  explain.py     the AI looks into an alarm    live.py     any day's log, today's too
  connector/     server.py puts it together, sign_in.py (OAuth), questions.py what Claude may ask,
                 page.py, password.py, store.py
  text.py        takes private data out, finds the level and the kind of a line
  notifiers/layout.py  how an email looks
  send.py        one message through the notifiers    files.py   the data folder
  config/        settings.py (MIHARU_* variables), loader.py (miharu.toml, secrets, plug-ins)
  exceptions/    errors.py: every custom error
  schemas.py     every settings model and shared data type
  logger.py      the shared logger and the error log (haashi)
  scripts/       cli.py, and one folder per group of commands: setup/, check/, jobs/
tests/           laid out like the package
docs/            deployment/ for users, logo/ the logo, the rest for everyone
```

# miharu

[![PyPI](https://img.shields.io/pypi/v/miharu)](https://pypi.org/project/miharu/)
[![CI](https://github.com/Haashiraaa/miharu/actions/workflows/ci.yml/badge.svg)](https://github.com/Haashiraaa/miharu/actions/workflows/ci.yml)
[![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)](https://github.com/Haashiraaa/miharu/blob/main/LICENSE)

**Your app stopped at 2 in the morning. Find out from an email, not from your users.**

miharu keeps watch over the apps on your Linux server. It emails you when one stops, sums up each
day's logs, and can have an AI look into what went wrong. The name is Japanese: 見張る, to keep watch.

## What you get

**An email when something breaks**, and another when it is fixed. A quick restart is not a false alarm.

```
[Shop] Something has stopped working

- shop-worker.service is not running (systemd says failed, failed). (for 2 min)
```

**One summary a day**, with new problems at the top and the last two days to compare with.

```
[Shop] Daily summary, 24 Dec 2026 (UTC)

Errors: 9 (the day before 0, two days before 4)
Warnings: 1 (the day before 0, two days before 0)
Web requests: 1204, failed (5xx): 3

Most important kinds of error and warning:
- NEW warning x1 shop-worker: slow order=N
- error x9 shop-worker: claim failed
```

**An AI that looks into it, if you want one.** Claude reads the day's logs, compares them with the
days before, and emails you what is wrong, the likely cause and what to do. It is off until you turn
it on.

## Why miharu

- **Small.** One Python package and one settings file. No dashboard to host, no account to open.
- **It only looks.** It never restarts or changes your apps.
- **Careful with private data.** Emails, IP addresses, passwords and keys are taken out of the logs
  before they are saved or sent.
- **Yours to extend.** Add your own checks, summaries and ways to be told in a few lines of Python.

## Try it

On a Linux server with systemd and Python 3.11 or newer:

```bash
mkdir ~/miharu && cd ~/miharu
python3 -m venv .venv && . .venv/bin/activate
pip install miharu
miharu setup config     # writes miharu.toml: put the names of your services in it
miharu check now        # looks once, and tells you what it finds
```

Next, the **[set-up guide](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/README.md)**
takes you from here to alarms in your inbox, one step at a time.

## Documentation

| I want to... | Read |
|---|---|
| set miharu up on my server | [Set-up guide](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/README.md) |
| know how the alarm decides | [The alarm](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/alarm.md) |
| understand or change the summary | [The daily summary](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/daily-summary.md) |
| turn the AI on, and know its cost | [The AI report](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/ai-report.md) |
| know what happens to private data | [Private data](https://github.com/Haashiraaa/miharu/blob/main/docs/private-data.md) |
| fix something that isn't working | [Troubleshooting](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/troubleshooting.md) |
| write my own check or channel | [Plug-ins](https://github.com/Haashiraaa/miharu/blob/main/docs/plug-ins.md) |
| work on miharu itself | [Development](https://github.com/Haashiraaa/miharu/blob/main/docs/development.md) |

## Licence

[Apache 2.0](https://github.com/Haashiraaa/miharu/blob/main/LICENSE)

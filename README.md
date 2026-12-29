<img src="https://raw.githubusercontent.com/Haashiraaa/miharu/main/docs/logo/miharu.png" width="96" height="96" alt="miharu logo: the letter m with two eyes">

# miharu

[![PyPI](https://img.shields.io/pypi/v/miharu)](https://pypi.org/project/miharu/)
[![CI](https://github.com/Haashiraaa/miharu/actions/workflows/ci.yml/badge.svg)](https://github.com/Haashiraaa/miharu/actions/workflows/ci.yml)
[![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)](https://github.com/Haashiraaa/miharu/blob/main/LICENSE)

**Your app stopped at 2 in the morning. Find out from an email, not from your users.**

miharu keeps watch over the apps on your Linux server. It emails you when one stops, sums up each
day's logs, and can have an AI look into what went wrong. The name is Japanese: 見張る, to keep watch.

## What you get

![The four emails: an alarm, a new problem in the logs, the daily summary and the AI report](https://raw.githubusercontent.com/Haashiraaa/miharu/main/docs/logo/emails.png)

**An email when something breaks**, and another when it is fixed. A quick restart is not a false alarm.

```
[Shop] Something has stopped working

- shop-worker.service is not running (systemd says failed, failed). (for 2 min)
```

**An email within minutes when a new kind of error shows up**, or a known one comes far more often than
usual, even though the app is still running.

```
[Shop] New problem in the logs

Never seen before in the saved days:
- shop-worker, x3 since 14:02 UTC: [ERROR] claim failed for order=812 of <email>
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

**Which release did it.** Each message says when a problem began soon after you put a new version on.

```
- shop-worker.service is not running (systemd says failed, failed). (for 2 min) It began 4 minutes after 1.80 was released.
```

**A warning before it breaks.** miharu learns what is normal for your server's disk, memory, CPU and answer
times, and for numbers of your own. It tells you when one is far from usual, or when a disk will be full.

```
[Shop] Something is not normal

- Disk / will be full in about 3 days: it is at 81% and grows by 7% a day. (for 2 min)
```

**A sign of life to a service outside**, so you also hear about it when the whole server is off.

**Your own tests, every day.** An app can run and still do the wrong thing. Name a command that tries it
out, and get an email when it fails.

**An AI that looks into it, if you want one.** Claude reads the day's logs, compares them with the
days before, and emails you what is wrong, the likely cause and what to do. It is off until you turn
it on.

**The likely cause, minutes after the alarm.** Claude can look into a new problem straight away and send a
second email with what is behind it. You set how much it may spend in a day. Off until you turn it on.

**Ask Claude about your server.** Connect miharu to your Claude account and ask "why did the worker restart
this morning?" in a chat. Claude reads the cleaned logs itself. Off until you turn it on.

## Why miharu

- **Small.** One Python package and one settings file. No dashboard to host, no account to open.
- **It only looks.** It never restarts or changes your apps.
- **Careful with private data.** Emails, IP addresses, passwords and keys are taken out of the logs
  before they are saved or sent.
- **Yours to extend.** Add your own checks, summaries and ways to be told in a few lines of Python.

## Try it

On a Linux server with systemd and Python 3.11 or newer. Your app can run as a systemd service, in Docker
containers, or both:

```bash
mkdir ~/miharu && cd ~/miharu
python3 -m venv .venv && . .venv/bin/activate
pip install miharu
miharu setup all
```

The last command does the whole set-up. It asks what to watch and where to send, sends you a test
email, and starts the timers. Prefer to do each step yourself? See the
**[set-up guide](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/README.md)**.

## Documentation

| I want to... | Read |
|---|---|
| set miharu up on my server | [Set-up guide](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/README.md) |
| watch an app that runs in Docker | [Docker](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/docker.md) |
| know how the alarm decides | [The alarm](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/alarm.md) |
| hear about new errors within minutes | [New errors](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/new-errors.md) |
| see which release a problem came after | [Releases](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/releases.md) |
| be told before a disk is full | [What is normal](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/normal.md) |
| understand or change the summary | [The daily summary](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/daily-summary.md) |
| hear about it when the server is off | [When the whole server is off](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/server-down.md) |
| have my own tests run every day | [Daily tests](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/daily-tests.md) |
| turn the AI on, and know its cost | [The AI report](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/ai-report.md) |
| get the likely cause with the alarm | [The cause, straight away](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/explain.md) |
| ask Claude about my logs in a chat | [Connect to Claude](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/connect-claude.md) |
| know what happens to private data | [Private data](https://github.com/Haashiraaa/miharu/blob/main/docs/private-data.md) |
| fix something that isn't working | [Troubleshooting](https://github.com/Haashiraaa/miharu/blob/main/docs/deployment/troubleshooting.md) |
| write my own check or channel | [Plug-ins](https://github.com/Haashiraaa/miharu/blob/main/docs/plug-ins.md) |
| work on miharu itself | [Development](https://github.com/Haashiraaa/miharu/blob/main/docs/development.md) |

## Licence

[Apache 2.0](https://github.com/Haashiraaa/miharu/blob/main/LICENSE)

# Set up miharu on your server

Three short steps. After each one you can see that it works before you go on.

| Step | What you have at the end |
|---|---|
| [1. Install](1-install.md) | miharu knows your apps and can look at them |
| [2. Email](2-email.md) | a test message in your inbox |
| [3. Timers](3-timers.md) | miharu runs by itself: the alarm every minute, the summary every morning |

Then, if you want it: [turn on the AI report](ai-report.md).

## What you need

- A Linux server that uses **systemd**. Ubuntu, Debian and Fedora do. If `systemctl --version` prints
  a version, yours does too.
- **Python 3.11 or newer**: `python3 --version`.
- Your app running as a **systemd service**. That is what miharu watches, and where it finds the logs.
- An ordinary user who can use `sudo`. Don't run miharu as root.
- An email account that can send mail. A Gmail account is fine.

## How it fits together

```
your apps ──> systemd (are they running?) ──> alarm, every minute ────────> email
         └──> journal (what they log) ──────> summary, every morning ─────> email
                                                  │
                                                  └─> AI report (optional) ─> email
```

- **systemd** starts your apps and keeps them running. The **journal** is where it keeps what they
  print.
- A **timer** is systemd's way to run something on a schedule. miharu has no program of its own that
  runs all the time: a timer starts it, it looks, and it stops.
- `miharu.toml` says what to watch and where to send. `.env` holds the passwords.

## Read more about one part

- [The alarm](alarm.md)
- [The daily summary](daily-summary.md)
- [The AI report](ai-report.md)
- [Where everything is, updating and removing](files-and-updates.md)
- [Troubleshooting](troubleshooting.md)

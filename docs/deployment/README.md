# Set up miharu on your server

## The short way

In a folder for miharu, with an [app password](2-email.md#get-a-password-for-miharu) for your email at
hand:

```bash
mkdir ~/miharu && cd ~/miharu
python3 -m venv .venv && . .venv/bin/activate
pip install miharu
miharu setup all
```

It asks what to watch and where to send, sends you a test email, and starts the timers after showing
you the `sudo` commands for it. Run it again whenever you like: it keeps your settings, asks only for
what is missing, and brings the timers up to date.

## Step by step

The same by hand. After each step you can see that it works before you go on.

| Step | What you have at the end |
|---|---|
| [1. Install](1-install.md) | miharu knows your apps and can look at them |
| [2. Email](2-email.md) | a test message in your inbox |
| [3. Timers](3-timers.md) | miharu runs by itself: the alarm every minute, the summary every morning |

You also hear about [new errors within minutes](new-errors.md) and about
[numbers that are not normal](normal.md), without doing anything for it.

Then, if you want them: [which release a problem came after](releases.md), a [sign of life](server-down.md) for when the whole server is off, your own
[daily tests](daily-tests.md), the [AI report](ai-report.md), the
[likely cause straight after an alarm](explain.md), and a
[connection to Claude](connect-claude.md) to ask about your logs in a chat.

## What you need

- A Linux server that uses **systemd**. Ubuntu, Debian and Fedora do. If `systemctl --version` prints
  a version, yours does too.
- **Python 3.11 or newer**: `python3 --version`.
- Your app running as a **systemd service** or in **Docker containers**. For containers, read
  [Docker](docker.md) first.
- An ordinary user who can use `sudo`. Don't run miharu as root.
- An email account that can send mail. A Gmail account is fine.

## How it fits together

```
your apps ──> systemd or Docker (do they run?) > alarm, every minute ────────> email
         │                                        ├─> the likely cause, by AI (optional) ─> email
         │                                        └─> sign of life (optional) ─> a service outside
your server ──> disk, memory, CPU ────> what is normal, every minute ─> email
         ├──> journal (what they log) ──────> new errors, every minute ───> email
         └──> journal ──────────────────────> summary, every morning ─────> email
                                                  │
                                                  └─> AI report (optional) ─> email
```

- **systemd** starts your apps and keeps them running. The **journal** is where it keeps what they
  print.
- A **timer** is systemd's way to run something on a schedule. A timer starts miharu, it looks, and it
  stops. Only the optional [connector](connect-claude.md) runs all the time.
- `miharu.toml` says what to watch and where to send. `.env` holds the passwords.

## Read more about one part

- [Docker](docker.md)
- [The alarm](alarm.md)
- [New errors within minutes](new-errors.md)
- [What is normal](normal.md)
- [Which release did it](releases.md)
- [When the whole server is off](server-down.md)
- [Daily tests](daily-tests.md)
- [The daily summary](daily-summary.md)
- [The AI report](ai-report.md)
- [The cause, straight away](explain.md)
- [Connect to Claude](connect-claude.md)
- [Where everything is, updating and removing](files-and-updates.md)
- [Troubleshooting](troubleshooting.md)

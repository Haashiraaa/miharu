# Step 3: Timers

At the end of this page miharu runs by itself, also after the server restarts.

## Make the timers

```bash
cd ~/miharu && . .venv/bin/activate
miharu setup timers
```

This changes nothing on your system yet. It writes the timer files to `data/systemd/` and prints the
commands that install them, because those need `sudo`.

The summary comes at 06:00 UTC. For another time, add it, also in UTC: `miharu setup timers --at 05:30`.

## Install them

```bash
miharu setup timers --install
```

It runs the commands that it printed before, and `sudo` asks for your password. You can also copy them
and run them yourself.

## Check that it works

```bash
systemctl list-timers 'miharu-*' --no-pager
```

You should see `miharu-alarm.timer` and `miharu-digest.timer`, each with the time of its next run.

Now ask for yesterday's summary without waiting for the morning:

```bash
sudo systemctl start miharu-digest.service
```

It should arrive by email. **That's it: miharu is keeping watch.**

## See a real alarm (optional)

Stop a service that nobody is using at the moment, wait about 3 minutes for the email, and start it
again:

```bash
sudo systemctl stop shop-worker
sudo systemctl start shop-worker
```

A second email says that it is working again.

## One more thing: the server itself

miharu runs on the server, so it can't tell you when the whole server is off. A free service outside
can: see [When the whole server is off](server-down.md).

**Next, if you like:** [daily tests](daily-tests.md), [the AI report](ai-report.md), or how [the alarm](alarm.md) and
[the daily summary](daily-summary.md) work.

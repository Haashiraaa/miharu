# Where everything is, updating and removing

## Where everything is

```
~/miharu/
  miharu.toml              what to watch and where to send
  .env                     passwords and keys: keep it private
  .venv/                   the program itself
  data/                    treat it as private
    digest/<day>/          one folder a day: the cleaned log and the summary
    alarm.json             what the alarm has seen and told you
    watch.json             which errors are known, and what still has to be told
    normal.json            the numbers of the last days, one for each hour
    releases.json          when each release was put on
    explain/               what the AI still has to look into, and what it spent today
    connector/             the hash of the connector's password
    tests/                 how the last daily tests went, and what they printed
    errors/                miharu's own errors
    systemd/               the timer files that setup timers wrote

/etc/systemd/system/miharu-*     the installed copies of the timer files
/var/lib/miharu-connector/       which apps signed in to the connector, if you use it
```

## Change a setting

Edit `miharu.toml`, then run `miharu check now` to see that the file is still right. Nothing needs a
restart: every run reads the settings again.

Run `miharu setup timers --install` again only when you turn on the daily tests, the AI report or the
[explanations](explain.md), change
the time of the summary, or move the folder.

## Update

```bash
cd ~/miharu && . .venv/bin/activate
pip install --upgrade miharu          # with the AI report: "miharu[claude]"
sudo systemctl restart miharu-connector   # only if you use the connector
miharu setup all                      # keeps your settings, tests them, updates the timers
```

What is new is in the [changelog](../../CHANGELOG.md). Your settings stay as they are, so something new may
need a line in `miharu.toml`:

| Since | To get | Add |
|---|---|---|
| 0.5 | [new errors within minutes](new-errors.md) | `[watch]` |
| 0.7 | [your logs in a chat with Claude](connect-claude.md) | `miharu setup connector` |
| 0.8 | [the likely cause, straight after an alarm](explain.md) | `[explain]`, then `miharu setup timers --install` |
| 0.9 | [what is normal, and when a disk will be full](normal.md) | `[normal]` |
| 0.10 | [which release a problem came after](releases.md) | `[releases]` |
| 0.11 | [Docker containers](docker.md) watched | `containers`, then `miharu setup timers --install` |
| 0.11.1 | an answer when Claude asks which services run: it failed before | `miharu setup connector --install` once more |

## Remove

```bash
sudo systemctl disable --now miharu-alarm.timer miharu-digest.timer
sudo rm /etc/systemd/system/miharu-*
sudo systemctl daemon-reload
```

With the daily tests, the AI report or the explanations on, disable `miharu-tests.timer`,
`miharu-report.timer` or `miharu-explain.timer` too. With the connector, see
[how to turn it off](connect-claude.md#later), delete `/var/lib/private/miharu-connector` and
run `sudo userdel miharu-connector`. After that you can delete `~/miharu`, which also deletes the saved logs.

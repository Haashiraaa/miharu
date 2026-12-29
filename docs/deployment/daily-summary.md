# The daily summary

Every morning miharu reads yesterday's logs, saves a copy with
[private data taken out](../private-data.md), and emails you what matters. A day runs from midnight to
midnight, UTC.

## How to read it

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

- **Errors, Warnings:** how many, beside the two days before.
- **Service starts:** how often a service was started. More than your own deploys means it crashed.
- **Releases:** the versions you put on that day, if you told miharu
  [how to see them](releases.md).
- **NEW:** this kind of problem was not there on any other day still saved. Look at these first.
- **x9:** it happened 9 times. The same problem with other numbers counts as one kind, so `order=812`
  and `order=813` are both `order=N`.

You don't have to wait for the morning to hear about a NEW error: see
[New errors within minutes](new-errors.md).

On the first day there is nothing to compare with, so the other days and NEW are missing.

## Add more to it

These are in `miharu.toml`, with a `#` in front of each line. Take the `#` away to turn one on.

**Web requests**, and how many failed, from the access lines of uvicorn, nginx or Apache:

```toml
[[sections]]
name = "requests"
```

**Saved errors**, if your app uses [haashi](https://pypi.org/project/haashi/)'s `JsonlErrorLogger`.
They are counted by kind, and the [AI report](ai-report.md) gets the traceback of each:

```toml
[[sections]]
name = "errors"
settings = { files = ["/srv/shop/logs/errors_log.jsonl"] }
```

**Lines that are no error on their own**, but are one when they pile up. Give each a name and a pattern.
With a group in the pattern, `(\w+)` here, every reason is counted apart:

```toml
[[sections]]
name = "counts"
settings = { lines = { "Skipped orders" = 'order \S+ skipped: (\w+)' }, jump = 3, at_least = 5 }
```

```
Counted: Skipped orders: stock 9, Skipped orders: price 1
- JUMP Skipped orders: stock: 9, usually about 1.3 a day
```

A jump is `jump` times the average of the days still saved, and `at_least` that many. It needs three
saved days before it says anything.

Your own numbers, such as yesterday's orders: write a [plug-in](../plug-ins.md).

## Change it

```toml
[digest]
keep_days = 14                        # how long the saved days are kept
shown = 8                             # kinds of problem listed in the email
skip = ['HTTP/[\d.]+" [23]\d\d']      # lines not worth saving: here, web requests that went well
```

If one problem shows up as many kinds because a name in it changes, an `[[alike]]` rule makes them one.
There is an example at the end of `miharu.toml`.

## Read a day yourself

Each day has a folder, `data/digest/<day>/`:

| File | What it is |
|---|---|
| `summary.txt` | the email |
| `log.txt` | the whole day's log, private data taken out |
| `summary.json` | every kind of problem, with its first and last time and an example |

## Try it by hand

Your user needs to be allowed to read the logs. The timer already is. Do this once, then log out and
in again:

```bash
sudo usermod -aG systemd-journal $USER
```

```bash
miharu jobs digest --no-send              # yesterday: saves and prints, sends nothing
miharu jobs digest --day 2026-12-24       # another day that is still in the journal
```

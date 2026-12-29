# New errors within minutes

An app can keep running while something inside it fails. The [alarm](alarm.md) sees that the service is
up, and the [daily summary](daily-summary.md) tells you the next morning. This closes the gap: miharu
reads the new log lines every minute, and emails you about an error it has never seen before.

```
[Shop] New problem in the logs

Never seen before in the saved days:
- shop-worker, x3 since 14:02 UTC: [ERROR] claim failed for order=812 of <email>
```

It also tells you when an error you already know comes far more often than usual:

```
[Shop] Far more errors than usual

Far more often than usual:
- shop-api, x64 in an hour, usually about 6.0 a day: [ERROR] payment service: timeout
```

## Turn it on

A `miharu.toml` made with version 0.5 or newer has it already. In an older one, add this line at the end
of the alarm part, after `remind_hours`:

```toml
[watch]
```

That is all. The alarm's timer does the reading, so there is nothing to install.

## What you are getting into

- **Each kind of error is told once.** Then it is known, and you hear about it again only when it comes
  far more often than usual. The daily summary still counts every one. There is no "working again"
  message, because an error in a log is not something that ends.
- **It starts quietly.** The first run learns what is already in the saved days and in the last 24 hours
  of logs, and says nothing about it.
- **A new version of your app** may word its errors in another way. Those are new kinds, so expect a
  message after some of your releases.
- **At most one message every 15 minutes.** What comes up in between is kept and sent together.
- **Only lines that say they are errors count**: `[ERROR] ...`, `level=error`, or the last line of a
  Python traceback. If your app prints failures as plain text, miharu can't tell.
- **Private data is taken out first**, as everywhere else. The email does hold a piece of the log line, so
  read [what can't be caught](../private-data.md#what-it-cant-catch).

## Settings

```toml
[watch]
wait_minutes = 15                     # at least this long between two of these messages
warnings = false                      # true: new warnings too, not only errors
jump = 3                              # one hour with 3 times the errors of a usual day...
at_least = 20                         # ...and 20 or more is far more than usual
```

"Usual" is the average of the days still saved. It needs three of them before it says anything, and tells
you about the same error at most once in 24 hours.

If one problem keeps arriving as many new ones because a name in it changes, add an `[[alike]]` rule.
There is an example at the end of `miharu.toml`. To never hear about certain lines, add them to `skip`
under `[digest]`: they are then left out of the summary too.

## Try it

Let the alarm run once so that it has learned, then make a service that logs one error and ends. Its name
has to match `services`, here `shop-*`:

```bash
sudo systemd-run --unit=shop-test echo "[ERROR] this is only a test"
```

The email comes within about a minute. Use other words the second time: this error is known now.

## See more of the log

Look around the time in the email:

```bash
sudo journalctl -u shop-worker --since "2026-12-24 14:00 UTC" --until "2026-12-24 14:10 UTC"
```

## Turn it off

Take the `[watch]` block out of `miharu.toml`.

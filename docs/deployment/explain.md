# The cause, straight away

Optional. When the [alarm](alarm.md) or a [new error](new-errors.md) reaches you, Claude looks into it at
once and sends a second email with the likely cause and what to do.

```
[Shop] What is behind the alarm

1. The worker ran out of memory
What happens: shop-worker stopped while it was making the monthly export.
Since: 14:02 UTC, once
Likely cause: the last line before it stopped says MemoryError. The export reads all orders at once.
That is a guess until you see the same with another export.
What to do: start shop-worker again, and hold back the export until it reads in parts.
```

**The alarm never waits for this.** It goes out first, by itself. If Claude is slow, down or out of money,
you still get every alarm.

## What you are getting into

- **It costs money, on days when something is wrong.** You set two limits: one for a single explanation and
  one for a day. When the day's money is used up, you get one short email that says so, and the explanations
  start again after 00:00 UTC. The amounts are miharu's own estimate, so keep a monthly limit at
  [platform.claude.com](https://platform.claude.com) too.
- **Cleaned logs of that moment go to Anthropic**: the last 10 minutes, and what Claude looks up. With the
  AI report they went there once a day already, now also when something breaks. See
  [Private data](../private-data.md).
- **It can be wrong**, and it had only a few minutes. It says when a cause is a guess. Check before you act.
- **It changes nothing.** It can only read, like the [AI report](ai-report.md#how-far-to-trust-it).

## Turn it on

It uses the AI you set up for the [AI report](ai-report.md), so do that first. Then add this to
`miharu.toml`, above the `[[notifiers]]` part:

```toml
[explain]
max_usd = 0.20                        # for one explanation
max_usd_a_day = 0.60                  # for all of them together
```

Try it. This looks at your log of just now and prints the answer. It costs what one explanation costs,
which doesn't count towards the day, and sends no email:

```bash
miharu jobs explain --try
```

Then add its timer, `miharu-explain.timer`:

```bash
miharu setup timers --install
```

## What gets explained

- **A problem the first time you are told about it.** Not the reminders, and not "working again".
- **The same problem at most once in 24 hours**, also when it comes and goes.
- **Problems that come together are one email**, because they often have one cause.

One explanation usually comes a few minutes after the alarm. One that could not be made within an hour is
left out: by then the daily report is the better place.

When Claude can't answer, that explanation counts as if it had cost the most it may. So a bad day at the
provider can use up the limit of the day, and then the spending stops.

## Turn it off

```bash
sudo systemctl disable --now miharu-explain.timer
```

Then take the `[explain]` lines out of `miharu.toml`.

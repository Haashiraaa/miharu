# What is normal

Some problems build up before anything breaks: a disk fills, a program eats the memory, the app gets slower.
miharu measures these every minute, learns what is usual for **your** server, and tells you when a number is
far from it. You set no limits yourself.

```
[Shop] Something is not normal

- Disk / will be full in about 3 days: it is at 81% and grows by 7% a day.
- CPU is at 98%. Usual at this time of day: 4% to 31%.
- Answer time of 127.0.0.1:8000/health is at 1900 ms. Usual at this time of day: 40 ms to 65 ms.
```

These come through the [alarm](alarm.md): the same email, a reminder every 6 hours, and a message when it is
over.

## What it measures

| Number | You hear about it when |
|---|---|
| each disk | it is 90% full, will be full in 3 days, or is far fuller than usual |
| memory | it is 95% full, or far above usual |
| CPU | it is far busier than usual |
| answer time | an address of an [`http` check](alarm.md#what-it-looks-for) is far slower than usual |
| a number of your own | it is far above or below usual |

## Turn it on

A `miharu.toml` made with version 0.9 or newer has it already. In an older one, add this below the alarm
part:

```toml
[normal]
```

The alarm's timer does the measuring, so there is nothing to install. After ten minutes you can look:

```bash
miharu check normal          # the numbers now, beside what is usual
```

## How it decides

- **It learns for three days first.** Until then you only hear about a disk or memory that is almost full.
  How fast a disk grows is known after one day.
- **It compares with the same time of day.** A backup that keeps the CPU busy every night at 3 is normal at
  3, and not at noon.
- **"Far from usual" is outside everything seen at that time on the days before**, by a clear margin. For
  the CPU that is 30 points. An answer has to take twice as long, and at least 200 ms longer.
- **One odd day doesn't count** as usual, from five days on.
- **It has to last**: most of the last 10 minutes, and then three looks in a row like every alarm.

## What you are getting into

- **It learns bad habits too.** What goes on for two days or more becomes usual, and the message says that
  it is over. So look into the first one.
- **It doesn't know your week.** If Mondays are much busier, the first Monday can bring a message.
- **"Full in 3 days" is a sum, not a promise.** It takes the pace of the last day or the last week,
  whichever is slower. A disk that fills within hours is told at 90%, or when it is far fuller than usual.
- **An address is asked once more each minute**, to measure its answer time.
- **Nothing leaves your server but the email.** With the [explanations](explain.md) on, these numbers go to
  the AI together with the logs.

## A number of your own

Any command that prints one number will do, such as orders that wait or sign-ups of the last hour:

```toml
[[meters]]
name = "command"
settings = { label = "Orders waiting", command = ["/srv/shop/count_orders.sh"], tell = "high", least = 5 }
```

| Setting | What it does |
|---|---|
| `label` | what messages call it. A new name starts learning from the beginning |
| `command` | the program and its arguments, run every minute. It may take 10 seconds. Only use one that reads |
| `tell` | `"high"`, `"low"` or `"both"`. `"low"` suits a number that should not drop, such as orders an hour |
| `least` | a smaller difference than this is never worth a message |
| `unit` | written after the number, such as `" MB"` |

It counts as unusual from one and a half times the usual, or below two thirds of it.

You can also write a meter in Python: see [Plug-ins](../plug-ins.md).

## Settings

```toml
[normal]
minutes = 10                          # looks at this long: most of it has to be unusual
full_in_days = 3                      # tell when a disk will be full this soon
```

To turn it off, take `[normal]` out of `miharu.toml`.

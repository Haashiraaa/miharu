# The alarm

Every minute, miharu looks at your apps. When something is wrong, it tells you.

## What it looks for

| Check | You hear about it when |
|---|---|
| `systemd` | an enabled service is not running, or was restarted 3 times or more in 15 minutes |
| `http` | an address does not answer in 5 seconds, or answers with an error |
| `docker` | a container is not running, is unhealthy, or was restarted 3 times or more in 15 minutes |

`systemd` is on from the start, and `docker` as soon as you name [containers](docker.md). `http` is worth adding, because an app can be running and still not
answer. In `miharu.toml`:

```toml
[[checks]]
name = "http"
settings = { url = "http://127.0.0.1:8000/health" }
```

Use any address of your app that answers when all is well.

To hear about a disk that fills up, or a server that is slower than usual, see [What is normal](normal.md).

To see which of your releases a problem came after, see [Which release did it](releases.md).

To watch something of your own, such as orders that are waiting too long, write a
[plug-in](../plug-ins.md).

Errors in the logs of an app that keeps running are told too: see
[New errors within minutes](new-errors.md).

To get the likely cause in a second email, see [The cause, straight away](explain.md).

It also tells you when one of your [daily tests](daily-tests.md) fails.

## When it tells you

1. **Three bad looks in a row**, about 3 minutes, before the first message. So a restart or a deploy
   doesn't wake you up.
2. **Again every 6 hours** while the problem is still there.
3. **Once more when it is over.**

If a message can't be sent, it tries again a minute later.

You can change the first two:

```toml
[alarm]
confirm = 3                           # looks in a row before you are told
remind_hours = 6
```

and what counts as a service that keeps crashing:

```toml
[[checks]]
name = "systemd"
settings = { loop_restarts = 3, loop_minutes = 15 }
```

## Stopping an app on purpose

A service that is stopped but still enabled counts as broken. Pause the alarm first:

```bash
sudo systemctl stop miharu-alarm.timer
```

If you use a [sign of life](server-down.md), pause the check on that website too. Turn the alarm on
again when you are done:

```bash
sudo systemctl start miharu-alarm.timer
```

A service you stop for good should also be disabled (`sudo systemctl disable shop-old`). miharu then
leaves it alone.

## Try it by hand

```bash
miharu check now             # looks once and prints what is wrong; sends nothing
```

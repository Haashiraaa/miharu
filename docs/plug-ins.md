# Plug-ins

Every part of miharu that you may want to swap is a plug-in, picked by name in `miharu.toml`.

| Kind | What it does | Built in |
|---|---|---|
| check | something the alarm looks at | `systemd`, `docker`, `http` |
| meter | a number whose [normal range](deployment/normal.md) is learned | `disk`, `memory`, `cpu`, `http`, `command` |
| section | extra lines in the daily summary | `requests`, `errors`, `counts` |
| notifier | a way to send messages | `email`, `console` |
| source | where the logs are read from | `journald`, `docker` |
| ai | who writes the AI report | `claude` |

## Write your own

A plug-in is a Python class in a file beside `miharu.toml`. This check warns when more than 50 orders
are waiting. Save it as `my_checks.py`:

```python
from pathlib import Path

from miharu.checks.base import Check


class Queue(Check):
    name = "queue"

    def run(self, services, state, now):
        waiting = len(list(Path("/srv/shop/queue").iterdir()))
        return {"long": f"{waiting} orders are waiting."} if waiting > 50 else {}
```

It returns what is wrong: a short key of your choice, and the sentence that is sent to you. An empty
`{}` means all is well.

Turn it on in `miharu.toml`. The `plugins` line goes at the top, under `services`:

```toml
plugins = ["my_checks"]

[[checks]]
name = "queue"
```

and try it with `miharu check now`.

## The other kinds

Each kind has a `base.py` that says what to write:

| Kind | You write | Look at |
|---|---|---|
| check | `run()` | [checks/base.py](../miharu/checks/base.py), [http.py](../miharu/checks/http.py) |
| meter | `measure()` | [meters/base.py](../miharu/meters/base.py), [memory.py](../miharu/meters/memory.py) |
| section | `data()` and `render()`, and `see()` to read log lines | [sections/base.py](../miharu/sections/base.py), [requests.py](../miharu/sections/requests.py) |
| notifier | `send()` | [notifiers/base.py](../miharu/notifiers/base.py), [email.py](../miharu/notifiers/email.py) |
| source | `read()`, and `since()` if it can start in the middle of a day | [sources/base.py](../miharu/sources/base.py), [journald.py](../miharu/sources/journald.py) |
| ai | `write()`; a `max_usd` setting is needed for `[explain]` | [ai/base.py](../miharu/ai/base.py), [claude.py](../miharu/ai/claude.py) |

A notifier gets the plain text of each message through `send()`. If your channel can show more, such as
headings and colours, write `deliver()` too: it gets the same message in parts (`Message` in
[schemas.py](../miharu/schemas.py)), as [email.py](../miharu/notifiers/email.py) does.

## Good to know

- A check or section that breaks is reported, and never stops the others.
- A plug-in can do anything miharu's user can. Only use code you trust.

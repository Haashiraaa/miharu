# Which release did it

Optional. Most new problems come from a change you made yourself. Tell miharu how to see which version of
your app is on the server, and it says when a problem began soon after a new one:

```
[Shop] Something has stopped working

- shop-worker.service is not running (systemd says failed, failed). (for 2 min) It began 4 minutes after 1.80 was released.
```

You see the same with [new errors](new-errors.md) and with [numbers that are not normal](normal.md). The
[daily summary](daily-summary.md) lists the releases of the day, and the
[AI](explain.md) gets them too when it looks for a cause.

## Turn it on

Add a command that prints the version to `miharu.toml`, below the alarm part. Your deploys stay as they are.

If your app is a git folder on the server, this prints its newest tag:

```toml
[releases]
version = ["git", "-C", "/srv/shop", "describe", "--tags", "--always"]
```

Any other command that prints the version works too:

| Your version is | The command |
|---|---|
| in a file | `["cat", "/srv/shop/VERSION"]` |
| the tag of a Docker image | `["docker", "inspect", "--format", "{{.Config.Image}}", "shop-api-1"]` |
| an installed Python package | `["/srv/shop/.venv/bin/python", "-c", "from importlib.metadata import version; print(version('shop'))"]` |

Try it with `miharu check now`. It says so when the command does not work.

The command runs every minute with the alarm, so there is nothing to install. The first version it sees is
only remembered. The next one that is different counts as a release, and so does going back to an older one.

## What you are getting into

- **After is not because of.** A problem that began 4 minutes after a release may have another cause. It
  tells you where to look first.
- **The time is when the new version was on the disk**, to the minute. Your app may have restarted a little
  later.
- **The command runs every minute.** Use one that is quick and only reads. It may take 10 seconds.

## Settings

```toml
[releases]
version = ["cat", "/srv/shop/VERSION"]
hours = 6                             # a problem that begins later than this is not linked
```

To turn it off, take the `[releases]` lines out of `miharu.toml`.

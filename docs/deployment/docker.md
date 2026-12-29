# Docker

miharu can watch Docker containers as well as systemd services. It tells you when one stops, turns unhealthy
or keeps crashing, and reads the logs of all of them. Everything else works the same.

miharu itself does not run in a container. It lives on the server, beside Docker, and its timers use systemd.
So this is for a Linux server of your own, not for a service that only takes your container, such as
Cloud Run or Fargate.

## Let miharu ask Docker

miharu asks through the `docker` command, so your user must be allowed to use it. Try this without `sudo`:

```bash
docker ps
```

If it says `permission denied`:

```bash
sudo usermod -aG docker "$USER"       # then log out and in again
```

**Know what that means: whoever may use Docker can do anything on the server, like root.** That is how Docker
works. miharu only ever runs `docker ps`, `docker inspect` and `docker logs`, but anyone who gets into this
user's account has the whole server.

## Say what to watch

`miharu setup all` finds the containers that run and asks which to watch. By hand, in `miharu.toml`:

```toml
name = "Shop"
containers = ["shop-*"]               # every container whose name starts with shop-
```

`docker ps -a` shows the names. Compose makes them from the project, the service and a number, such as
`shop-api-1`. With some parts in Docker and some not, fill in both:

```toml
services = ["shop-worker"]
containers = ["shop-db-1"]
```

Then look once, and install the timers again if you had them already. They need the right to ask Docker too:

```bash
miharu check now
miharu setup timers --install
```

## What counts as a problem

| You hear about it when | Good to know |
|---|---|
| a container is not running, and its restart policy is `always` or `unless-stopped` | also when you stopped it yourself |
| a container ended with an error | one that did its work and ended well, such as a migration, is fine |
| Docker calls it unhealthy | only if your image or Compose file has a health check |
| it was restarted 3 times or more in 15 minutes | |
| no container has the name any more | |

A deploy that is over within 3 minutes is no alarm, as [everywhere](alarm.md#when-it-tells-you).

## Docker loses logs

Docker deletes a container's log together with the container, and `docker compose up` after a change makes a
new container. So after a deploy, **everything the old one logged that day is missing in the next morning's
summary**. [New errors](new-errors.md) are not affected much: those are read every minute.

To keep the lines, let Docker write them to the systemd journal. `docker logs` still works, and miharu reads
them there by itself. In the Compose file, for each service:

```yaml
services:
  api:
    logging:
      driver: journald
```

It counts from the next time the container is made. How long the journal keeps them is up to its own
settings.

## What works differently

- **[Ask Claude in a chat](connect-claude.md)**: containers are only in the days that are saved, not in today's
  log. A program that is open to the internet must not have the rights of root.
- **[Which release did it](releases.md)**: the tag of the image can be the version.

## Turn it off

Take `containers` out of `miharu.toml` (`services` must then have a name in it) and run
`miharu setup timers --install`.

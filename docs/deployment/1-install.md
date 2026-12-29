# Step 1: Install

At the end of this page miharu knows your apps and can look at them.

## Install the package

Give miharu a folder of its own. Its settings and its data will live there.

```bash
mkdir ~/miharu && cd ~/miharu
python3 -m venv .venv
. .venv/bin/activate
pip install miharu
```

If the second line fails on Ubuntu or Debian, run `sudo apt install python3-venv` and try it again.

**Each time you log in again**, go back to the folder and turn the environment on before you use
`miharu`:

```bash
cd ~/miharu && . .venv/bin/activate
```

## Find the names of your services

Does your app run in Docker? Then see [Docker](docker.md#say-what-to-watch) for this step and the next.

```bash
systemctl list-unit-files --type=service --state=enabled
```

Look for your own apps in the list. `shop-api.service` is called `shop-api` here.

## Say what to watch

```bash
miharu setup config
nano miharu.toml
```

The first command writes the settings file, with a comment on every setting. For now, change only the
two settings near the top:

```toml
name = "Shop"                         # starts every message
services = ["shop-*"]                 # every service whose name starts with shop-
```

You can also name them one by one: `services = ["shop-api", "shop-worker"]`.

## Check that it works

```bash
miharu check now
```

You should see:

```
Everything is working.
```

If it says `No enabled service matches ...`, the name in `services` is wrong, or the service was never
enabled (`sudo systemctl enable shop-api`). Anything else it prints is a problem it found.

**Next: [Step 2, Email](2-email.md)**

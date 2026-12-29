# The AI report

Optional. 20 minutes after the daily summary, Claude reads it, looks further into the logs, and emails
you what is wrong, the likely cause and what to do.

Set up the [daily summary](3-timers.md) first: the AI works from what it saves.

## Before you turn it on

**Your logs leave your server.** The cleaned logs go to Anthropic, the company behind Claude. Cleaning
can't catch everything, so read a few saved logs first (`data/digest/<day>/log.txt`) and see
[Private data](../private-data.md). If your app has users, name Anthropic in your privacy policy.

**It costs money.** You pay Anthropic for what each report uses. miharu stops looking things up in
time to keep one report under about $0.50, which you can change, and each report ends with what it
cost.

## Turn it on

**1. Get a key.** Make an account at [platform.claude.com](https://platform.claude.com), add some
credit and create an API key. Set a monthly spending limit there too. Add the key to `.env`:

```
ANTHROPIC_API_KEY=paste-the-key-here
```

**2. Install the extra part:**

```bash
cd ~/miharu && . .venv/bin/activate
pip install "miharu[claude]"
```

**3. Fill in `[report]`** in `miharu.toml`. Say in a sentence or two what your app is: the report gets
better for it.

```toml
[report]
ai = { name = "claude", settings = { api_key = "env:ANTHROPIC_API_KEY", max_usd = 0.50 } }
about = "A web shop: shop-api serves it, shop-worker sends the orders."
```

**4. Try it.** This makes a real report and costs what one costs, but sends no email. It needs a saved
day, and your user must be able to [read the logs](daily-summary.md#try-it-by-hand):

```bash
miharu jobs digest --no-send
miharu jobs report --no-send
```

**5. Add its timer.** `miharu setup timers --install`. There is now one more, `miharu-report.timer`.

## Let it see more (optional)

**Commands.** The AI may run the ones you list, exactly as you wrote them, and no others. List only
commands that read:

```toml
[report.commands]
disk = ["df", "-h"]
memory = ["free", "-m"]
```

**Your code**, so it can find the line behind an error. This sends the code it reads to Anthropic. It
goes in the `[report]` block, above `[report.commands]`:

```toml
code_dir = "/srv/shop"                # a git folder; files that sound like secrets are left out
```

To have the AI look into a problem the moment it happens, not only once a day, see
[The cause, straight away](explain.md).

## How far to trust it

- It can only read. It has no way to change your server or your app.
- It can be wrong. Check before you act on what it says.
- Someone who can make your app log a line can try to mislead it. So it is told to treat logs as data,
  and links are taken out of the report.

## Turn it off

```bash
sudo systemctl disable --now miharu-report.timer
```

Then put a `#` in front of the `[report]` lines in `miharu.toml`.

# Connect miharu to Claude

Optional. Ask Claude about your server in a normal chat: "why did the worker restart this morning?" Claude
asks miharu for the logs it needs, and answers from them. You copy and paste nothing.

You need a Claude account. A free one can have one custom connector.

## How it works

Your logs are on your server, and Claude runs on Anthropic's computers. So Claude needs a way to your
server, and you need a lock on it:

```
you, in a chat ──> Claude ──> https://miharu.example.com ──> the connector ──> cleaned logs
                                (your web server, HTTPS)      (on your server)
```

- **The address** is how Claude finds your server.
- **The connector** is a small program of miharu's. It answers five questions, and can do nothing else.
- **The password** decides who gets answers. You type it on miharu's own page, once for each app. Claude
  never sees it.

Nothing is sent while nobody asks. miharu can't start a chat or push logs to Claude. To hear about a
problem, you still have the [alarm](alarm.md) and the other emails.

## What Claude can ask

| Question | What it gets |
|---|---|
| `services` | which of your services run now, since when, and how often they were restarted |
| `days` | the saved days, with the number of errors and warnings |
| `summary` | the kinds of problem of one day, also of today so far |
| `search_log` | the lines of a day that hold certain words |
| `read_log` | the lines between two times |

## What you are getting into

Read this before you turn it on.

- **Your server gets one more door to the internet.** It is locked with a long password that miharu makes,
  and it only ever hands a key to Claude's own address or to a program on your own computer. Still, a door
  that is not there is safer.
- **Cleaned logs go to Anthropic**, as part of your chat. Cleaning can't catch everything: read
  [what it can't catch](../private-data.md#what-it-cant-catch) and a saved log first.
- **The rules of your Claude account count, not those of the API.** They can differ in how long chats are
  kept, and in whether they may be used to improve Claude. Look at the privacy settings of your account
  first. If your app has users, your privacy policy has to be true for this too.
- **Everyone who can use your Claude account can read these logs.**
- **A log line can try to trick Claude**, because people outside can make your app log something. The
  connector only reads and takes links out, and tells Claude to treat logs as data. Be careful with other
  connectors in the same chat that can send or change things.

What limits the damage if something goes wrong: the connector runs as a user of its own, can't see your
`.env` or the rest of your home folder, and can't connect to anything outside the server.

**With [Docker](docker.md)**, Claude sees containers only in the days that are saved, not today. Asking Docker
takes the rights of root, and a program that is open to the internet must not have them. The answer says so.

## Set it up

**1. Make the address.** Where you manage your domain, add an **A record** for a name such as
`miharu.example.com`, with the IP address of your server. An IPv6 address alone is not enough for Claude.

**2. Install the part and run the set-up:**

```bash
cd ~/miharu && . .venv/bin/activate
pip install "miharu[connector]"            # with the AI report too: "miharu[claude,connector]"
miharu setup connector --install
```

It asks for the address, shows the password **once**, and starts the service with `sudo`. Keep the password
in a password manager. Without `--install` it only prints the commands.

**3. Lead the address to it.** With [Caddy](https://caddyserver.com), which gets the HTTPS certificate by
itself, add this to `/etc/caddy/Caddyfile`:

```
miharu.example.com {
    reverse_proxy 127.0.0.1:8790
}
```

```bash
sudo systemctl reload caddy
```

With nginx, send the address to `http://127.0.0.1:8790`, and pass on `Host` and `X-Forwarded-For`.

**4. Check it from your own computer:**

```bash
curl -i https://miharu.example.com/mcp
```

The first line should say `401`. That is right: it is locked.

**5. Connect Claude.** Open [Connectors](https://claude.ai/customize/connectors), choose to add a custom
connector, and paste the address **with `/mcp` at the end**: `https://miharu.example.com/mcp`. Choose
Connect, and type the password on the page with the miharu logo.

In Claude Code: `claude mcp add --transport http miharu https://miharu.example.com/mcp`, then `/mcp`.

**6. Ask something:** "Use miharu. Which of my services are running, and what went wrong today?"

## Later

| I want to... | Do |
|---|---|
| disconnect everything, or lost the password | `miharu setup connector --new-password`: works at once |
| see who signed in and what was asked | `sudo journalctl -u miharu-connector` |
| use a changed `miharu.toml`, or a new version | `sudo systemctl restart miharu-connector` |
| connect another AI app | add its sign-in return address, below |
| turn it off | `sudo systemctl disable --now miharu-connector`, take the address out of Caddy and remove it in Claude |

A sign-in lasts for 60 days after it was last used.

```toml
[connector]
url = "https://miharu.example.com"
port = 8790                           # on this server only
redirects = ["https://other-app.example/callback"]
```

Only add an address that the other app's own guide gives: whoever is behind it can get a key.

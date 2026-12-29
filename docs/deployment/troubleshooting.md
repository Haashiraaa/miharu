# Troubleshooting

Start with these two. They say most of what can be wrong:

```bash
cd ~/miharu && . .venv/bin/activate
miharu check now
sudo journalctl -u 'miharu-*' -n 40 --no-pager      # what the timers' last runs said
```

## Commands

**`miharu: command not found`**: go to the folder and turn the environment on, as in the first line
above.

**`miharu.toml could not be read`**: you are in another folder. Go to `~/miharu`.

**`... is not set`**, for example `miharu.toml uses env:SMTP_PASSWORD, but SMTP_PASSWORD is not set`:
the line is missing or empty in `.env`, or `.env` is not beside `miharu.toml`. Nothing runs until it is
there, the alarm included.

**`No enabled service matches ...`**: see [Step 1](1-install.md#check-that-it-works).

## Docker

**`docker could not be asked: may this user use docker?`**: see [Docker](docker.md#let-miharu-ask-docker). Log
out and in again after you added your user to the group.

**`No container matches ...`**: compare the name with `docker ps -a`. Compose puts the project in front and a
number behind, such as `shop-api-1`, so `shop-*` is the safe way to write it.

**A container that you stopped yourself is told as a problem**: its restart policy says that it stays up.
Remove it with `docker rm`, or pause the alarm.

**Lines of yesterday are missing in the summary**: the container was made again since. See
[Docker loses logs](docker.md#docker-loses-logs).

## Email

**`email: failed: the mail server did not take it (...)`**. What is in the brackets says why:

| In the brackets | What to do |
|---|---|
| `SMTPAuthenticationError` | The address or password is wrong. Use an app password, not your normal one. |
| `gaierror` | `host` is misspelled. |
| `TimeoutError` | Your hosting company may block this port. Try 587 in place of 465, or ask them. |

**It says `sent`, but nothing arrives**: look in the spam folder, and check the address in `to`.

## The heartbeat

**`heartbeat: failed: the service does not know that address`**: copy the ping address again, all of it.

**`no answer from that address`**: a typing mistake in it, or your server may not open web pages.

**The service says your server is down, and it isn't**: look at `systemctl list-timers 'miharu-*'` and at
the second command on top of this page. miharu is not running, or its alarm emails don't get out.

## New errors

**`The new log lines can't be read`**: the reason is in what the timers' last runs said, the second command
on top of this page. Most often miharu's user may not read the journal: `miharu setup timers --install`
gives the timers that right.

**An error was in the log and no email came**: its kind was known already, the line does not say that it
is an error, or `[watch]` is not in `miharu.toml`. See [New errors within minutes](new-errors.md).

## What is normal

**A message about a number that is fine**: something about your server changed, such as a bigger job at
night. It is learned within a day or two. For a number of your own, set `least` higher.

**`The command meter does not work`**: the command has to print one number and nothing else. Run it by hand
as miharu's user.

**`still learning`** in `miharu check normal`: it needs three days that include this time of day.

## Releases

**`The command in [releases] prints no version`**: run the command by hand as miharu's user. With git,
`detected dubious ownership` means the folder belongs to another user: allow it with
`git config --global --add safe.directory /srv/shop`.

## The summary

**`No log lines at all`**: when you ran it by hand, your user may not be allowed to read the logs. See
[Try it by hand](daily-summary.md#try-it-by-hand). From the timer, it means the services logged nothing
that day, or the names in `services` are wrong.

**A section `could not be read`**: often a file it needs isn't there. The reason is in
`data/errors/errors_log.jsonl`.

## The AI report

**`There is no AI report today: Claude answered 401`**: the key is wrong or was deleted. For any other
number, look at the [Claude Console](https://platform.claude.com): often the credit has run out.

**`nothing is saved for ...`**: run `miharu jobs digest --no-send` first.

## The explanations

**`Explanations are asked for but not made`**: `[explain]` is in `miharu.toml`, but its timer is not
installed. Run `miharu setup timers --install`.

**`No explanation for the alarm`**: the email says why. `The $0.60 for today is used up` is your own limit.
`Claude answered 401` means the key is wrong, `400` or `429` often that the credit is used up.

**An alarm came and no explanation**: it was a reminder, or the same problem was explained in the last 24
hours. See `sudo journalctl -u miharu-explain -n 40`.

## The connector

First: `sudo systemctl status miharu-connector` and `sudo journalctl -u miharu-connector -n 40`.

**Claude says it couldn't reach the server**: run `curl -i https://miharu.example.com/mcp` on your own
computer. `401` is right. No answer means the DNS record or the firewall (ports 80 and 443) is not ready.
`502` means the service is not running.

**`421`**: the address in `[connector]` is not the one you used, or your web server does not pass on `Host`.

**`Too many tries`**: five wrong passwords in 15 minutes. Wait, or make a new one with
`miharu setup connector --new-password`.

**The service does not start, and it says `Permission denied`**: its user can't read the program or a saved
day. `ls -l data/digest` should show that others may read (`r--` at the end).

**It worked, and now it asks to sign in again**: 60 days without use, or a new password.

## Still stuck?

[Open an issue](https://github.com/Haashiraaa/miharu/issues) with the command you ran and what it
printed. Issues are public: take out passwords, addresses and anything about your users first.

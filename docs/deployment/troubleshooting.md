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

## Still stuck?

[Open an issue](https://github.com/Haashiraaa/miharu/issues) with the command you ran and what it
printed. Issues are public: take out passwords, addresses and anything about your users first.

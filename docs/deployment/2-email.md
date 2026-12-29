# Step 2: Email

At the end of this page there is a test message from miharu in your inbox.

## Get a password for miharu

Most mail providers don't let a program use your normal password. They give you a separate one, an
**app password**.

**Gmail:** turn on 2-Step Verification for your Google account, then make a password at
[myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
([Google's help page](https://support.google.com/accounts/answer/185833)).

**Any other provider:** look for "SMTP" and "app password" in its help. You need the server's address
(the host), the port, and the password.

## Save it in `.env`

The password goes in a file called `.env`, beside `miharu.toml`, and never in `miharu.toml` itself.

```bash
cd ~/miharu
nano .env
chmod 600 .env          # only you can read it
```

```
SMTP_PASSWORD="paste the app password here"
```

## Tell miharu to use it

In `miharu.toml`, find this block:

```toml
[[notifiers]]
name = "console"                      # only prints: replace it with this one
```

Replace it with yours:

```toml
[[notifiers]]
name = "email"
settings = { host = "smtp.gmail.com", port = 465, user = "you@gmail.com", password = "env:SMTP_PASSWORD", to = "you@gmail.com" }
```

`"env:SMTP_PASSWORD"` means "the value of `SMTP_PASSWORD` in `.env`". Leave it exactly like that. `to`
is where the messages go, and can be another address.

If your provider gives you port 587, write that instead: both work.

## Check that it works

```bash
miharu check channels
```

You should see `email: sent`, and a message called **[Shop] Test** should arrive. If it doesn't, look in
your spam folder, then in [Troubleshooting](troubleshooting.md#email).

## What the emails look like

Each kind of message has its own colour: red for an alarm, orange for a problem in the logs, green when
all is well again. The logo is inside the email, so opening one loads nothing from the internet. A mail
program that shows no HTML gets the same message as plain text. The examples in these pages show that text.

**Next: [Step 3, Timers](3-timers.md)**

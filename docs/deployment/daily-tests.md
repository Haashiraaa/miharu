# Daily tests

Optional. An app can run, log nothing wrong, and still do the wrong thing: a shop that takes no orders,
a reader that misreads. Only trying it out shows that. miharu runs your own test commands once a day
and tells you when one fails.

## Turn it on

**1. Have a command that tries your app** and ends with an exit code other than 0 when something is
wrong. Any program or script will do. Lines with `FAIL` or `ERROR` in capitals are the ones you get in
the email.

**2. Name it in `miharu.toml`:**

```toml
[tests]
minutes = 15                          # one that takes longer has failed

[tests.commands]
order = ["/srv/shop/.venv/bin/python", "/srv/shop/try_an_order.py"]
```

It runs in miharu's folder, exactly as written and without a shell, so give the full path of the
program.

**3. Try it:**

```bash
miharu jobs tests
```

**4. Start its timer:** `miharu setup timers --install`. It runs an hour before the summary, at 05:00
UTC if you never changed that.

## When one fails

The [alarm](alarm.md) tells you within a few minutes, again every 6 hours, and once more when the test
works again:

```
[Shop] Something has stopped working

- The daily test 'order' failed (exit code 1). It says: [FAIL] the order was not saved (for 2 min)
```

Everything the test printed, with private data taken out, is in `data/tests/order.txt`. After a fix,
run `miharu jobs tests` again instead of waiting for tomorrow.

You also hear about it when a test has not run for 26 hours.

## Good to know

- A test does whatever your command does. Let it use a test account, never a real customer's.
- If it uses something you pay for, it does so every day.

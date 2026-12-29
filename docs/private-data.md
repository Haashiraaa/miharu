# Private data

Logs often hold things about your users. miharu takes out what it can recognise before it saves a line
or sends it anywhere.

## What is taken out

| In your log | What is saved |
|---|---|
| email addresses | `<email>` |
| IP addresses | `<ip>` |
| numbers of 10 digits or more, such as phone numbers | `<number>` |
| passwords, keys and tokens | `<secret>` |
| Telegram names | `@<name>` |
| what follows the `?` in a link | `?<query>` |
| values that a database error quotes | `<removed>` |

## What it can't catch

It knows shapes, not meaning. A customer's name looks like any other word, so it stays. **Read a saved
log yourself** before you share one or turn on the AI report: `data/digest/<day>/log.txt`.

If you find something private, add a rule to `miharu.toml`. This one hides what follows `customer=`:

```toml
[[clean]]
pattern = 'customer=\S+'              # a regular expression
replace = 'customer=<name>'
```

Then run `miharu jobs digest --no-send` and look again. Rules don't change the days already saved.

Better still, don't let your app print it.

## Where your data goes

- **Saved on your server**, in `data/`, for 14 days unless you change `keep_days`. Treat that folder as
  private.
- **Sent to you**, in the emails you set up. They can hold pieces of cleaned log lines.
- **Sent to the AI's provider**, only if you turn on the [AI report](deployment/ai-report.md) or the
  [explanations](deployment/explain.md).
- **Sent to Claude when you ask it about your logs**, only if you set up the
  [connector](deployment/connect-claude.md). The rules of your own Claude account count then.
- **A visit to one web address every minute**, only if you set up a [sign of life](deployment/server-down.md).
  Nothing from your logs goes with it.

Nothing goes anywhere else, and nothing goes to the makers of miharu.

# When the whole server is off

miharu runs on your server, so when the server is off, it can't email you. Something outside has to
notice. miharu gives it a sign of life: every minute, after the alarm has looked, it opens one web
address. When that stops, the service behind the address emails you.

It also covers miharu itself: a timer that was never started, or a mistake in `miharu.toml`.

## Turn it on

`miharu setup all` asks for the address. By hand:

**1. Make a check** at [healthchecks.io](https://healthchecks.io), which is free for a few checks. Set
its **period to 1 minute** and its **grace time to 5 minutes**, so a restart of the server is no alarm.
Any other service that waits for a regular visit to an address works too.

**2. Put its ping address in `.env`.** Keep it to yourself: whoever has it can fake the sign of life.

```
MIHARU_HEARTBEAT_URL=https://hc-ping.com/your-own-address
```

**3. Try it:** `miharu check channels` should say `heartbeat: sent`, and the check on the website turns
green.

## Good to know

- Nothing about your server is sent. The service sees a visit from your server's IP address.
- When miharu has an alarm to tell you and no email gets through, it leaves the sign of life out. So
  the service outside tells you that something is wrong.
- **Pausing the alarm** (`sudo systemctl stop miharu-alarm.timer`) stops the sign of life too. Pause
  the check on the website as well.
- It says that your server is up, not that people can reach your site. An uptime monitor on your web
  address tells you that, and the two go well together.

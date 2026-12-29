"""The sign-in page. No script, and nothing loaded from elsewhere."""

from __future__ import annotations

import base64
from html import escape
from urllib.parse import urlsplit

from starlette.responses import HTMLResponse

from miharu.notifiers.layout import FONT, INK, LOGO, SOFT

PAGE = """\
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>miharu</title><style>
body{{margin:0;background:#eceef3;color:{ink};{font};display:grid;place-items:center;min-height:100vh}}
main{{background:#fff;border-radius:16px;padding:28px;margin:16px;max-width:380px;box-sizing:border-box}}
h1{{font-size:21px;line-height:1.3;margin:16px 0 8px}} p{{font-size:15px;line-height:1.5;color:{soft};margin:0 0 14px}}
label{{font-size:14px;font-weight:600}} b{{color:{ink}}}
input{{width:100%;box-sizing:border-box;font-size:16px;padding:12px;margin:6px 0 14px;border:1px solid #b9bdcc;border-radius:10px}}
button{{width:100%;font-size:16px;font-weight:600;padding:13px;border-radius:10px;border:0;background:#15172e;color:#fff;cursor:pointer}}
button.no{{background:none;color:{soft};margin-top:6px}} .wrong{{color:#b3202e;font-weight:600}}
</style></head><body><main><img src="data:image/png;base64,{logo}" width="48" height="48" alt="miharu">{inside}</main></body></html>
"""
ASK = """\
<h1>Let {app} read the logs of {name}?</h1>
<p>It can read cleaned logs and see which services run. It can't change anything.</p>
<p>You will be sent back to <b>{host}</b>. Go on only if you just started this yourself.</p>
{wrong}<form method="post"><input type="hidden" name="request" value="{key}">
<label for="password">Connector password</label>
<input id="password" name="password" type="password" autocomplete="current-password" autofocus>
<button name="answer" value="yes">Allow</button><button class="no" name="answer" value="no">Cancel</button></form>"""


def show(inside: str, status: int = 200, back_to: str = "") -> HTMLResponse:
    """`back_to`: browsers check the form's address and also where its answer leads."""
    parts = urlsplit(back_to)
    target = f" {parts.scheme}://{parts.netloc}" if parts.netloc else ""
    logo = base64.b64encode(LOGO.read_bytes()).decode()
    policy = f"default-src 'none'; img-src data:; style-src 'unsafe-inline'; form-action 'self'{target}; frame-ancestors 'none'; base-uri 'none'"
    headers = {
        "Content-Security-Policy": policy,
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    }
    body = PAGE.format(ink=INK, soft=SOFT, font=FONT, logo=logo, inside=inside)
    return HTMLResponse(body, status, headers)


def ask(name: str, app: str, key: str, back_to: str, wrong: str = "", status: int = 200) -> HTMLResponse:
    host = urlsplit(back_to).hostname or ""
    where = "a program on this computer" if host in ("localhost", "127.0.0.1") else host
    said = f'<p class="wrong" role="alert">{escape(wrong)}</p>' if wrong else ""
    inside = ASK.format(app=escape(app), name=escape(name), host=escape(where), key=escape(key), wrong=said)
    return show(inside, status, back_to)


def over() -> HTMLResponse:
    return show("<h1>This sign-in is over</h1><p>Go back to Claude and choose Connect again.</p>", 400)

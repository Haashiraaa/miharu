"""How a message looks as an email: a header with the logo, a title, and blocks under it.

Mail programs drop style sheets and know little modern CSS, so this uses tables and styles on each
element. Everything that comes from a message is escaped: a log line can hold HTML. The logo is a
picture inside the email itself, so opening one loads nothing from the internet.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from miharu.schemas import Block, Item, Message, Stat, Tone

LOGO = Path(__file__).with_name("logo.png")
LOGO_ID = "miharu-logo"
COLORS: dict[Tone, str] = {"plain": "#4a5070", "bad": "#c6303e", "warn": "#b26a00", "good": "#1e7f4f"}
FONT = "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONO = "font-family:Menlo,Consolas,'DejaVu Sans Mono',monospace"
INK, SOFT = "#1b1d2e", "#5b6078"
PREVIEW = 120  # characters shown beside the subject in the inbox

PAGE = """\
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta name="color-scheme" content="light"><title>{subject}</title></head>
<body style="margin:0;padding:0;background:#eceef3">
<div style="display:none;max-height:0;overflow:hidden">{preview}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eceef3"><tr><td align="center" style="padding:20px 10px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:14px;{font};color:{ink}">
<tr><td style="padding:16px 20px;border-bottom:4px solid {color}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="44"><img src="cid:{logo}" width="34" height="34" alt="" style="display:block;border:0"></td>
<td style="font-size:19px;font-weight:700">miharu</td>
<td align="right" style="font-size:14px;color:{soft}">{app}</td></tr></table></td></tr>
<tr><td style="padding:20px">{kind}<div style="font-size:21px;line-height:1.3;font-weight:700;margin:0 0 16px">{title}</div>
{blocks}</td></tr>
<tr><td style="padding:14px 20px;background:#f7f7fa;border-radius:0 0 14px 14px;font-size:12px;color:{soft}">Sent by miharu from your own server. Private data it recognised was taken out.</td></tr>
</table></td></tr></table></body></html>
"""


def text(value: str) -> str:
    return escape(value).replace("\n", "<br>")


def stats(found: tuple[Stat, ...]) -> str:
    if not found:
        return ""
    cells = "".join(
        f'<td width="{100 // len(found)}%" style="background:#f7f7fa;border:3px solid #ffffff;border-radius:12px;padding:11px 13px">'
        f'<div style="font-size:23px;font-weight:700;color:{COLORS[s.tone]}">{text(s.value)}</div>'
        f'<div style="font-size:13px">{text(s.label)}</div>'
        f'<div style="font-size:12px;color:{SOFT}">{text(s.note)}</div></td>'
        for s in found
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 14px"><tr>{cells}</tr></table>'


def rows(found: tuple[tuple[str, str], ...]) -> str:
    return "".join(
        f'<div style="font-size:14px;line-height:1.5;margin:0 0 8px"><b>{text(label)}:</b> {text(value)}</div>'
        for label, value in found
    )


def item(found: Item) -> str:
    badge = f'<span style="background:#ffe9c7;color:#7a4800;border-radius:5px;padding:1px 6px;font-size:12px">{text(found.badge)}</span> '
    parts = [f'<div style="font-size:15px;font-weight:600">{badge if found.badge else ""}{text(found.title)}</div>']
    if found.text:
        parts.append(f'<div style="font-size:14px;line-height:1.5;color:{SOFT}">{text(found.text)}</div>')
    parts.append(rows(found.rows))
    if found.log:
        parts.append(
            f'<div style="{MONO};font-size:12px;line-height:1.5;background:#f4f4f8;border-radius:8px;'
            f'padding:9px 11px;margin-top:7px;word-break:break-word">{text(found.log)}</div>'
        )
    return f'<div style="border-left:3px solid {COLORS[found.tone]};padding:1px 0 1px 13px;margin:0 0 16px">{"".join(parts)}</div>'


def block(found: Block) -> str:
    heading = f'<div style="font-size:14px;font-weight:700;color:{COLORS[found.tone]};margin:18px 0 10px">{text(found.heading)}</div>'
    words = f'<div style="font-size:15px;line-height:1.5;margin:0 0 14px">{text(found.text)}</div>'
    return "".join(
        (
            heading if found.heading else "",
            words if found.text else "",
            stats(found.stats),
            rows(found.rows),
            *(item(i) for i in found.items),
        )
    )


def page(message: Message) -> str:
    """The whole email. A message without blocks, from a plug-in say, shows its plain text."""
    color = COLORS[message.tone]
    kind = f'<div style="font-size:13px;font-weight:600;color:{color};margin:0 0 4px">{text(message.kind)}</div>'
    blocks = message.blocks or (Block(text=message.body),)
    return PAGE.format(
        subject=text(message.subject),
        preview=text(" ".join(message.body.split())[:PREVIEW]),
        font=FONT,
        ink=INK,
        soft=SOFT,
        color=color,
        logo=LOGO_ID,
        app=text(message.app),
        kind=kind if message.kind else "",
        title=text(message.title or message.subject),
        blocks="".join(block(b) for b in blocks),
    )

"""Takes private data out of log lines, and turns a line into the pattern it is an example of.

What goes: email and IP addresses, phone-length numbers, Telegram names and links, keys, tokens
and passwords, link queries, and the values a database error quotes. It works on known shapes,
so it CANNOT catch everything: a name printed as plain text looks like any other word. Add a
`[[clean]]` rule in miharu.toml for what your own app prints or, better, do not print it.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable

from miharu.schemas import LogLine, Replace

BAD = ("WARNING", "ERROR", "CRITICAL")
MAX_LINE = 4000  # characters; what a longer line says is in its start
JOIN = " | "  # between the lines of one message that had several

_IP = re.compile(r"(?<![\w.:])\[?((?:\d{1,3}\.){3}\d{1,3}|[0-9A-Fa-f]*:[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*)\]?")

_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern), new)
    for pattern, new in (
        # what a database error quotes back
        (r"\[parameters: .*", "[parameters: <removed>]"),
        (r"(Key \([^)]*\))=\(.*?(?:\)(?= |$)|$)", r"\1=(<removed>)"),
        (r"Failing row contains .*", "Failing row contains <removed>"),
        # secrets
        (r"(\w+://)[^\s/@]+@", r"\1<login>@"),
        (r"(/bot)\d+:[\w-]+", r"\1<secret>"),
        (r"(?i)\b(bearer|basic) [\w.~+/=-]{8,}", r"\1 <secret>"),
        (r"(?i)((?:password|passwd|secret|token|api_?key|authorization)(?:_?access)?(?:_?key)?[\"']?\s*[=:]\s*)(?:\"[^\"]*\"|'[^']*'|(?![<\"'])[^\s\"',)]+)", r"\1<secret>"),
        (r"\?[\w.%-]+=[^\s\"']*", "?<query>"),
        # people
        (r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+", "<email>"),
        (r"(?i)\bt\.me/[^\s\"')]+", "t.me/<name>"),
        (r"(?<![\w.<])@[A-Za-z]\w{3,}", "@<name>"),
        # long mixed runs of letters and digits: keys, tokens, ids
        (r"(?<![\w-])(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{24,}(?:\.[\w-]{10,})*", "<secret>"),
        (r"(?<![\w.])\+?\d{10,}(?![\w.])", "<number>"),
    )
)

_NAMES = "DEBUG|INFO|NOTICE|WARNING|WARN|ERROR|CRITICAL|FATAL"
_SAME = {"WARN": "WARNING", "FATAL": "CRITICAL", "NOTICE": "INFO"}
# near the start, as "[ERROR] x", "ERROR: x", "2026-12-25 06:00:01 - app - ERROR - x"
_LEVEL = re.compile(rf"^.{{0,80}}?(?<![\w-])\[?({_NAMES})(?![\w-])\]?[\s:|-]*")
# or as a field: level=error, "level": "error"
_FIELD = re.compile(rf"(?i)\b(?:level|severity)[\"']?\s*[=:]\s*[\"']?({_NAMES})\b")
_EXCEPTION = re.compile(r"^(?:[A-Za-z_]\w*\.)*[A-Z]\w*(?:Error|Exception|Interrupt|Timeout|Unavailable)(?::|$)")
_NUMBER = re.compile(r"[-+]?\d+(?:[.,:]\d+)*")


def _hide_ip(found: re.Match[str]) -> str:
    try:
        ipaddress.ip_address(found.group(1))
    except ValueError:
        return found.group(0)  # a time or a version, not an address
    return "<ip>"


def one_line(message: str) -> str:
    """Control characters and line breaks out, and a very long message cut at a space (never in
    the middle of a word, which could leave half a secret that no rule knows)."""
    line = JOIN.join(part for part in message.splitlines() if part.strip())
    line = "".join(c if c.isprintable() else " " for c in line)
    if len(line) <= MAX_LINE:
        return line
    return line[: line.rfind(" ", 0, MAX_LINE) + 1] + "(cut)"


def level(line: str) -> str | None:
    """INFO, WARNING, ERROR... from the start of the line; ERROR for the line that ends a
    traceback; None for anything else (the middle of a traceback, a plain print)."""
    if found := _LEVEL.match(line) or _FIELD.search(line):
        name = found.group(1).upper()
        return _SAME.get(name, name)
    return "ERROR" if _EXCEPTION.match(line.rsplit(JOIN, 1)[-1]) else None


class Cleaner:
    """The built-in rules plus those in miharu.toml, which run first."""

    def __init__(self, clean: Iterable[Replace] = (), alike: Iterable[Replace] = ()) -> None:
        self.own = [(re.compile(r.pattern), r.replace) for r in clean]
        self.alike = [(re.compile(r.pattern), r.replace) for r in alike]

    def clean(self, message: str) -> str:
        """One line with everything private replaced by a <placeholder>."""
        line = one_line(message)
        for pattern, new in (*self.own, *_RULES):
            line = pattern.sub(new, line)
        return _IP.sub(_hide_ip, line)

    def pattern(self, cleaned: str) -> str:
        """What stays the same between two lines that say the same thing about different items."""
        line = _LEVEL.sub("", cleaned, count=1)
        for pattern, new in self.alike:
            line = pattern.sub(new, line)
        return " ".join(_NUMBER.sub("N", line).split())[:200]

    def issue(self, cleaned: LogLine) -> tuple[str, str] | None:
        """The level and the kind of a warning or error, None for any other line. The kind is
        the same text everywhere, so that a problem seen now can be found in the saved days."""
        name = level(cleaned.message)
        if name not in BAD:
            return None
        return name, f"{cleaned.service}: {self.pattern(cleaned.message)}"

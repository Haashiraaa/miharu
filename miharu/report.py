"""The daily summary, as text and as blocks: the day beside the two before it, new kinds of problem first."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from miharu.logger import report_error
from miharu.schemas import Block, Item, Message, Stat, Summary, Tone
from miharu.sections.base import Section

PAST = ("the day before", "two days before")


def total(summary: Summary, *levels: str) -> int:
    return sum(i["count"] for i in summary["issues"].values() if i["level"] in levels)


def across(days: list[Summary | None], *levels: str) -> str:
    """'12 (the day before 3, two days before 0)'; days with nothing saved are left out."""
    today, *before = (total(day, *levels) if day else None for day in days)
    past = [f"{name} {n}" for name, n in zip(PAST, before, strict=False) if n is not None]
    return f"{today}" + (f" ({', '.join(past)})" if past else "")


Issue = tuple[str, dict[str, Any], bool]  # its kind, what is known of it, whether it is new


def ranked_issues(today: Summary, earlier: list[Summary]) -> list[Issue]:
    seen = {key for day in earlier for key in day["issues"]}

    def rank(item: tuple[str, dict[str, Any]]) -> tuple[bool, bool, int]:
        key, issue = item
        return key in seen, issue["level"] == "WARNING", -issue["count"]

    ranked = sorted(today["issues"].items(), key=rank)
    return [(key, issue, bool(earlier) and key not in seen) for key, issue in ranked]


def issue_lines(ranked: list[Issue], shown: int) -> list[str]:
    lines = []
    for key, issue, is_new in ranked[:shown]:
        new = "NEW " if is_new else ""
        lines.append(f"- {new}{issue['level'].lower()} x{issue['count']} {key[:160]}")
    if len(ranked) > shown:
        lines.append(f"- and {len(ranked) - shown} more kinds in summary.json")
    return lines


def service_lines(today: Summary) -> list[str]:
    return [
        f"{words}: " + ", ".join(f"{service} {n}" for service, n in today[name].items())
        for name, words in (("starts", "Service starts"), ("crashes", "Crash messages"))
        if today[name]
    ]


def section_lines(section: Section, today: Summary, before: list[Summary | None]) -> list[str]:
    data = today["sections"].get(section.name)
    if data is None:
        return [f"{section.name}: could not be read"]
    past = [day.get("sections", {}).get(section.name) if day else None for day in before]
    try:
        return section.render(data, past)
    except Exception as exc:
        report_error(f"section {section.name} failed", exc, context=f"digest: {section.name}")
        return [f"{section.name}: could not be shown"]


# ---------- the same as blocks ----------


def stat(label: str, tone: Tone, days: list[Summary | None], *levels: str) -> Stat:
    now, before = (total(day, *levels) if day else None for day in (days + [None])[:2])
    return Stat(str(now), label, f"{before} the day before" if before is not None else "", tone if now else "good")


def row(line: str) -> tuple[str, str]:
    """A line such as "Web requests: 1204, failed (5xx): 3" as a label and its value."""
    label, colon, value = line.partition(": ")
    return (label, value) if colon else ("Note", line)


def issue_items(ranked: list[Issue], shown: int) -> tuple[Item, ...]:
    items = []
    for key, issue, is_new in ranked[:shown]:
        service, _, kind = key.partition(": ")
        tone: Tone = "warn" if issue["level"] == "WARNING" else "bad"
        often = f"{issue['level'].capitalize()}, x{issue['count']}"
        items.append(Item(service, often, log=kind[:160], badge="NEW" if is_new else "", tone=tone))
    if len(ranked) > shown:
        items.append(Item(f"and {len(ranked) - shown} more kinds in summary.json"))
    return tuple(items)


def section_blocks(lines: list[str]) -> list[Block]:
    """What the sections say. Their lines that start with "- " belong to the line before."""
    blocks: list[Block] = []
    for line in lines:
        if line.startswith("- ") and blocks:
            last = blocks[-1]
            blocks[-1] = replace(last, items=(*last.items, Item(line.removeprefix("- "))))
        else:
            blocks.append(Block(rows=(row(line),)))
    return blocks


# ---------- both ----------


def render(today: Summary, earlier: list[Summary | None], sections: list[Section], shown: int) -> Message:
    """The message that is sent. `earlier` starts with the day before and goes back."""
    day = date.fromisoformat(today["day"])
    subject, title, kind = f"Daily summary, {day:%d %b %Y} (UTC)", f"{day:%d %B %Y}", "Daily summary"
    if not today["lines"]:
        nothing = (
            "No log lines at all. Either nothing ran, or miharu may not read the journal "
            "(its user needs the systemd-journal group)."
        )
        return Message(subject, nothing, kind=kind, title=title, tone="bad")
    days = [today, *earlier[:2]]
    lines = [f"Errors: {across(days, 'ERROR', 'CRITICAL')}", f"Warnings: {across(days, 'WARNING')}"]
    stats = (stat("Errors", "bad", days, "ERROR", "CRITICAL"), stat("Warnings", "warn", days, "WARNING"))
    told = service_lines(today)
    for section in sections:
        told += section_lines(section, today, earlier)
    blocks = [Block(stats=stats), *section_blocks(told)]
    heading = "Most important kinds of error and warning"
    if ranked := ranked_issues(today, [day for day in earlier if day]):
        blocks.append(Block(heading, items=issue_items(ranked, shown)))
    lines += [*told, *(["", f"{heading}:", *issue_lines(ranked, shown)] if ranked else [])]
    return Message(subject, "\n".join(lines), kind=kind, title=title, blocks=tuple(blocks))

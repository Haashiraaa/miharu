"""The daily summary as text: the day beside the two before it, new kinds of problem first."""

from __future__ import annotations

from typing import Any

from miharu.logger import report_error
from miharu.schemas import Summary
from miharu.sections.base import Section

PAST = ("the day before", "two days before")


def total(summary: Summary, *levels: str) -> int:
    return sum(i["count"] for i in summary["issues"].values() if i["level"] in levels)


def across(days: list[Summary | None], *levels: str) -> str:
    """'12 (the day before 3, two days before 0)'; days with nothing saved are left out."""
    today, *before = (total(day, *levels) if day else None for day in days)
    past = [f"{name} {n}" for name, n in zip(PAST, before, strict=False) if n is not None]
    return f"{today}" + (f" ({', '.join(past)})" if past else "")


def issue_lines(today: Summary, earlier: list[Summary], shown: int) -> list[str]:
    seen = {key for day in earlier for key in day["issues"]}

    def rank(item: tuple[str, dict[str, Any]]) -> tuple[bool, bool, int]:
        key, issue = item
        return key in seen, issue["level"] == "WARNING", -issue["count"]

    ranked = sorted(today["issues"].items(), key=rank)
    lines = []
    for key, issue in ranked[:shown]:
        new = "NEW " if earlier and key not in seen else ""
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


def render(today: Summary, earlier: list[Summary | None], sections: list[Section], shown: int) -> str:
    """The text that is sent. `earlier` starts with the day before and goes back."""
    if not today["lines"]:
        return (
            "No log lines at all. Either nothing ran, or miharu may not read the journal "
            "(its user needs the systemd-journal group)."
        )
    days = [today, *earlier[:2]]
    lines = [f"Errors: {across(days, 'ERROR', 'CRITICAL')}", f"Warnings: {across(days, 'WARNING')}"]
    lines += service_lines(today)
    for section in sections:
        lines += section_lines(section, today, earlier[:2])
    if issues := issue_lines(today, [day for day in earlier if day], shown):
        lines += ["", "Most important kinds of error and warning:", *issues]
    return "\n".join(lines)

"""What Claude may ask. Every question only reads, and there are no others."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

from pydantic import Field

from miharu.analysis import LINK
from miharu.files import load_json
from miharu.live import Logs, services_text, summary_text
from miharu.schemas import Config, ReadLog, SearchLog

OnDay = Annotated[date, Field(description="YYYY-MM-DD, in UTC. Today is allowed.")]
OfService = Annotated[str, Field(description="A service's name, such as shop-api. Empty: all of them.")]
Clock = Annotated[str, Field(description="HH:MM, in UTC", pattern=r"^\d\d:\d\d$")]


class Questions:
    """Each public method is a tool. Its docstring is what Claude is told about it."""

    def __init__(self, config: Config, root: Path) -> None:
        # asking Docker takes the rights of root, and this program is open to the internet
        self.blind = bool(config.containers)
        self.config = config.model_copy(update={"containers": []})
        self.logs = Logs(self.config, root)

    def told(self, found: str, day: date | None = None) -> str:
        """The answer, with what it can't hold said aloud: an empty log must not look like peace."""
        if not self.blind or (day and self.logs.is_saved(day)):
            return found
        return f"{found}\n(Docker containers are not in this: the connector sees them only in the days that are saved)"

    def services(self) -> str:
        """Which of the app's services run right now, since when, and how often systemd had to
        restart them. Start here when something seems to be down."""
        return self.told(services_text(self.config))

    def days(self) -> str:
        """The days that can be read, each with its number of errors and warnings. Use it to see
        when a problem began. Today is never in the list, but can be read too."""
        rows = []
        for folder in sorted(self.logs.root.glob("????-??-??/summary.json"), reverse=True):
            issues = (load_json(folder) or {}).get("issues", {}).values()
            bad = sum(i["count"] for i in issues if i["level"] != "WARNING")
            warnings = sum(i["count"] for i in issues if i["level"] == "WARNING")
            rows.append(f"{folder.parent.name}: errors {bad}, warnings {warnings}")
        return "\n".join([f"today is {datetime.now(UTC):%Y-%m-%d} (UTC)", *(rows or ["no day is saved yet"])])

    def summary(self, day: OnDay) -> str:
        """The kinds of error and warning of one day, how often each came, and between which times
        (UTC). For today it is the day so far. N stands for any number."""
        return self.told(summary_text(day, self.logs.summary(day)), day)

    def search_log(self, day: OnDay, text: str, service: OfService = "") -> str:
        """Find the lines of one day's log that hold every one of the given words, in any order and
        case. At most 200 lines, the earliest first."""
        return self.told(self.logs.search_log(SearchLog(day=day, text=text, service=service)), day)

    def read_log(self, day: OnDay, start: Clock, end: Clock, service: OfService = "") -> str:
        """Read one day's log between two times, both included. Use it to see what happened just
        before a problem. At most 200 lines: ask for a few minutes at a time."""
        return self.told(self.logs.read_log(ReadLog(day=day, start=start, end=end, service=service)), day)


def without_links(answer: str) -> str:
    """Someone outside can make an app log a line, and a link in it could be a trap."""
    return LINK.sub("<link>", answer)

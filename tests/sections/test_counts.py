from __future__ import annotations

from datetime import UTC, date, datetime

from miharu.schemas import LogLine
from miharu.sections.counts import Counts

AT = datetime(2026, 12, 24, 9, tzinfo=UTC)
LINES = {"Skipped": r"order \S+ skipped: (\w+)", "Refused": "login refused"}


def _counts(*messages: str) -> tuple[Counts, dict[str, int]]:
    section = Counts({"lines": LINES})
    for message in messages:
        section.see(LogLine(AT, "shop-api", message))
    return section, section.data(date(2026, 12, 24))


def test_lines_are_counted_and_a_group_keeps_the_reasons_apart() -> None:
    section, data = _counts("order 1 skipped: stock", "order 2 skipped: stock", "order 3 skipped: price", "x")
    assert data == {"Skipped: stock": 2, "Skipped: price": 1}
    assert section.render(data, []) == ["Counted: Skipped: stock 2, Skipped: price 1"]
    assert section.render({}, []) == ["Counted: none"]


def test_far_more_than_usual_is_a_jump() -> None:
    section, data = _counts(*["order 1 skipped: stock"] * 9, *["login refused"] * 6)
    before = [{"Skipped: stock": 3, "Refused": 5}, None, {"Skipped: stock": 1, "Refused": 5}, {"Refused": 5}]
    assert section.render(data, before)[1:] == ["- JUMP Skipped: stock: 9, usually about 1.3 a day"]


def test_no_jump_from_a_few_lines_or_too_few_days() -> None:
    section, data = _counts(*["login refused"] * 4)
    assert len(section.render(data, [{}, {}, {}])) == 1
    section, data = _counts(*["login refused"] * 9)
    assert len(section.render(data, [{}, {}, None])) == 1
    assert len(section.render(data, [{}, {}, {}])) == 2

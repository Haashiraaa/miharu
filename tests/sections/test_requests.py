from __future__ import annotations

from datetime import UTC, date, datetime

from miharu.schemas import LogLine
from miharu.sections.requests import Requests

AT = datetime(2026, 12, 24, 9, tzinfo=UTC)


def test_requests_are_counted_by_kind_of_answer() -> None:
    section = Requests()
    for message in (
        'INFO:     <ip>:1 - "GET /api/me HTTP/1.1" 200 OK',
        '<ip> - - [24/Dec/2026:09:00:00 +0000] "POST /pay HTTP/2.0" 502 157',
        "[INFO] nothing to do with it",
    ):
        section.see(LogLine(AT, "shop-api", message))
    data = section.data(date(2026, 12, 24))
    assert data == {"2xx": 1, "5xx": 1}
    assert section.render(data, [None, None]) == ["Web requests: 2, failed (5xx): 1"]
    assert Requests().render({}, []) == []

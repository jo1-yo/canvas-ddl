import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from canvas_ddl import extra

NY = ZoneInfo("America/New_York")


def test_timed_and_all_day_lines():
    items = extra.parse(
        "# comment\n\n"
        "2026-12-21 15:30 | Discrete Math | Final Exam — Havemeyer 309 | https://x.test/d\n"
        "2026-11-06 | Discrete Math | HW 6\n",
        NY,
    )
    final, hw = items
    assert final.due == dt.datetime(2026, 12, 21, 15, 30, tzinfo=NY)
    assert not final.all_day and final.url == "https://x.test/d"
    assert final.course == "Discrete Math" and final.is_assignment
    assert hw.all_day and hw.due.hour == 23 and hw.url is None


@pytest.mark.parametrize(
    "line",
    ["2026-12-21 | only two fields", "12/21 | Math | Final", "2026-02-30 | Math | Final", "2026-12-21 25:00 | Math | Final"],
)
def test_bad_lines_name_the_line(line):
    with pytest.raises(extra.ExtraError, match="line 1"):
        extra.parse(line, NY)


def test_missing_file_is_empty(tmp_path):
    assert extra.load(tmp_path / "nope.txt", NY) == []


def test_the_shipped_file_parses():
    from pathlib import Path

    assert extra.load(Path(__file__).parent.parent / extra.DEFAULT_PATH, NY)

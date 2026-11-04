"""Deadlines that are not on Canvas, read from a plain text file.

Some courses keep their exam dates on a course website or in a syllabus PDF
rather than on Canvas, so the feed never sees them. List those by hand in
`extra_deadlines.txt`, one per line:

    2026-12-21 15:30 | Discrete Math | Final Exam — Havemeyer 309
    2026-11-06       | Discrete Math | HW 6

    date [time] | course | title [| link]

The time is 24-hour local time and may be left out, which means "by the end
of that day". Blank lines and lines starting with # are ignored. They go
through the same sections as Canvas entries, so a title containing "final" or
"midterm" lands under Exams.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from .ics import Deadline

DEFAULT_PATH = "extra_deadlines.txt"

_WHEN = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})(?:\s+(?P<time>\d{1,2}:\d{2}))?$")


class ExtraError(ValueError):
    """A line in the file could not be read. Carries the line number."""


def load(path: str | Path, tz: ZoneInfo) -> list[Deadline]:
    """Read the file at `path`. A missing file means no extra deadlines."""
    path = Path(path)
    if not path.is_file():
        return []
    return parse(path.read_text(encoding="utf-8"), tz)


def parse(text: str, tz: ZoneInfo) -> list[Deadline]:
    deadlines: list[Deadline] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = [field.strip() for field in line.split("|")]
        if len(fields) not in (3, 4) or not fields[2]:
            raise ExtraError(f"line {number}: expected 'date [time] | course | title [| link]'")

        when = _WHEN.match(fields[0])
        if not when:
            raise ExtraError(f"line {number}: {fields[0]!r} is not 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM'")
        try:
            day = dt.date.fromisoformat(when.group("date"))
            if when.group("time"):
                hour, minute = (int(part) for part in when.group("time").split(":"))
                due = dt.datetime.combine(day, dt.time(hour, minute), tzinfo=tz)
                all_day = False
            else:
                due = dt.datetime.combine(day, dt.time(23, 59), tzinfo=tz)
                all_day = True
        except ValueError:
            raise ExtraError(f"line {number}: {fields[0]!r} is not a real date or time") from None

        deadlines.append(
            Deadline(
                title=fields[2],
                course=fields[1] or None,
                due=due,
                url=(fields[3] or None) if len(fields) == 4 else None,
                all_day=all_day,
            )
        )
    return deadlines

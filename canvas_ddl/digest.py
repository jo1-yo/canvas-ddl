"""Pick which deadlines to show and render them for a push notification.

Cadence changes what you send. A 7-day window pushed every morning is the
same seven items every morning, which is how a reminder becomes noise:

  daily   today + tomorrow in full, then a one-line tail for the rest of the week
  weekly  the next 7 days, grouped by day
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from .ics import Deadline

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKLY_WINDOW_DAYS = 7
COURSE_MAX_CHARS = 44

# Canvas course names arrive as registrar strings that are unreadable in a
# notification: "COGSUN3951_001_2026_3 - Computational Models of Decision-Making"
# or "Fall 2026 First Year Japanese I (Section 002)".
_COURSE_CODE = re.compile(r"^[A-Z]{2,8}[A-Z0-9]*[_\-][A-Z0-9_\-]+\s+-\s+", re.IGNORECASE)
_TERM_PREFIX = re.compile(r"^(spring|summer|fall|autumn|winter)\s+\d{4}\s+", re.IGNORECASE)
_SECTION_SUFFIX = re.compile(r"\s*\((section|sec)\.?\s*[\w-]+\)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class Digest:
    title: str
    body: str
    shown: list[Deadline]
    tail_count: int

    @property
    def is_empty(self) -> bool:
        return not self.shown and self.tail_count == 0


def select(
    deadlines: list[Deadline],
    now: dt.datetime,
    mode: str,
) -> tuple[list[Deadline], int]:
    """Return (items to show in full, count of further items this week)."""
    if mode not in {"daily", "weekly"}:
        raise ValueError(f"mode must be 'daily' or 'weekly', got {mode!r}")

    week_end = _end_of_day(now + dt.timedelta(days=WEEKLY_WINDOW_DAYS - 1))
    upcoming = [d for d in deadlines if now <= d.due <= week_end]

    if mode == "weekly":
        return upcoming, 0

    tomorrow_end = _end_of_day(now + dt.timedelta(days=1))
    shown = [d for d in upcoming if d.due <= tomorrow_end]
    return shown, len(upcoming) - len(shown)


def render(shown: list[Deadline], tail_count: int, now: dt.datetime, mode: str) -> Digest:
    """Build the notification title and body."""
    if not shown and tail_count == 0:
        window = "today or tomorrow" if mode == "daily" else "this week"
        return Digest(title=f"Nothing due {window}", body="You're clear.", shown=[], tail_count=0)

    if shown:
        scope = "today & tomorrow" if mode == "daily" else "this week"
        title = f"{len(shown)} due {scope}"
    else:
        title = f"{tail_count} more due this week"

    lines: list[str] = []
    current_day: dt.date | None = None
    for item in shown:
        day = item.due.date()
        if day != current_day:
            lines.append(_day_heading(day, now))
            current_day = day
        lines.append(f"  {_time_label(item)}  {_item_label(item)}")

    if tail_count:
        lines.append(f"\n+{tail_count} more later this week")

    return Digest(title=title, body="\n".join(lines), shown=shown, tail_count=tail_count)


def _end_of_day(moment: dt.datetime) -> dt.datetime:
    return moment.replace(hour=23, minute=59, second=59, microsecond=999999)


def _day_heading(day: dt.date, now: dt.datetime) -> str:
    weekday = WEEKDAYS[day.weekday()]
    delta = (day - now.date()).days
    if delta == 0:
        return f"Today {weekday}"
    if delta == 1:
        return f"Tomorrow {weekday}"
    return f"{day.month}/{day.day} {weekday}"


def _time_label(item: Deadline) -> str:
    return "all day" if item.all_day else item.due.strftime("%H:%M")


def _item_label(item: Deadline) -> str:
    if not item.course:
        return item.title
    return f"{item.title} ({shorten_course(item.course)})"


def shorten_course(course: str) -> str:
    """Trim a registrar course name down to something readable in a notification."""
    name = _COURSE_CODE.sub("", course.strip())
    name = _TERM_PREFIX.sub("", name)
    name = _SECTION_SUFFIX.sub("", name).strip()
    if not name:
        name = course.strip()
    if len(name) > COURSE_MAX_CHARS:
        name = name[: COURSE_MAX_CHARS - 1].rstrip() + "…"
    return name

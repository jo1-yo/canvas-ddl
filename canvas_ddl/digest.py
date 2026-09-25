"""Pick which deadlines to show and render them.

Cadence changes what you send. A 7-day window pushed every morning is the
same seven items every morning, which is how a reminder becomes noise:

  daily   today and tomorrow, then a one-line tail for the rest of the week
  weekly  the next 7 days, grouped by day

Two renderings, because the destinations are different. `markdown` is for a
GitHub issue, where the title links to the assignment in Canvas and the mail
client renders headings. `text` is for a push notification, which has no
formatting and very little room.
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
_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>])")


@dataclass(frozen=True)
class Digest:
    title: str
    shown: list[Deadline]
    tail_count: int
    now: dt.datetime
    mode: str

    @property
    def is_empty(self) -> bool:
        return not self.shown and self.tail_count == 0

    @property
    def text(self) -> str:
        """Plain text, for a push notification."""
        if not self.shown:
            return _empty_line(self.tail_count)

        lines: list[str] = []
        for day, items in _by_day(self.shown):
            lines.append(_day_heading(day, self.now))
            for item in items:
                lines.append(f"  {_time_label(item)}  {_item_text(item)}")
        if self.tail_count:
            lines.append(f"\n+{self.tail_count} more later this week")
        return "\n".join(lines)

    @property
    def markdown(self) -> str:
        """Rich text, for a GitHub issue and the email GitHub sends about it."""
        if not self.shown:
            return f"**{_empty_line(self.tail_count)}**"

        blocks: list[str] = []
        for day, items in _by_day(self.shown):
            rows = "\n".join(f"- {_item_markdown(item)}" for item in items)
            blocks.append(f"### {_day_heading(day, self.now)}\n\n{rows}")

        body = "\n\n".join(blocks)
        if self.tail_count:
            body += f"\n\n---\n\n{self.tail_count} more later this week."
        return body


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
    return Digest(
        title=_title(shown, tail_count, now, mode),
        shown=shown,
        tail_count=tail_count,
        now=now,
        mode=mode,
    )


def _title(shown: list[Deadline], tail_count: int, now: dt.datetime, mode: str) -> str:
    """The subject line. It has to work alone: often it is all you read."""
    if mode == "weekly":
        if not shown:
            return "Nothing due this week"
        return f"{len(shown)} due this week"

    today = sum(1 for d in shown if d.due.date() == now.date())
    tomorrow = len(shown) - today

    if today:
        head = f"{today} due today"
        return f"{head} · {tomorrow} tomorrow" if tomorrow else head
    if tomorrow:
        return f"Nothing due today · {tomorrow} tomorrow"
    if tail_count:
        return f"Nothing due today · {tail_count} later this week"
    return "Nothing due today"


def _empty_line(tail_count: int) -> str:
    if tail_count:
        return f"Nothing today or tomorrow. {tail_count} more later this week."
    return "You're clear."


def _by_day(items: list[Deadline]) -> list[tuple[dt.date, list[Deadline]]]:
    grouped: dict[dt.date, list[Deadline]] = {}
    for item in items:
        grouped.setdefault(item.due.date(), []).append(item)
    return sorted(grouped.items())


def _end_of_day(moment: dt.datetime) -> dt.datetime:
    return moment.replace(hour=23, minute=59, second=59, microsecond=999999)


def _day_heading(day: dt.date, now: dt.datetime) -> str:
    stamp = f"{WEEKDAYS[day.weekday()]} {day.month}/{day.day}"
    delta = (day - now.date()).days
    if delta == 0:
        return f"Today · {stamp}"
    if delta == 1:
        return f"Tomorrow · {stamp}"
    return stamp


def _time_label(item: Deadline) -> str:
    return "all day" if item.all_day else item.due.strftime("%H:%M")


def _item_text(item: Deadline) -> str:
    if not item.course:
        return item.title
    return f"{item.title} ({shorten_course(item.course)})"


def _item_markdown(item: Deadline) -> str:
    title = _escape(item.title)
    link = f"[{title}]({item.url})" if item.url else title
    row = f"**{_time_label(item)}** — {link}"
    if item.course:
        row += f" · {_escape(shorten_course(item.course))}"
    return row


def _escape(value: str) -> str:
    """Keep a title with brackets or asterisks from breaking the Markdown."""
    return _MD_SPECIAL.sub(r"\\\1", value)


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

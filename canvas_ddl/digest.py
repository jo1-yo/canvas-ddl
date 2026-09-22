"""Pick which deadlines to show and render them for a push notification.

Cadence changes what you send. A 7-day window mailed every morning is the
same seven items every morning, which is how a reminder becomes noise:

  daily   today + tomorrow in full, then a one-line tail for the rest of the week
  weekly  the next 7 days, grouped by day
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .ics import Deadline

WEEKDAYS_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
WEEKLY_WINDOW_DAYS = 7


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
        window = "今明两天" if mode == "daily" else "本周"
        return Digest(title=f"{window}没有 ddl 🎉", body="放心睡。", shown=[], tail_count=0)

    if shown:
        scope = "今明" if mode == "daily" else "本周"
        title = f"{scope} {len(shown)} 个 ddl"
    else:
        title = f"本周还有 {tail_count} 个 ddl"

    lines: list[str] = []
    current_day: dt.date | None = None
    for item in shown:
        day = item.due.date()
        if day != current_day:
            lines.append(_day_heading(day, now))
            current_day = day
        lines.append(f"  {_time_label(item)}  {_item_label(item)}")

    if tail_count:
        lines.append(f"\n本周晚些时候还有 {tail_count} 个")

    return Digest(title=title, body="\n".join(lines), shown=shown, tail_count=tail_count)


def _end_of_day(moment: dt.datetime) -> dt.datetime:
    return moment.replace(hour=23, minute=59, second=59, microsecond=999999)


def _day_heading(day: dt.date, now: dt.datetime) -> str:
    weekday = WEEKDAYS_ZH[day.weekday()]
    delta = (day - now.date()).days
    if delta == 0:
        return f"今天 {weekday}"
    if delta == 1:
        return f"明天 {weekday}"
    return f"{day.month}/{day.day} {weekday}"


def _time_label(item: Deadline) -> str:
    return "全天" if item.all_day else item.due.strftime("%H:%M")


def _item_label(item: Deadline) -> str:
    return f"{item.title}（{item.course}）" if item.course else item.title

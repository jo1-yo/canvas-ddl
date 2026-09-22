"""Fetch and parse a Canvas ICS calendar feed into deadlines.

The feed URL is a bearer secret: anyone holding it can read the calendar.
Nothing in this module may put it into a log, an exception message, or a
traceback — see `fetch`.
"""

from __future__ import annotations

import datetime as dt
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from icalendar import Calendar

FETCH_TIMEOUT_S = 20
MAX_FEED_BYTES = 5 * 1024 * 1024
USER_AGENT = "canvas-ddl/1.0 (+https://github.com/jo1-yo/canvas-ddl)"

# Canvas names assignments "Lab 7 [CS61A Fall 2026]" — course in trailing brackets.
_COURSE_RE = re.compile(r"^(?P<title>.*?)\s*\[(?P<course>[^\[\]]+)\]\s*$")


class FeedError(RuntimeError):
    """Feed could not be fetched or parsed. Never carries the feed URL."""


@dataclass(frozen=True)
class Deadline:
    title: str
    course: str | None
    due: dt.datetime  # timezone-aware, in the caller's timezone
    url: str | None
    all_day: bool

    def __str__(self) -> str:  # pragma: no cover - convenience only
        when = self.due.strftime("%Y-%m-%d") if self.all_day else self.due.strftime("%Y-%m-%d %H:%M")
        return f"{when}  {self.title}" + (f"  [{self.course}]" if self.course else "")


def fetch(url: str) -> bytes:
    """GET the feed. Raises FeedError with the URL stripped from the message."""
    if not url.startswith("https://"):
        raise FeedError("feed URL must start with https://")

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_S) as response:
            raw = response.read(MAX_FEED_BYTES + 1)
    except urllib.error.HTTPError as exc:
        # str(exc) is safe, but exc.url / exc.filename are not.
        raise FeedError(f"Canvas returned HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise FeedError(f"could not reach Canvas: {exc.reason}") from None
    except OSError as exc:
        raise FeedError(f"network error: {exc.strerror or 'unknown'}") from None

    if len(raw) > MAX_FEED_BYTES:
        raise FeedError("feed is larger than 5 MB — refusing to parse")
    if b"BEGIN:VCALENDAR" not in raw[:2048]:
        raise FeedError("response is not an iCalendar feed (is the link still valid?)")
    return raw


def parse(raw: bytes, tz: ZoneInfo) -> list[Deadline]:
    """Parse feed bytes into deadlines, with times converted to `tz`.

    Recurring events (anything with an RRULE) are dropped: on a Canvas feed
    those are the weekly class meetings, which are not deadlines and would
    otherwise flood every digest.
    """
    try:
        calendar = Calendar.from_ical(raw)
    except Exception as exc:  # icalendar raises bare ValueError subclasses
        raise FeedError(f"could not parse the feed: {exc}") from None

    deadlines: list[Deadline] = []
    for component in calendar.walk("VEVENT"):
        if component.get("RRULE") is not None:
            continue

        start = component.get("DTSTART")
        if start is None:
            continue
        due, all_day = _localize(start.dt, tz)
        if due is None:
            continue

        summary = str(component.get("SUMMARY") or "").strip()
        if not summary:
            continue
        title, course = _split_course(summary)

        url_value = component.get("URL")
        deadlines.append(
            Deadline(
                title=title,
                course=course,
                due=due,
                url=str(url_value) if url_value else None,
                all_day=all_day,
            )
        )

    deadlines.sort(key=lambda d: d.due)
    return deadlines


def _localize(value: object, tz: ZoneInfo) -> tuple[dt.datetime | None, bool]:
    """Convert a DTSTART value into an aware datetime in `tz`.

    An all-day entry has no time of day; Canvas means "that day", so it is
    pinned to 23:59 local rather than midnight, which would sort it before
    everything else due that same day.
    """
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=dt.timezone.utc)
        return value.astimezone(tz), False
    if isinstance(value, dt.date):
        end_of_day = dt.datetime.combine(value, dt.time(23, 59), tzinfo=tz)
        return end_of_day, True
    return None, False


def _split_course(summary: str) -> tuple[str, str | None]:
    match = _COURSE_RE.match(summary)
    if not match:
        return summary, None
    title = match.group("title").strip()
    course = match.group("course").strip()
    if not title:  # summary was only "[Course]" — keep it whole
        return summary, None
    return title, course

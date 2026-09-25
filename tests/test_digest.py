import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from canvas_ddl.digest import render, select
from canvas_ddl.ics import parse

FIXTURE = Path(__file__).parent / "fixtures" / "canvas_sample.ics"
LA = ZoneInfo("America/Los_Angeles")

# Monday 2026-09-21, 08:00 local. Lab 7 is due 23:59 the same evening.
NOW = dt.datetime(2026, 9, 21, 8, 0, tzinfo=LA)


@pytest.fixture
def deadlines():
    return parse(FIXTURE.read_bytes(), LA)


def test_weekly_shows_the_whole_week(deadlines):
    shown, tail = select(deadlines, NOW, "weekly")
    titles = [d.title for d in shown]
    assert titles == [
        "Lab 7: Scheme Interpreter",
        "Problem Set 4",
        "Reading Response 3",
        "Office Hours",
        "Essay Draft",
    ]
    assert tail == 0


def test_daily_shows_only_today_and_tomorrow(deadlines):
    shown, tail = select(deadlines, NOW, "daily")
    assert [d.title for d in shown] == ["Lab 7: Scheme Interpreter", "Problem Set 4"]
    # Reading Response, Office Hours and Essay Draft are later this week.
    assert tail == 3


def test_past_deadlines_are_excluded(deadlines):
    shown, _ = select(deadlines, NOW, "weekly")
    assert all("Lab 6" not in d.title for d in shown)


def test_empty_state_is_still_sent(deadlines):
    """Silence is indistinguishable from breakage, so send something."""
    far_future = dt.datetime(2027, 1, 1, 8, 0, tzinfo=LA)
    shown, tail = select(deadlines, far_future, "weekly")
    digest = render(shown, tail, far_future, "weekly")
    assert digest.is_empty
    assert "Nothing due" in digest.title
    assert digest.text


def test_daily_body_uses_relative_day_headings(deadlines):
    shown, tail = select(deadlines, NOW, "daily")
    digest = render(shown, tail, NOW, "daily")
    assert "Today · Mon 9/21" in digest.text
    assert "Tomorrow · Tue 9/22" in digest.text
    assert "23:59  Lab 7: Scheme Interpreter (CS61A Fall 2026)" in digest.text


def test_daily_tail_line_mentions_the_rest_of_the_week(deadlines):
    shown, tail = select(deadlines, NOW, "daily")
    digest = render(shown, tail, NOW, "daily")
    assert "+3 more later this week" in digest.text


def test_weekly_title_counts_shown_items(deadlines):
    shown, tail = select(deadlines, NOW, "weekly")
    digest = render(shown, tail, NOW, "weekly")
    assert digest.title == "5 due this week"


def test_all_day_items_render_without_a_clock_time(deadlines):
    shown, tail = select(deadlines, NOW, "weekly")
    digest = render(shown, tail, NOW, "weekly")
    assert "all day  Reading Response 3 (HIST 7B)" in digest.text


def test_invalid_mode_is_rejected(deadlines):
    with pytest.raises(ValueError):
        select(deadlines, NOW, "hourly")


# Course names below are the real shapes seen in a live Canvas feed.

@pytest.mark.parametrize(
    "raw, expected",
    [
        (
            "COGSUN3951_001_2026_3 - Computational Models of Decision-Making",
            "Computational Models of Decision-Making",
        ),
        ("COMSW4170_001_2026_3 - USER INTERFACE DESIGN", "USER INTERFACE DESIGN"),
        ("COMSW3134_002_2026_3 - DATA STRUCTURES IN JAVA", "DATA STRUCTURES IN JAVA"),
        (
            "COMSW1004_001_2026_3 - INTRO-COMPUT SCI/PROG IN JAVA",
            "INTRO-COMPUT SCI/PROG IN JAVA",
        ),
        ("Fall 2026 First Year Japanese I (Section 002)", "First Year Japanese I"),
        ("CS61A Fall 2026", "CS61A Fall 2026"),
    ],
)
def test_course_names_are_shortened(raw, expected):
    from canvas_ddl.digest import shorten_course

    assert shorten_course(raw) == expected


def test_a_very_long_course_name_is_truncated():
    from canvas_ddl.digest import COURSE_MAX_CHARS, shorten_course

    out = shorten_course("Introduction to " + "Extremely Long Subject " * 5)
    assert len(out) <= COURSE_MAX_CHARS
    assert out.endswith("…")


def test_shortening_never_returns_empty():
    from canvas_ddl.digest import shorten_course

    assert shorten_course("Fall 2026 ") == "Fall 2026"


def test_a_transient_network_failure_is_retried(monkeypatch):
    """A weekly digest that gives up on one blip loses a whole week."""
    import urllib.error

    from canvas_ddl import ics

    attempts = {"n": 0}

    class _Response:
        def read(self, _n):
            return (Path(__file__).parent / "fixtures" / "canvas_sample.ics").read_bytes()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def flaky(request, timeout):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise urllib.error.URLError("temporary failure")
        return _Response()

    monkeypatch.setattr(ics.urllib.request, "urlopen", flaky)
    monkeypatch.setattr(ics.time, "sleep", lambda _s: None)

    raw = ics.fetch("https://example.instructure.com/feeds/calendars/user_x.ics")
    assert attempts["n"] == 3
    assert b"BEGIN:VCALENDAR" in raw


def test_a_permanent_http_error_is_not_retried(monkeypatch):
    import urllib.error

    from canvas_ddl import ics

    attempts = {"n": 0}

    def gone(request, timeout):
        attempts["n"] += 1
        raise urllib.error.HTTPError("https://redacted", 404, "Not Found", {}, None)

    monkeypatch.setattr(ics.urllib.request, "urlopen", gone)
    monkeypatch.setattr(ics.time, "sleep", lambda _s: None)

    with pytest.raises(ics.FeedError) as caught:
        ics.fetch("https://example.instructure.com/feeds/calendars/user_x.ics")
    assert attempts["n"] == 1
    assert "404" in str(caught.value)
    assert "user_x" not in str(caught.value)


# Instructors often file class sessions as Canvas assignments, so no machine
# signal separates them from real work. The ignore list is how the user says so.

def _fake(title):
    from canvas_ddl.ics import Deadline

    return Deadline(title=title, course=None, due=NOW, url=None, all_day=False)


def test_ignore_list_drops_matching_titles():
    from canvas_ddl.__main__ import apply_ignore_list

    items = [
        _fake("Lesson 3 Day 1: hiragana"),
        _fake("Programming Assignment 2"),
        _fake("Lesson 4 Day 2: verbs"),
    ]
    kept, dropped = apply_ignore_list(items, r"^Lesson \d+ Day")
    assert [d.title for d in kept] == ["Programming Assignment 2"]
    assert dropped == 2


def test_ignore_list_accepts_several_patterns():
    from canvas_ddl.__main__ import apply_ignore_list

    items = [_fake("Lesson 1"), _fake("Office Hours"), _fake("Homework 1")]
    kept, dropped = apply_ignore_list(items, "^Lesson\noffice hours")
    assert [d.title for d in kept] == ["Homework 1"]
    assert dropped == 2


def test_empty_ignore_list_keeps_everything():
    from canvas_ddl.__main__ import apply_ignore_list

    items = [_fake("Homework 1")]
    assert apply_ignore_list(items, "   \n  ") == (items, 0)


def test_a_bad_pattern_is_skipped_not_fatal(capsys):
    """Losing one filter beats losing the whole digest."""
    from canvas_ddl.__main__ import apply_ignore_list

    items = [_fake("Lesson 1"), _fake("Homework 1")]
    kept, dropped = apply_ignore_list(items, "[unclosed\n^Lesson")
    assert [d.title for d in kept] == ["Homework 1"]
    assert dropped == 1
    assert "bad IGNORE_TITLES pattern" in capsys.readouterr().err


# The subject line has to work alone: it is often all that gets read.

def test_daily_title_separates_today_from_tomorrow(deadlines):
    shown, tail = select(deadlines, NOW, "daily")
    assert render(shown, tail, NOW, "daily").title == "1 due today · 1 tomorrow"


def test_daily_title_when_today_is_clear():
    from canvas_ddl.ics import Deadline

    tomorrow = NOW + dt.timedelta(days=1)
    items = [Deadline("PS4", None, tomorrow, None, False)]
    assert render(items, 0, NOW, "daily").title == "Nothing due today · 1 tomorrow"


def test_daily_title_when_the_week_is_clear():
    assert render([], 0, NOW, "daily").title == "Nothing due today"
    assert render([], 3, NOW, "daily").title == "Nothing due today · 3 later this week"


def test_markdown_links_the_title_to_canvas(deadlines):
    shown, tail = select(deadlines, NOW, "weekly")
    md = render(shown, tail, NOW, "weekly").markdown
    assert "[Lab 7: Scheme Interpreter](https://example.instructure.com/courses/1/assignments/11111)" in md
    assert "**23:59**" in md
    assert "### Today · Mon 9/21" in md
    assert "```" not in md  # a code fence is what made the old email ugly


def test_markdown_keeps_an_item_without_a_link_readable():
    from canvas_ddl.ics import Deadline

    items = [Deadline("Office Hours", None, NOW + dt.timedelta(hours=2), None, False)]
    md = render(items, 0, NOW, "daily").markdown
    assert "Office Hours" in md
    assert "](" not in md


def test_markdown_escapes_characters_that_would_break_formatting():
    from canvas_ddl.ics import Deadline

    items = [Deadline("Read *chapter* [2]", "CS", NOW + dt.timedelta(hours=2), None, False)]
    md = render(items, 0, NOW, "daily").markdown
    assert r"Read \*chapter\* \[2\]" in md


def test_empty_digest_says_so_in_both_renderings():
    empty = render([], 0, NOW, "daily")
    assert "You're clear." in empty.text
    assert "You're clear." in empty.markdown

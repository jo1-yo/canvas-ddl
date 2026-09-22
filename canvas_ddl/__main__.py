"""Entry point: fetch the Canvas feed, build a digest, push it to Bark.

    python -m canvas_ddl --mode weekly
    python -m canvas_ddl --mode daily --dry-run

Configuration comes from the environment:

    CANVAS_ICS_URL   required   the secret .ics link from Canvas
    BARK_KEY         required   unless --dry-run
    TIMEZONE         optional   IANA name, default America/Los_Angeles
    MODE             optional   daily | weekly, default weekly
    BARK_SERVER      optional   default https://api.day.app
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import bark
from .digest import render, select
from .ics import FeedError, fetch, parse

DEFAULT_TIMEZONE = "America/Los_Angeles"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="canvas_ddl", description=__doc__)
    parser.add_argument("--mode", choices=("daily", "weekly"), default=os.environ.get("MODE", "weekly"))
    parser.add_argument("--dry-run", action="store_true", help="print the digest instead of pushing")
    args = parser.parse_args(argv)

    feed_url = os.environ.get("CANVAS_ICS_URL", "").strip()
    if not feed_url:
        print("CANVAS_ICS_URL is not set.", file=sys.stderr)
        return 2

    tz_name = os.environ.get("TIMEZONE", DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        print(f"TIMEZONE {tz_name!r} is not a valid IANA timezone.", file=sys.stderr)
        return 2

    bark_key = os.environ.get("BARK_KEY", "").strip()
    if not bark_key and not args.dry_run:
        print("BARK_KEY is not set (use --dry-run to test without pushing).", file=sys.stderr)
        return 2

    try:
        deadlines = parse(fetch(feed_url), tz)
    except FeedError as exc:
        # exc never contains the feed URL — see ics.fetch.
        print(f"Could not read the Canvas feed: {exc}", file=sys.stderr)
        return 1

    now = dt.datetime.now(tz)
    shown, tail = select(deadlines, now, args.mode)
    digest = render(shown, tail, now, args.mode)

    print(f"{len(deadlines)} events in feed, {len(shown)} shown, {tail} in tail.")

    if args.dry_run:
        print(f"\n--- {digest.title} ---\n{digest.body}")
        return 0

    link = shown[0].url if shown and shown[0].url else None
    try:
        bark.send(bark_key, digest.title, digest.body, url=link, server=_server())
    except bark.PushError as exc:
        print(f"Push failed: {exc}", file=sys.stderr)
        return 1

    print("Pushed.")
    return 0


def _server() -> str:
    return os.environ.get("BARK_SERVER", bark.DEFAULT_SERVER).strip() or bark.DEFAULT_SERVER


if __name__ == "__main__":
    raise SystemExit(main())

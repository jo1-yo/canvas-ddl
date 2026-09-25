# canvas-ddl

Sends you your upcoming Canvas deadlines, on a schedule you pick.

Canvas knows every due date but has no advance reminder — its `Due Date`
notification only fires when an instructor *changes* a date, and the mobile
app's "Remind Me" has to be set manually per assignment, which requires already
knowing the assignment exists. That is the gap this closes.

It reads your Canvas **calendar feed** (`.ics`), not the Canvas API. That
matters: the API needs a personal access token, which can read your grades and
submit work as you. The feed link is read-only calendar access and you can
regenerate it any time.

> **2 due today · 1 tomorrow**
>
> ### Today · Mon 9/21
>
> - **23:59** — [Lab 7: Scheme Interpreter](#) · CS61A
> - **all day** — [Hiragana #7-8](#) · First Year Japanese I
>
> ### Tomorrow · Tue 9/22
>
> - **17:59** — [Problem Set 4](#) · Econ 100

Each title links straight to the assignment in Canvas.

## Setup

Two things only you can do. Takes about two minutes.

### 1. Get your Canvas calendar feed URL

Canvas → **Calendar** → scroll the right sidebar to the bottom → **Calendar Feed**
→ copy the `.ics` URL.

> **Treat this link like a password.** Anyone who has it can read your course
> calendar until you regenerate it. Don't paste it into a chat, an issue, or a
> commit. It goes in a GitHub secret and nowhere else.

### 2. Add it as a repository secret

**Settings → Secrets and variables → Actions → New repository secret**

| Name | Value |
|---|---|
| `CANVAS_ICS_URL` | the `.ics` link from step 1 |

That is the only secret the default channel needs.

### 3. Pick a timezone

On the **Variables** tab of the same page, add:

| Name | Value |
|---|---|
| `TIMEZONE` | your IANA timezone, e.g. `America/Los_Angeles` |

If you skip `TIMEZONE` it defaults to `America/Los_Angeles`.

### 4. Test it

**Actions → Canvas ddl → Run workflow.** Tick **dry_run** the first time — it
prints the digest into the log without delivering it. If it looks right, run it
again with `dry_run` off.

## Leaving things out

Instructors often file class sessions as Canvas assignments, so nothing in the
feed distinguishes "Lesson 4 Day 2: verbs" from "Problem Set 3". Only you can
say which is which, so the `IGNORE_TITLES` repository variable takes one regular
expression per line and drops any entry whose title matches:

```
^Lesson \d+ Day
^Reading for
office hours
```

A pattern that does not compile is reported in the log and skipped; the rest of
the digest still goes out.

`INCLUDE_EVENTS=1` additionally brings back calendar entries that are not
submittable work at all, such as office hours Canvas filed as events.

## Where the digest goes

Set the `CHANNEL` repository variable, or pick it per-run from the **Run workflow**
menu.

### `issue` (default, nothing to install)

Opens a GitHub issue in this repository and assigns it to you. GitHub emails you
about it, and the GitHub mobile app pushes it. Needs no extra secret: Actions
provides `GITHUB_TOKEN` automatically, and the workflow already grants
`permissions: issues: write`.

### `bark` (real iPhone lock-screen push)

iOS will not let a script notify you without an app, so this one needs
[Bark](https://apps.apple.com/app/bark-customed-notifications/id1403753865).
Install it, open it, and copy **only the key segment** of your push URL: in
`https://api.day.app/AbCdEf123456/...` the key is `AbCdEf123456`. Store it as a
repository secret named `BARK_KEY`.

Storing the whole URL is the usual mistake and Bark answers it with HTTP 400, so
the tool checks for that and says so.

## Choosing when it runs

Edit the `cron` line in [`.github/workflows/notify.yml`](.github/workflows/notify.yml).
GitHub Actions cron is **UTC only**.

| You want | cron |
|---|---|
| Every day 08:00 ET (default) | `0 12 * * *` |
| Monday only, 08:00 ET | `0 12 * * 1` |
| Every day 20:00 ET | `0 0 * * *` |
| Every day 08:00 PT | `0 15 * * *` |

DST shifts these by an hour twice a year. For a deadline digest that's fine.

Set the `MODE` repository variable, or pick it per-run from the **Run workflow**
menu:

- **`daily`** (default) — today and tomorrow in full, plus a one-line count of
  the rest of the week. The subject line reads `3 due today · 1 tomorrow`.
- **`weekly`** — everything due in the next 7 days, grouped by day.

Match the mode to the schedule. A 7-day list sent every morning is the same list
every morning, which is how a reminder becomes noise.

## Running locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
export CANVAS_ICS_URL="https://your-school.instructure.com/feeds/calendars/user_xxx.ics"
export TIMEZONE="America/Los_Angeles"
.venv/bin/python -m canvas_ddl --mode daily --dry-run
```

`--dry-run` prints the digest instead of delivering it, and needs no channel
credentials at all.

## What it does and doesn't do

**Does**

- Reads every course on your Canvas calendar automatically — no per-course setup.
- Drops recurring class meetings. A weekly discussion section is not a deadline
  and would flood every digest.
- Converts all times into your timezone, including all-day items, which stay on
  their own day instead of drifting across midnight.
- Always sends something, even when there's nothing due. A digest that goes
  silent is indistinguishable from a broken one.
- Never writes your feed URL to a log, an error message, or a traceback.

**Doesn't**

- **Know what you've already submitted.** The calendar feed carries due dates,
  not submission status, so a finished assignment still appears. Fixing this
  needs a Canvas API token, which is a much more dangerous credential — not
  worth it for a personal reminder.
- Tell you if your feed link breaks. If you regenerate it in Canvas, update the
  `CANVAS_ICS_URL` secret or the workflow will just start failing quietly in the
  Actions tab.

## Tests

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

## Layout

```
canvas_ddl/
  ics.py           fetch + parse the feed into Deadline objects
  digest.py        pick what to show for the cadence, render it
  github_issue.py  deliver as an assigned GitHub issue (default)
  bark.py          deliver as an iPhone push
  __main__.py      CLI, reads config from the environment
```

`ics.py` and `digest.py` have no network and no notification code, which is why
they're the parts under test.

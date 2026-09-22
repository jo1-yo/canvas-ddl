"""Post the digest as a GitHub issue, assigned to you.

Needs no new account, no new app and no new secret: inside GitHub Actions
both GITHUB_TOKEN and GITHUB_REPOSITORY are provided automatically. GitHub
emails you when an issue is assigned to you, and pushes it if you have the
GitHub mobile app.

The workflow must grant `permissions: issues: write`.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

API_ROOT = "https://api.github.com"
TIMEOUT_S = 15


class IssueError(RuntimeError):
    """The issue could not be created. Never carries the token."""


def send(
    token: str,
    repository: str,
    title: str,
    body: str,
    *,
    assignee: str | None = None,
    label: str = "canvas-ddl",
) -> str:
    """Create the issue and return its html_url."""
    if not token:
        raise IssueError("GITHUB_TOKEN is empty")
    if "/" not in repository:
        raise IssueError(f"GITHUB_REPOSITORY should look like owner/repo, got {repository!r}")

    payload: dict[str, object] = {
        "title": title,
        "body": f"```\n{body}\n```",
        "labels": [label],
    }
    if assignee:
        payload["assignees"] = [assignee]

    request = urllib.request.Request(
        f"{API_ROOT}/repos/{repository}/issues",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "canvas-ddl",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            result = json.loads(response.read(8192))
    except urllib.error.HTTPError as exc:
        hint = {
            401: "the token was rejected",
            403: "the workflow needs `permissions: issues: write`",
            404: "repository not found, or the token cannot see it",
            410: "issues are disabled for this repository",
        }.get(exc.code, "unexpected response")
        raise IssueError(f"GitHub returned HTTP {exc.code} — {hint}") from None
    except urllib.error.URLError as exc:
        raise IssueError(f"could not reach GitHub: {exc.reason}") from None

    return str(result.get("html_url", ""))

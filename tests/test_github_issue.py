from canvas_ddl import github_issue


def test_body_ends_with_a_mention_so_the_email_carries_the_digest():
    body = github_issue.with_mention("Hi!\n\n## Exams\n", "octocat")
    assert body.startswith("Hi!\n\n## Exams")
    assert body.endswith("\n\n---\ncc @octocat\n")


def test_no_mention_without_a_user_or_when_already_there():
    assert github_issue.with_mention("Hi!", None) == "Hi!"
    assert github_issue.with_mention("Hi @octocat", "octocat") == "Hi @octocat"

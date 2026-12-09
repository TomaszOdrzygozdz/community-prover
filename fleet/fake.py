"""An in-memory stand-in for the GitHub adapter, used by the offline demo and the tests.

It mirrors the methods of :class:`fleet.github.GitHub` that the fleet uses, with
deterministic comment IDs and an explicit clock. Failure injection hooks let the
tests break pagination, reject a push or crash after one.
"""

from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field
from typing import Any

from .github import GitHubError, Throttled


@dataclass
class FakeComment:
    id: int
    issue: int
    author_login: str | None
    author_id: int | None
    body: str
    created_at: str
    last_edited_at: str | None = None
    minimized: bool = False


@dataclass
class FakeIssue:
    number: int
    title: str
    body: str
    labels: list[str]
    author_login: str
    author_id: int
    created_at: str
    is_pr: bool = False
    state: str = "open"
    comments: list[FakeComment] = field(default_factory=list)


class FakeGitHub:
    def __init__(self, repo: str = "example-org/math-fleet-demo", default_branch: str = "main"):
        self.repo = repo
        self.default_branch = default_branch
        self.issues: dict[int, FakeIssue] = {}
        self.labels: set[str] = set()
        self.next_number = 1
        self.next_comment_id = 583900
        self.calls = 0
        self.acting: dict[str, Any] = {"login": "fixture-user", "id": 1}
        self.clock = "2026-01-05T09:00:00Z"
        # git data
        self.objects: dict[str, dict[str, Any]] = {}
        self.refs: dict[str, str] = {}
        # failure injection: callables or counters consulted by the methods below
        self.fail_comment_page: dict[tuple[int, int], Exception] = {}  # (issue, page_index) -> error
        self.page_counter: dict[int, int] = {}
        self.reject_next_push = 0
        self.crash_after_push = 0
        self.graphql_partial: set[int] = set()  # issues whose pages report field errors
        self.throttle_after: int | None = None

    # -- helpers for scripting ---------------------------------------------------
    def act_as(self, login: str, user_id: int) -> None:
        self.acting = {"login": login, "id": user_id}

    def _tick(self) -> None:
        self.calls += 1
        if self.throttle_after is not None and self.calls > self.throttle_after:
            raise Throttled(60)

    def add_issue(
        self,
        title: str,
        body: str,
        labels: list[str],
        author: tuple[str, int],
        created_at: str | None = None,
        is_pr: bool = False,
    ) -> FakeIssue:
        issue = FakeIssue(
            self.next_number, title, body, list(labels), author[0], author[1], created_at or self.clock, is_pr
        )
        self.issues[issue.number] = issue
        self.next_number += 1
        return issue

    def add_comment(
        self,
        issue: int,
        body: str,
        author: tuple[str | None, int | None],
        created_at: str | None = None,
        comment_id: int | None = None,
    ) -> FakeComment:
        if comment_id is None:
            self.next_comment_id += 1
            comment_id = self.next_comment_id
        comment = FakeComment(comment_id, issue, author[0], author[1], body, created_at or self.clock)
        self.issues[issue].comments.append(comment)
        return comment

    def edit_comment(self, comment_id: int, body: str, at: str) -> None:
        for issue in self.issues.values():
            for c in issue.comments:
                if c.id == comment_id:
                    c.body, c.last_edited_at = body, at
                    return
        raise KeyError(comment_id)

    def delete_comment(self, comment_id: int) -> None:
        for issue in self.issues.values():
            issue.comments = [c for c in issue.comments if c.id != comment_id]

    # -- adapter surface -----------------------------------------------------------
    def viewer(self) -> dict[str, Any]:
        self._tick()
        return dict(self.acting)

    def repository(self) -> dict[str, Any]:
        self._tick()
        return {"full_name": self.repo, "default_branch": self.default_branch, "fork": False}

    def comment_page(self, issue: int, after: str | None, first: int) -> dict[str, Any]:
        self._tick()
        index = self.page_counter.get(issue, 0)
        self.page_counter[issue] = index + 1
        if (issue, index) in self.fail_comment_page:
            raise self.fail_comment_page.pop((issue, index))
        found = self.issues.get(issue)
        if found is None:
            return {"kind": None, "edges": [], "has_next": False, "end_cursor": None, "partial": False}
        if found.is_pr:
            return {
                "kind": "PullRequest",
                "edges": [],
                "has_next": False,
                "end_cursor": None,
                "partial": False,
            }
        ordered = sorted(found.comments, key=lambda c: (c.created_at, c.id))
        start = 0
        if after is not None:
            ids = [f"cur:{c.id}" for c in ordered]
            if after not in ids:
                raise GitHubError(422, "cursor not found")
            start = ids.index(after) + 1
        chunk = ordered[start : start + first]
        partial = issue in self.graphql_partial
        edges = []
        for c in chunk:
            node: dict[str, Any] = {
                "databaseId": c.id,
                "createdAt": c.created_at,
                "isMinimized": c.minimized,
                "body": c.body,
                "author": None
                if c.author_id is None
                else {"login": c.author_login, "databaseId": c.author_id},
                "lastEditedAt": None if partial else c.last_edited_at,
            }
            edges.append({"cursor": f"cur:{c.id}", "node": node})
        return {
            "kind": "Issue",
            "edges": edges,
            "has_next": start + first < len(ordered),
            "end_cursor": edges[-1]["cursor"] if edges else after,
            "partial": partial,
        }

    def _rest_comment(self, c: FakeComment) -> dict[str, Any]:
        return {
            "id": c.id,
            "body": c.body,
            "created_at": c.created_at,
            "updated_at": c.last_edited_at or c.created_at,
            "user": {"login": c.author_login, "id": c.author_id},
            "html_url": f"https://github.com/{self.repo}/issues/{c.issue}#issuecomment-{c.id}",
            "issue_url": f"https://api.github.com/repos/{self.repo}/issues/{c.issue}",
        }

    def post_comment(self, issue: int, body: str) -> dict[str, Any]:
        self._tick()
        if issue not in self.issues:
            raise GitHubError(404, "Not Found")
        c = self.add_comment(issue, body, (self.acting["login"], self.acting["id"]))
        return self._rest_comment(c)

    def get_comment(self, comment_id: int) -> dict[str, Any]:
        self._tick()
        for issue in self.issues.values():
            for c in issue.comments:
                if c.id == comment_id:
                    return self._rest_comment(c)
        raise GitHubError(404, "Not Found")

    def issue_comments(self, issue: int, max_pages: int = 10) -> list[dict[str, Any]]:
        self._tick()
        if issue not in self.issues:
            raise GitHubError(404, "Not Found")
        ordered = sorted(self.issues[issue].comments, key=lambda c: (c.created_at, c.id))
        return [self._rest_comment(c) for c in ordered]

    def _rest_issue(self, i: FakeIssue) -> dict[str, Any]:
        return {
            "number": i.number,
            "title": i.title,
            "body": i.body,
            "labels": [{"name": n} for n in i.labels],
            "user": {"login": i.author_login, "id": i.author_id},
            "created_at": i.created_at,
            "state": i.state,
            "html_url": f"https://github.com/{self.repo}/issues/{i.number}",
        }

    def get_issue(self, number: int) -> dict[str, Any]:
        self._tick()
        if number not in self.issues:
            raise GitHubError(404, "Not Found")
        return self._rest_issue(self.issues[number])

    def list_issues(self, labels: str, state: str = "open", max_pages: int = 5, **extra: str) -> list[dict]:
        self._tick()
        wanted = set(labels.split(",")) if labels else set()
        out = []
        for i in sorted(self.issues.values(), key=lambda i: i.number):
            if i.is_pr or (state != "all" and i.state != state) or not wanted <= set(i.labels):
                continue
            if extra.get("creator") and i.author_login != extra["creator"]:
                continue
            out.append(self._rest_issue(i))
        return out

    def create_issue(self, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        self._tick()
        issue = self.add_issue(title, body, labels, (self.acting["login"], self.acting["id"]))
        return self._rest_issue(issue)

    def ensure_label(self, name: str, color: str, description: str) -> None:
        self._tick()
        self.labels.add(name)

    # -- git data --------------------------------------------------------------------
    def branch_head(self, branch: str) -> str | None:
        self._tick()
        return self.refs.get(branch)

    def read_file(self, ref: str, path: str) -> str | None:
        self._tick()
        commit = self.objects.get(self.refs.get(ref, ref))
        if commit is None:
            raise GitHubError(404, "No commit found")
        return commit["files"].get(path)

    def commit_files(self, files: dict[str, str], parent: str | None, message: str) -> str:
        self._tick()
        base = copy.deepcopy(self.objects[parent]["files"]) if parent else {}
        base.update(files)
        sha = hashlib.sha1(f"{parent}\n{message}\n{sorted(base.items())}".encode()).hexdigest()
        self.objects[sha] = {"files": base, "parent": parent, "message": message}
        return sha

    def advance_branch(self, branch: str, sha: str, expected_parent: str | None) -> bool:
        self._tick()
        if self.reject_next_push:
            self.reject_next_push -= 1
            return False
        current = self.refs.get(branch)
        if expected_parent is None:
            if current is not None:
                return False
        else:
            # Fast-forward only: the new commit must descend from the current head.
            node, ancestors = sha, set()
            while node is not None:
                ancestors.add(node)
                node = self.objects[node]["parent"]
            if current not in ancestors:
                return False
        self.refs[branch] = sha
        if self.crash_after_push:
            self.crash_after_push -= 1
            raise ConnectionError("simulated crash after a successful push")
        return True

    def history(self, branch: str) -> list[str]:
        out, node = [], self.refs.get(branch)
        while node is not None:
            out.append(node)
            node = self.objects[node]["parent"]
        return out

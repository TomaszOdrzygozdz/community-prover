"""A thin GitHub adapter (REST + GraphQL) on the standard library.

Authentication: ``GH_TOKEN`` / ``GITHUB_TOKEN`` (set in Actions), otherwise the
token of the local GitHub CLI login (``gh auth token``). Nothing else is ever
asked for, and model-provider credentials are never involved.

All request bodies are JSON built in Python; no user text passes through a shell.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

API_URL = os.environ.get("GITHUB_API_URL", "https://api.github.com")
GRAPHQL_URL = os.environ.get("GITHUB_GRAPHQL_URL", "https://api.github.com/graphql")
REPO_NAME = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"GitHub API error {status}: {message}")
        self.status = status
        self.message = message


class Throttled(GitHubError):
    def __init__(self, retry_after: int | None, message: str = "rate limited"):
        super().__init__(429, message)
        self.retry_after = retry_after


class AuthError(Exception):
    pass


# A transport takes (method, url, json_body) and returns (status, headers, parsed_json).
Transport = Callable[[str, str, Any], tuple[int, dict[str, str], Any]]


def find_token() -> str:
    for name in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    gh = shutil.which("gh")
    if gh is None:
        raise AuthError("no GH_TOKEN/GITHUB_TOKEN and the GitHub CLI is not installed; run `gh auth login`")
    result = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, check=False)
    token = result.stdout.strip()
    if result.returncode != 0 or not token:
        raise AuthError("the GitHub CLI is not logged in; run `gh auth login`")
    return token


def http_transport(token: str, timeout: float = 30.0) -> Transport:
    def send(method: str, url: str, body: Any) -> tuple[int, dict[str, str], Any]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", f"Bearer {token}")
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
        request.add_header("User-Agent", "math-fleet-cli")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                headers = {k.lower(): v for k, v in response.headers.items()}
                return response.status, headers, json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            headers = {k.lower(): v for k, v in exc.headers.items()}
            try:
                payload = json.loads(raw) if raw else None
            except ValueError:
                payload = {"message": raw[:200].decode(errors="replace")}
            return exc.code, headers, payload

    return send


class GitHub:
    """Operations the fleet needs, on one repository."""

    def __init__(self, repo: str, transport: Transport):
        if not REPO_NAME.match(repo):
            raise ValueError(f"not an OWNER/REPO name: {repo!r}")
        self.repo = repo
        self.owner, self.name = repo.split("/")
        self._send = transport
        self.calls = 0

    @classmethod
    def connect(cls, repo: str) -> GitHub:
        return cls(repo, http_transport(find_token()))

    # -- low level -----------------------------------------------------------
    def rest(self, method: str, path: str, body: Any = None, params: dict | None = None) -> Any:
        url = f"{API_URL}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        self.calls += 1
        status, headers, payload = self._send(method, url, body)
        self._raise_for(status, headers, payload)
        return payload

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        """Returns the whole response (``data`` and possibly partial ``errors``)."""
        self.calls += 1
        status, headers, payload = self._send("POST", GRAPHQL_URL, {"query": query, "variables": variables})
        self._raise_for(status, headers, payload)
        if not isinstance(payload, dict) or payload.get("data") is None:
            errors = (payload or {}).get("errors") or [{"message": "empty response"}]
            if any(e.get("type") == "RATE_LIMITED" for e in errors):
                raise Throttled(None, "GraphQL rate limit")
            raise GitHubError(status, "; ".join(str(e.get("message")) for e in errors))
        return payload

    @staticmethod
    def _raise_for(status: int, headers: dict[str, str], payload: Any) -> None:
        if 200 <= status < 300:
            return
        message = (payload or {}).get("message", "") if isinstance(payload, dict) else str(payload)
        if status == 429 or (
            status == 403 and (headers.get("x-ratelimit-remaining") == "0" or "rate limit" in message.lower())
        ):
            retry = headers.get("retry-after")
            raise Throttled(int(retry) if retry and retry.isdigit() else None, message or "rate limited")
        raise GitHubError(status, message)

    # -- identity and repository ---------------------------------------------
    def viewer(self) -> dict[str, Any]:
        user = self.rest("GET", "/user")
        return {"login": user["login"], "id": user["id"]}

    def repository(self) -> dict[str, Any]:
        return self.rest("GET", f"/repos/{self.repo}")

    # -- issues and comments ---------------------------------------------------
    COMMENTS_QUERY = """
    query($owner: String!, $name: String!, $number: Int!, $first: Int!, $after: String) {
      repository(owner: $owner, name: $name) {
        issueOrPullRequest(number: $number) {
          __typename
          ... on Issue {
            comments(first: $first, after: $after) {
              pageInfo { hasNextPage endCursor }
              edges {
                cursor
                node {
                  databaseId createdAt lastEditedAt isMinimized body
                  author { login ... on User { databaseId } ... on Bot { databaseId } }
                }
              }
            }
          }
        }
      }
    }"""

    def comment_page(self, issue: int, after: str | None, first: int) -> dict[str, Any]:
        """One page of an issue thread, oldest first.

        Returns ``{"kind": "Issue"|"PullRequest"|None, "edges": [...], "has_next": bool,
        "end_cursor": str|None, "partial": bool}``. ``partial`` means GraphQL reported
        field errors, so edit metadata in this page cannot be trusted.
        """
        payload = self.graphql(
            self.COMMENTS_QUERY,
            {"owner": self.owner, "name": self.name, "number": issue, "first": first, "after": after},
        )
        node = ((payload["data"] or {}).get("repository") or {}).get("issueOrPullRequest")
        if node is None:
            return {"kind": None, "edges": [], "has_next": False, "end_cursor": None, "partial": False}
        if node.get("__typename") != "Issue":
            return {
                "kind": node.get("__typename"),
                "edges": [],
                "has_next": False,
                "end_cursor": None,
                "partial": False,
            }
        conn = node["comments"]
        return {
            "kind": "Issue",
            "edges": conn["edges"],
            "has_next": conn["pageInfo"]["hasNextPage"],
            "end_cursor": conn["pageInfo"]["endCursor"],
            "partial": bool(payload.get("errors")),
        }

    def post_comment(self, issue: int, body: str) -> dict[str, Any]:
        return self.rest("POST", f"/repos/{self.repo}/issues/{issue}/comments", {"body": body})

    def get_comment(self, comment_id: int) -> dict[str, Any]:
        return self.rest("GET", f"/repos/{self.repo}/issues/comments/{comment_id}")

    def issue_comments(self, issue: int, max_pages: int = 10) -> list[dict[str, Any]]:
        """All REST comments of an issue (bounded), oldest first."""
        out: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            batch = self.rest(
                "GET", f"/repos/{self.repo}/issues/{issue}/comments", params={"per_page": 100, "page": page}
            )
            out.extend(batch)
            if len(batch) < 100:
                break
        return out

    def get_issue(self, number: int) -> dict[str, Any]:
        return self.rest("GET", f"/repos/{self.repo}/issues/{number}")

    def list_issues(self, labels: str, state: str = "open", max_pages: int = 5, **extra: str) -> list[dict]:
        out: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            params = {
                "labels": labels,
                "state": state,
                "per_page": 100,
                "page": page,
                "sort": "created",
                "direction": "asc",
                **extra,
            }
            batch = self.rest("GET", f"/repos/{self.repo}/issues", params=params)
            out.extend(i for i in batch if "pull_request" not in i)
            if len(batch) < 100:
                break
        return out

    def create_issue(self, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        return self.rest(
            "POST", f"/repos/{self.repo}/issues", {"title": title, "body": body, "labels": labels}
        )

    def ensure_label(self, name: str, color: str, description: str) -> None:
        try:
            self.rest("GET", f"/repos/{self.repo}/labels/{urllib.parse.quote(name)}")
        except GitHubError as exc:
            if exc.status != 404:
                raise
            self.rest(
                "POST",
                f"/repos/{self.repo}/labels",
                {"name": name, "color": color, "description": description},
            )

    # -- the state branch (git data API; fast-forward only) --------------------
    def branch_head(self, branch: str) -> str | None:
        try:
            data = self.rest("GET", f"/repos/{self.repo}/git/ref/heads/{branch}")
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise
        return data["object"]["sha"]

    def read_file(self, ref: str, path: str) -> str | None:
        try:
            data = self.rest("GET", f"/repos/{self.repo}/contents/{path}", params={"ref": ref})
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise
        if data.get("encoding") == "base64":
            return base64.b64decode(data["content"]).decode("utf-8")
        # Files over 1 MB come without inline content; fetch the blob.
        blob = self.rest("GET", f"/repos/{self.repo}/git/blobs/{data['sha']}")
        return base64.b64decode(blob["content"]).decode("utf-8")

    def commit_files(self, files: dict[str, str], parent: str | None, message: str) -> str:
        tree_entries = [{"path": p, "mode": "100644", "type": "blob", "content": c} for p, c in files.items()]
        body: dict[str, Any] = {"tree": tree_entries}
        if parent is not None:
            commit = self.rest("GET", f"/repos/{self.repo}/git/commits/{parent}")
            body["base_tree"] = commit["tree"]["sha"]
        tree = self.rest("POST", f"/repos/{self.repo}/git/trees", body)
        commit = self.rest(
            "POST",
            f"/repos/{self.repo}/git/commits",
            {"message": message, "tree": tree["sha"], "parents": [parent] if parent else []},
        )
        return commit["sha"]

    def advance_branch(self, branch: str, sha: str, expected_parent: str | None) -> bool:
        """Fast-forward ``branch`` to ``sha``. Never forces. False if someone else moved it."""
        try:
            if expected_parent is None:
                self.rest("POST", f"/repos/{self.repo}/git/refs", {"ref": f"refs/heads/{branch}", "sha": sha})
            else:
                self.rest(
                    "PATCH", f"/repos/{self.repo}/git/refs/heads/{branch}", {"sha": sha, "force": False}
                )
        except GitHubError as exc:
            if exc.status in (409, 422):
                return False
            raise
        return True

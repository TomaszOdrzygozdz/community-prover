"""Read new comments from the curated task threads, fairly and within a budget.

* Only issues that are the thread of an active curated task are polled. Proposal
  issues, PRs and arbitrary issues are never read by the reconciler.
* Each thread resumes from its stored cursor and reads at most
  ``max_comments_per_thread_per_run`` comments; the whole pass makes at most
  ``max_api_calls_per_run`` API calls. The starting thread rotates every pass,
  so one busy thread cannot starve the others.
* A page that fails is not consumed: comments from earlier, complete pages are
  returned, the thread stops there, and the next pass resumes from the last
  consumed comment. Throttling stops the pass entirely.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import commands, submission
from .catalog import Catalog
from .github import GitHub, GitHubError, Throttled
from .reducer import Batch, Comment
from .util import format_time, parse_time


@dataclass
class IngestReport:
    threads_read: list[int] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    throttled: bool = False
    budget_exhausted: bool = False
    api_calls: int = 0
    next_rotation: int = 0


def normalize(issue: int, edge: dict[str, Any], partial: bool) -> Comment:
    node = edge["node"]
    author = node.get("author") or {}
    body = node.get("body")
    if partial or "lastEditedAt" not in node:
        edit_check = "unknown"
    else:
        edit_check = "edited" if node["lastEditedAt"] else "unedited"
    return Comment(
        comment_id=int(node["databaseId"]),
        issue=issue,
        created_at=format_time(parse_time(node["createdAt"])),
        author_id=author.get("databaseId"),
        author_login=author.get("login"),
        command=commands.parse(body),
        edit_check=edit_check,
        minimized=bool(node.get("isMinimized")),
        cursor=edge.get("cursor"),
        submission=submission.parse(body),
    )


def collect(gh: GitHub, catalog: Catalog, state: dict[str, Any]) -> tuple[list[Batch], IngestReport]:
    config = catalog.config
    report = IngestReport()
    threads = sorted(catalog.task_threads())
    if not threads:
        return [], report
    start = state.get("rotation", 0) % len(threads)
    order = threads[start:] + threads[:start]
    report.next_rotation = (start + 1) % len(threads)
    budget = config["max_api_calls_per_run"]
    page_size = min(100, config["page_size"])
    batches: list[Batch] = []
    calls_at_start = gh.calls

    for issue in order:
        if gh.calls - calls_at_start >= budget:
            report.budget_exhausted = True
            break
        thread_state = (state.get("threads") or {}).get(str(issue)) or {}
        cursor = thread_state.get("cursor")
        batch = Batch(issue)
        remaining = config["max_comments_per_thread_per_run"]
        retried_from_start = False
        while remaining > 0:
            if gh.calls - calls_at_start >= budget:
                report.budget_exhausted = True
                break
            try:
                page = gh.comment_page(issue, cursor, min(page_size, remaining))
            except Throttled:
                report.throttled = True
                batches.append(batch)
                report.api_calls = gh.calls - calls_at_start
                return [b for b in batches if b.comments], report
            except GitHubError as exc:
                if cursor is not None and not batch.comments and not retried_from_start:
                    # The stored cursor may point at a deleted comment. Re-read from
                    # the start; the reducer drops everything up to the watermark.
                    cursor, retried_from_start = None, True
                    report.errors.append(f"#{issue}: cursor rejected ({exc.message}); rereading thread")
                    continue
                report.errors.append(f"#{issue}: {exc.message}")
                break
            if page["kind"] != "Issue":
                report.errors.append(f"#{issue}: not an issue ({page['kind']}); skipped")
                break
            for edge in page["edges"]:
                batch.comments.append(normalize(issue, edge, page["partial"]))
            remaining -= len(page["edges"])
            if page["edges"]:
                cursor = page["edges"][-1]["cursor"]
            if not page["has_next"]:
                break
        report.threads_read.append(issue)
        batches.append(batch)

    report.api_calls = gh.calls - calls_at_start
    return [b for b in batches if b.comments], report

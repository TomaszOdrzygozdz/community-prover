"""The deterministic claim reducer.

``reduce(state, batches, catalog, now)`` is a pure function: given the previous
snapshot, the comments read from the curated task threads, the reviewed catalog
and an explicit clock, it returns the next snapshot and the decisions it made.
It knows nothing about GitHub, git or the network, so every arbitration rule is
unit-testable with fixture identities and fixture clocks.

Rules (see docs/protocol.md for the user-facing version):

* Identity, ordering and time come only from GitHub metadata: numeric author ID,
  comment ID and creation time. Competing requests are decided in creation
  order, comment ID breaking ties. Decisions are made, and leases start, at
  reconciliation time ``now``.
* A request is decided exactly once. Its comment ID is recorded together with
  the decision, so replays, reruns after a crash and duplicate deliveries are
  no-ops.
* At most one current holder per task revision, at most N active leases per
  account. A denied request never re-enters a queue.
* Edited, hidden, stale, early or misplaced commands are recorded and ignored.
  A command whose edit status is unknown is *deferred*: neither it nor any
  later comment in its thread is consumed in this pass.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from .catalog import Catalog
from .commands import Command
from .util import add_minutes, format_time, parse_time, ref

SCHEMA = 1


@dataclass(frozen=True)
class Comment:
    """A normalized issue comment from a curated task thread.

    ``command`` is the parsed command (None for ordinary discussion). The raw
    body is never kept in state.
    """

    comment_id: int
    issue: int
    created_at: str
    author_id: int | None
    author_login: str | None
    command: Command | None
    edit_check: str = "unedited"  # "unedited" | "edited" | "unknown"
    minimized: bool = False
    cursor: str | None = None  # opaque pagination cursor pointing at this comment
    submission: dict[str, str] | None = None  # parsed fields of a structured research result

    @property
    def key(self) -> tuple[str, int]:
        return (self.created_at, self.comment_id)


@dataclass
class Batch:
    """Comments read from one thread, oldest first, following the stored watermark."""

    issue: int
    comments: list[Comment] = field(default_factory=list)


def empty_state() -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "leases": {},
        "requests": {},
        "threads": {},
        "activations": {},
        "submissions": {},
        "events": [],
        "rotation": 0,
        "reconciled_at": None,
    }


def reduce(
    state: dict[str, Any],
    batches: list[Batch],
    catalog: Catalog,
    now: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Apply one reconciliation pass. Returns ``(new_state, decisions)``."""
    config = catalog.config
    new = copy.deepcopy(state) if state else empty_state()
    for key, value in empty_state().items():
        new.setdefault(key, copy.deepcopy(value))
    decisions: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = new["events"]
    active = catalog.active_task_revisions()

    # 1. Record when each active task revision was first seen: commands may only
    #    be accepted from its published activation time.
    for task_ref, rev in active.items():
        if task_ref not in new["activations"]:
            first_seen = now
            if rev.get("activated_at") and parse_time(rev["activated_at"]) > parse_time(now):
                first_seen = rev["activated_at"]
            new["activations"][task_ref] = first_seen

    # 2. Invalidate leases on task revisions that are no longer current and active.
    for task_ref in sorted(new["leases"]):
        if task_ref not in active:
            lease = new["leases"].pop(task_ref)
            events.append(_event(now, "revoked", lease, "task revision retired or replaced"))

    # 3. Expire leases on the server clock.
    for task_ref in sorted(new["leases"]):
        lease = new["leases"][task_ref]
        if parse_time(lease["expires_at"]) <= parse_time(now):
            del new["leases"][task_ref]
            events.append(_event(now, "expired", lease, "lease time ran out"))

    # 4. Decide requests in GitHub creation order across all threads.
    merged: list[Comment] = []
    for batch in batches:
        watermark = (new["threads"].get(str(batch.issue)) or {}).get("watermark")
        for comment in batch.comments:
            if comment.issue != batch.issue:
                raise ValueError("comment filed under the wrong batch")
            if watermark is not None and comment.key <= tuple(watermark):
                continue  # already consumed in an earlier pass
            merged.append(comment)
    merged.sort(key=lambda c: c.key)

    blocked: set[int] = set()
    for comment in merged:
        if comment.issue in blocked:
            continue
        if comment.command is not None and comment.edit_check == "unknown":
            blocked.add(comment.issue)
            decisions.append(_brief(comment, "deferred", "edit status could not be verified"))
            continue
        if comment.command is not None and str(comment.comment_id) not in new["requests"]:
            outcome, reason = _decide(new, comment, catalog, active, now, config)
            record = {
                "issue": comment.issue,
                "op": comment.command.op,
                "task": comment.command.task,
                "revision": comment.command.revision,
                "receipt": comment.command.receipt,
                "author_id": comment.author_id,
                "author_login": comment.author_login,
                "created_at": comment.created_at,
                "decided_at": now,
                "decision": outcome,
                "reason": reason,
            }
            new["requests"][str(comment.comment_id)] = record
            decisions.append({"comment_id": comment.comment_id, **record})
        if comment.submission is not None and comment.author_id is not None:
            # Evidence does not need a lease; record who posted what, not the text.
            new["submissions"].setdefault(
                str(comment.comment_id),
                {
                    "issue": comment.issue,
                    "task": comment.submission["task_id"],
                    "revision": comment.submission["task_revision"],
                    "kind": comment.submission["Kind"],
                    "submission_id": comment.submission.get("submission_id") or None,
                    "author_id": comment.author_id,
                    "author_login": comment.author_login,
                    "created_at": comment.created_at,
                },
            )
        new["threads"][str(comment.issue)] = {
            "watermark": [comment.created_at, comment.comment_id],
            "cursor": comment.cursor,
        }

    keep = config["max_events_kept"]
    if len(events) > keep:
        del events[: len(events) - keep]
    new["reconciled_at"] = now
    return new, decisions


def _decide(
    state: dict[str, Any],
    comment: Comment,
    catalog: Catalog,
    active: dict[str, dict[str, Any]],
    now: str,
    config: dict[str, Any],
) -> tuple[str, str]:
    cmd: Command = comment.command  # type: ignore[assignment]
    if comment.author_id is None or comment.author_login is None:
        return "ignored", "comment has no author account"
    if comment.edit_check == "edited":
        return "ignored", "edited comments are never commands; post a new comment"
    if comment.minimized:
        return "ignored", "comment was hidden by a moderator"
    if cmd.op == "unsupported":
        return "ignored", "unsupported command (only /claim and /release exist)"
    task = catalog.tasks.get(cmd.task)
    if task is None:
        return "rejected", f"unknown task {cmd.task}"
    rev = catalog.revision_of(task, cmd.revision)
    thread = (rev or catalog.current_task_revision(cmd.task) or {}).get("issue")
    if thread != comment.issue:
        return "rejected", f"commands for {cmd.task} are only accepted on issue #{thread}"
    task_ref = ref(cmd.task, cmd.revision)
    if task_ref not in active:
        return "rejected", f"stale revision: {cmd.task} is currently at {task['current']}"
    activation = state["activations"][task_ref]
    if parse_time(comment.created_at) < parse_time(activation):
        return "ignored", f"posted before {task_ref} was activated at {activation}"

    leases = state["leases"]
    if cmd.op == "claim":
        cutoff = parse_time(now).timestamp() - 60 * config["claim_freshness_minutes"]
        if parse_time(comment.created_at).timestamp() < cutoff:
            return "ignored", "claim is older than the freshness window; post a new one"
        lease = leases.get(task_ref)
        if lease is not None:
            if lease["holder_id"] == comment.author_id:
                return "redundant", f"you already hold {task_ref} (receipt {lease['receipt']})"
            return "denied", f"{task_ref} is held until {lease['expires_at']}"
        held = sum(1 for lease in leases.values() if lease["holder_id"] == comment.author_id)
        if held >= config["max_active_claims_per_account"]:
            return "denied", "account already holds the maximum number of active claims"
        leases[task_ref] = {
            "task": cmd.task,
            "revision": cmd.revision,
            "holder_id": comment.author_id,
            "holder_login": comment.author_login,
            "receipt": comment.comment_id,
            "requested_at": comment.created_at,
            "granted_at": now,
            "expires_at": add_minutes(now, config["lease_minutes"]),
        }
        state["events"].append(_event(now, "granted", leases[task_ref], f"claim {comment.comment_id}"))
        return "granted", f"lease expires at {leases[task_ref]['expires_at']}"

    # release
    lease = leases.get(task_ref)
    if lease is None or lease["receipt"] != cmd.receipt:
        return "rejected", f"receipt {cmd.receipt} is not the current lease on {task_ref}"
    if lease["holder_id"] != comment.author_id:
        return "rejected", "only the holder of the current receipt may release it"
    del leases[task_ref]
    state["events"].append(_event(now, "released", lease, f"release {comment.comment_id}"))
    return "released", f"{task_ref} is available again"


def _event(now: str, kind: str, lease: dict[str, Any], detail: str) -> dict[str, Any]:
    return {
        "at": now,
        "type": kind,
        "task": lease["task"],
        "revision": lease["revision"],
        "account_login": lease["holder_login"],
        "receipt": lease["receipt"],
        "detail": detail,
    }


def _brief(comment: Comment, outcome: str, reason: str) -> dict[str, Any]:
    return {
        "comment_id": comment.comment_id,
        "issue": comment.issue,
        "op": comment.command.op if comment.command else None,
        "decision": outcome,
        "reason": reason,
    }


def lease_view(state: dict[str, Any], task_ref: str, now: str | None = None) -> dict[str, Any] | None:
    """The recorded lease for a task revision, treated as expired if past its time."""
    lease = state.get("leases", {}).get(task_ref)
    if lease is None:
        return None
    if now is not None and parse_time(lease["expires_at"]) <= parse_time(now):
        return None
    return lease


__all__ = ["Batch", "Comment", "empty_state", "format_time", "lease_view", "reduce"]

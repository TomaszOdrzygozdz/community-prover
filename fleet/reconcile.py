"""One reconciliation pass: read state, read task threads, reduce, publish.

The only writer of the state branch. It runs from trusted default-branch code in
the ``reconcile`` workflow and never executes anything stored on the state branch:
it reads ``state.json`` as data and writes ``state.json`` + ``BOARD.md`` together in
one commit, advancing the branch by fast-forward only. If another run moved the
branch first, it rereads and recomputes from the winning head.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from . import board, ingest, snapshot
from .catalog import Catalog
from .github import GitHub
from .reducer import empty_state, reduce
from .util import dump_json, parse_time

STATE_FILE = "state.json"
BOARD_FILE = "BOARD.md"
BRANCH_README = """# fleet-state

Machine-owned branch. The `reconcile` workflow on the default branch is its only writer.
Nothing on this branch is ever executed. `state.json` is the confirmed claim record;
`BOARD.md` is generated from it.
"""


class StateStore(Protocol):
    def read(self) -> tuple[str | None, dict[str, Any] | None]:
        """Return ``(head, snapshot)``; ``(None, None)`` if the branch does not exist."""

    def write(self, files: dict[str, str], parent: str | None, message: str) -> bool:
        """Commit ``files`` on top of ``parent`` and fast-forward. False if the head moved."""


class GitHubStateStore:
    def __init__(self, gh: GitHub, branch: str):
        self.gh = gh
        self.branch = branch

    def read(self) -> tuple[str | None, dict[str, Any] | None]:
        head = self.gh.branch_head(self.branch)
        if head is None:
            return None, None
        text = self.gh.read_file(head, STATE_FILE)
        if text is None:
            raise RuntimeError(f"branch {self.branch} exists but has no {STATE_FILE}; refusing to guess")
        return head, json.loads(text)

    def write(self, files: dict[str, str], parent: str | None, message: str) -> bool:
        sha = self.gh.commit_files(files, parent, message)
        return self.gh.advance_branch(self.branch, sha, parent)


@dataclass
class Result:
    written: bool
    head: str | None
    attempts: int
    decisions: list[dict[str, Any]] = field(default_factory=list)
    report: ingest.IngestReport | None = None
    snapshot: dict[str, Any] | None = None


class ReconcileConflict(Exception):
    pass


def _material(state: dict[str, Any]) -> dict[str, Any]:
    # The clock and the rotation offset alone are not worth a commit: any pass that
    # actually read comments also moved a watermark, so rotation is persisted then.
    return {k: v for k, v in state.items() if k not in ("reconciled_at", "rotation")}


def run(
    gh: GitHub,
    store: StateStore,
    catalog: Catalog,
    clock: Callable[[], str],
    default_branch: str,
    catalog_commit: str | None,
    max_attempts: int = 5,
    dry_run: bool = False,
) -> Result:
    heartbeat = 60  # minutes: write at least this often even when nothing changed
    for attempt in range(1, max_attempts + 1):
        head, old_snapshot = store.read()
        old_state = old_snapshot["state"] if old_snapshot else empty_state()
        batches, report = ingest.collect(gh, catalog, old_state)
        now = clock()
        new_state, decisions = reduce(old_state, batches, catalog, now)
        new_state["rotation"] = report.next_rotation
        snap = snapshot.build(new_state, catalog, gh.repo, default_branch, catalog_commit)
        files = {STATE_FILE: dump_json(snap), BOARD_FILE: board.render(snap), "README.md": BRANCH_README}

        unchanged = (
            old_snapshot is not None
            and _material(old_state) == _material(new_state)
            and old_snapshot.get("catalog_commit") == catalog_commit
            and old_state.get("reconciled_at")
            and (parse_time(now) - parse_time(old_state["reconciled_at"])).total_seconds() < heartbeat * 60
        )
        if dry_run or unchanged:
            return Result(False, head, attempt, decisions, report, snap)
        granted = sum(1 for d in decisions if d["decision"] == "granted")
        message = f"reconcile {now}: {len(decisions)} decisions, {granted} granted"
        if store.write(files, head, message):
            return Result(True, head, attempt, decisions, report, snap)
        # Lost a race with another writer: start again from the new head.
    raise ReconcileConflict(f"state branch kept moving; gave up after {max_attempts} attempts")

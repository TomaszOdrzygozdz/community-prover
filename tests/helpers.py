"""Shared fixtures: deterministic identities, clock and a starting catalog on disk."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fleet import commands, scenario
from fleet.catalog import load_catalog
from fleet.reducer import Comment
from fleet.util import add_minutes, dump_json, write_text

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "demo"
IDS = {
    k: (v["login"], v["id"])
    for k, v in json.loads((FIXTURES / "identities.json").read_text()).items()
    if not k.startswith("_")
}
REPO = "example-org/math-fleet-demo"
PROPOSAL_URL = f"https://github.com/{REPO}/issues/1"
T0 = "2026-01-05T09:00:00Z"
PROOF_ISSUE, COUNTER_ISSUE = 2, 3


def at(minutes: int) -> str:
    """Fixture clock: T0 + minutes."""
    return add_minutes(T0, minutes)


def write_start_catalog(root: Path, config: dict | None = None) -> None:
    mission = json.loads((FIXTURES / "mission.json").read_text())
    if config:
        mission["config"] = config
    write_text(root / "mission" / "mission.json", dump_json(mission))
    write_text(root / "mission" / "targets" / "EULER.json", dump_json(scenario.primary_target()))
    write_text(
        root / "mission" / "targets" / "EULER-NC.json", dump_json(scenario.variant_target(PROPOSAL_URL))
    )
    for task_id, task in scenario.tasks(PROPOSAL_URL, PROOF_ISSUE, COUNTER_ISSUE).items():
        write_text(root / "mission" / "tasks" / f"{task_id}.json", dump_json(task))
    write_text(root / "research" / "PROGRESS.md", (FIXTURES / "PROGRESS.start.md").read_text())


def edit_json(path: Path, mutate) -> None:
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(dump_json(data))


def cmt(comment_id: int, issue: int, who: str, body: str, created_at: str, **kw) -> Comment:
    login, user_id = IDS[who] if who in IDS else (None, None)
    return Comment(
        comment_id=comment_id,
        issue=issue,
        created_at=created_at,
        author_id=user_id,
        author_login=login,
        command=commands.parse(body),
        cursor=f"cur:{comment_id}",
        **kw,
    )


class CatalogCase(unittest.TestCase):
    """A test case with a fresh starting catalog in a temporary directory."""

    config: dict | None = None

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="fleet-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        write_start_catalog(self.root, self.config)

    def catalog(self):
        return load_catalog(self.root)

    def task_path(self, task_id: str) -> Path:
        return self.root / "mission" / "tasks" / f"{task_id}.json"

    def revise_task(self, task_id: str, reason: str = "deliverable changed") -> None:
        """Retire the current revision of a task and add v(n+1) with the same thread."""

        def mutate(task):
            current = next(r for r in task["revisions"] if r["revision"] == task["current"])
            current["status"] = "retired"
            current["retired_reason"] = reason
            new = dict(current, status="active", deliverable=current["deliverable"] + " (revised)")
            new.pop("retired_reason")
            new["revision"] = f"v{int(task['current'][1:]) + 1}"
            task["revisions"].append(new)
            task["current"] = new["revision"]

        edit_json(self.task_path(task_id), mutate)

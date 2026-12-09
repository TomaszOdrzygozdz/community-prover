"""``fleet seed-demo``: seed the demonstration's *starting situation* in a sandbox repository.

Idempotent: issues are found again by a hidden marker in their body (only issues
opened by the authenticated maintainer count), so a re-run reuses them. The
catalog files are written with the real issue numbers and URLs into the local
checkout, for the maintainer to commit through a reviewed pull request. Nothing
historical is invented: no contributors, claims, results or approvals.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import progress, scenario
from .catalog import load_catalog
from .util import dump_json, write_text

LABELS = {
    "proposal": ("0e8a16", "A suggestion, paper, question or idea for the project"),
    "task": ("1d76db", "Thread of a curated task: /claim and /release are read here"),
    "result": ("5319e7", "A research result posted outside a task thread"),
    "demonstration": ("fbca04", "Part of the Euler-trail demonstration, not an open problem"),
    "promoted": ("0052cc", "Proposal turned into curated tasks by a digest"),
    "volunteer-pick": ("c2e0c6", "A volunteer asks the coordinator to look at this proposal"),
    "duplicate": ("cfd3d7", "Duplicate of another proposal"),
    "declined": ("eeeeee", "Not taken up; the digest says why"),
    "report": ("b60205", "Report abuse or a problem to the steward"),
}


def ensure_labels(gh) -> None:
    for name, (color, description) in LABELS.items():
        gh.ensure_label(name, color, description)


def _find_marked(issues: list[dict[str, Any]], marker: str) -> dict[str, Any] | None:
    for issue in issues:
        if marker in (issue.get("body") or ""):
            return issue
    return None


def run(gh, root: Path) -> dict[str, Any]:
    me = gh.viewer()
    info = gh.repository()
    branch = info["default_branch"]
    ensure_labels(gh)
    mine = gh.list_issues("demonstration", state="all", creator=me["login"])
    issues: dict[str, dict[str, Any]] = {}

    def find_or_create(key: str, marker: str, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        found = _find_marked(mine, marker)
        if found is None:
            found = gh.create_issue(title, body, labels)
            issues[key] = {"number": found["number"], "url": found["html_url"], "reused": False}
        else:
            issues[key] = {"number": found["number"], "url": found["html_url"], "reused": True}
        return found

    proposal = find_or_create(
        "proposal",
        "<!-- fleet-seed: demo-proposal -->",
        scenario.PROPOSAL_TITLE,
        scenario.proposal_body(me["login"]),
        ["proposal", "demonstration", "promoted"],
    )
    proposal_url = proposal["html_url"]
    # Two placeholders first so both numbers are known, then the real bodies are in the catalog files.
    draft = scenario.tasks(proposal_url, 0, 0)
    numbers = {}
    for task_id in (scenario.PROOF_TASK, scenario.COUNTER_TASK):
        body = scenario.task_issue_body(task_id, draft[task_id], gh.repo, branch, me["login"])
        found = find_or_create(
            task_id,
            f"<!-- fleet-seed: {task_id} -->",
            scenario.task_title(task_id, draft[task_id]),
            body,
            ["task", "demonstration"],
        )
        numbers[task_id] = found["number"]

    task_records = scenario.tasks(proposal_url, numbers[scenario.PROOF_TASK], numbers[scenario.COUNTER_TASK])
    date = str(proposal["created_at"])[:10]
    files = {
        root / "mission" / "targets" / f"{scenario.PRIMARY}.json": dump_json(scenario.primary_target()),
        root / "mission" / "targets" / f"{scenario.VARIANT}.json": dump_json(
            scenario.variant_target(proposal_url)
        ),
        root / "research" / "digests" / "D-0001.md": scenario.digest(
            proposal_url, numbers[scenario.PROOF_TASK], numbers[scenario.COUNTER_TASK], me["login"], date
        ),
        root / "research" / "digests" / "triage.json": dump_json(
            scenario.triage_state(proposal["number"], "D-0001")
        ),
    }
    for task_id, record in task_records.items():
        files[root / "mission" / "tasks" / f"{task_id}.json"] = dump_json(record)
    changed = [str(path) for path, text in files.items() if write_text(path, text)]

    progress_path = root / "research" / "PROGRESS.md"
    if progress_path.exists():
        _, regenerated = progress.render_file(load_catalog(root), progress_path)
        if write_text(progress_path, regenerated):
            changed.append(str(progress_path))
    return {"repo": gh.repo, "issues": issues, "changed": changed, "seeded_by": me["login"]}

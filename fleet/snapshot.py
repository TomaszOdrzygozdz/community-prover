"""The published snapshot: reducer state plus a view of the catalog it was computed against.

``state.json`` on the state branch holds exactly this object. The board
(``BOARD.md``), ``fleet status`` and ``fleet list`` are all computed from it,
so the browser and the CLI always agree.
"""

from __future__ import annotations

import re
from typing import Any

from .catalog import Catalog
from .util import parse_time, ref, split_ref

_COMMENT_IN_URL = re.compile(r"issuecomment-(\d+)")


def issue_url(repo: str, number: int) -> str:
    return f"https://github.com/{repo}/issues/{number}"


def comment_url(repo: str, issue: int, comment_id: int | str) -> str:
    return f"{issue_url(repo, issue)}#issuecomment-{comment_id}"


def build(
    state: dict[str, Any],
    catalog: Catalog,
    repo: str,
    default_branch: str,
    catalog_commit: str | None,
) -> dict[str, Any]:
    leases = state.get("leases", {})
    tasks = []
    for task_id, task in sorted(catalog.tasks.items()):
        rev = catalog.revision_of(task, task["current"])
        task_ref = ref(task_id, rev["revision"])
        target_id, _ = split_ref(rev["target"])
        lease = leases.get(task_ref)
        if rev["status"] == "retired":
            work = "retired"
        elif lease is not None:
            work = "claimed"
        else:
            work = "available"
        tasks.append(
            {
                "id": task_id,
                "title": task["title"],
                "revision": rev["revision"],
                "older_revisions": [
                    r["revision"] for r in task["revisions"] if r["revision"] != rev["revision"]
                ],
                "kind": rev["kind"],
                "target": rev["target"],
                "target_title": catalog.targets[target_id]["title"],
                "deliverable": rev["deliverable"],
                "issue": rev["issue"],
                "issue_url": issue_url(repo, rev["issue"]),
                "proposal": rev.get("proposal"),
                "related": rev.get("related", []),
                "work_status": work,
                "activated_at": state.get("activations", {}).get(task_ref),
                "lease": lease,
            }
        )

    targets = []
    for target_id, target in sorted(catalog.targets.items()):
        for rev in target["revisions"]:
            target_ref = ref(target_id, rev["revision"])
            status = catalog.math_status(target_ref)
            targets.append(
                {
                    "ref": target_ref,
                    "title": target["title"],
                    "role": target["role"],
                    "parent": target.get("parent"),
                    "current": target["current"] == rev["revision"],
                    "statement": rev["statement"],
                    "assumptions": rev["assumptions"],
                    "math_status": status["status"],
                    "evidence": status["evidence"],
                }
            )

    incorporated = set()
    for artifact in catalog.artifacts.values():
        for rev in artifact["revisions"]:
            match = _COMMENT_IN_URL.search(rev.get("source", ""))
            if match:
                incorporated.add(match.group(1))
    awaiting = []
    for comment_id, sub in sorted(state.get("submissions", {}).items(), key=lambda kv: kv[1]["created_at"]):
        if comment_id not in incorporated:
            awaiting.append(
                {**sub, "comment_id": int(comment_id), "url": comment_url(repo, sub["issue"], comment_id)}
            )

    reviews = []
    for review_id, review in sorted(catalog.reviews.items()):
        art_id, art_rev = split_ref(review["artifact"])
        artifact = catalog.artifacts[art_id]
        rev = catalog.revision_of(artifact, art_rev)
        reviews.append(
            {
                "id": review_id,
                "artifact": review["artifact"],
                "artifact_kind": rev["kind"],
                "artifact_target": rev["target"],
                "contributor": rev["contributor"]["login"],
                "reviewer": review["reviewer"]["login"],
                "decision": review["decision"],
                "effect": review.get("effect"),
                "current_revision": artifact["current"] == art_rev,
                "date": review["date"],
            }
        )

    return {
        "schema": 1,
        "repo": repo,
        "default_branch": default_branch,
        "catalog_commit": catalog_commit,
        "reconciled_at": state.get("reconciled_at"),
        "mission": {
            "id": catalog.mission["id"],
            "title": catalog.mission["title"],
            "kind": catalog.mission["kind"],
        },
        "config": {
            k: catalog.config[k]
            for k in ("lease_minutes", "max_active_claims_per_account", "claim_freshness_minutes")
        },
        "tasks": tasks,
        "targets": targets,
        "awaiting_review": awaiting,
        "reviews": reviews,
        "flags": catalog.flagged_work(),
        "state": state,
    }


# ---------------------------------------------------------------------------
# Queries shared by the CLI and tests.
# ---------------------------------------------------------------------------
def find_task(snapshot: dict[str, Any], task_id: str) -> dict[str, Any] | None:
    return next((t for t in snapshot["tasks"] if t["id"] == task_id), None)


def task_status(snapshot: dict[str, Any], task_id: str, now: str) -> dict[str, Any] | None:
    task = find_task(snapshot, task_id)
    if task is None:
        return None
    view = dict(task)
    lease = task.get("lease")
    if lease and parse_time(lease["expires_at"]) <= parse_time(now):
        view["work_status"] = "available"
        view["note"] = "the lease has expired; the next reconciliation will record it"
    view["reconciled_at"] = snapshot["reconciled_at"]
    view["recent_requests"] = [
        {
            "comment_id": int(cid),
            **{k: r[k] for k in ("op", "author_login", "decision", "reason", "created_at")},
        }
        for cid, r in sorted(
            snapshot["state"].get("requests", {}).items(), key=lambda kv: kv[1]["created_at"]
        )
        if r.get("task") == task_id
    ][-10:]
    return view


def request_status(snapshot: dict[str, Any], comment_id: int) -> dict[str, Any]:
    record = snapshot["state"].get("requests", {}).get(str(comment_id))
    if record is None:
        return {
            "comment_id": comment_id,
            "decision": "pending",
            "reason": f"not yet reconciled (last pass {snapshot['reconciled_at']})",
        }
    return {"comment_id": comment_id, **record}


def list_tasks(
    snapshot: dict[str, Any], role: str | None = None, include_retired: bool = False
) -> list[dict]:
    out = []
    for task in snapshot["tasks"]:
        if role and task["kind"] != role:
            continue
        if task["work_status"] == "retired" and not include_retired:
            continue
        out.append(task)
    return out

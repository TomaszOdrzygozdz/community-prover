"""The reviewed research catalog on the default branch.

Files (all JSON, one record per file, every revision kept inside the record):

    mission/mission.json            mission, stewards, configuration
    mission/targets/<ID>.json       target propositions (primary statement and variants)
    mission/tasks/<T-NNN>.json      curated tasks; each revision pins a target revision
    research/artifacts/<A-NNNN>.json  research artifacts (findings, counterexamples, ...)
    research/reviews/<R-NNNN>.json  steward reviews of exact artifact revisions

Only this module decides what the catalog *means*: which task revision is current,
which target revisions are refuted or proved (informally, by review), and which work
must be re-reviewed because a premise changed. Work status (claims) lives elsewhere,
on the state branch, and never influences mathematical status.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .util import (
    ARTIFACT_ID,
    LOGIN,
    REVIEW_ID,
    REVISION,
    TARGET_ID,
    TASK_ID,
    parse_time,
    read_json,
    ref,
    split_ref,
)

TASK_KINDS = ("proof", "counterexample", "literature", "computation", "exposition", "review")
ARTIFACT_KINDS = (
    "partial-result",
    "failed-approach",
    "counterexample",
    "proof",
    "citation",
    "exposition",
    "figure",
)
TARGET_ROLES = ("primary", "variant")
TARGET_STANDING = ("known-result", "conjecture", "question")
REVIEW_DECISIONS = ("accept", "reject", "needs-work")
REVIEW_EFFECTS = (None, "refutes", "establishes")

DEFAULT_CONFIG: dict[str, Any] = {
    "state_branch": "fleet-state",
    "lease_minutes": 120,
    "max_active_claims_per_account": 1,
    "claim_freshness_minutes": 1440,
    "page_size": 50,
    "max_comments_per_thread_per_run": 100,
    "max_api_calls_per_run": 60,
    "max_events_kept": 500,
    "submit_max_bytes": 60000,
    "claim_poll_interval_seconds": 60,
    "claim_poll_min_interval_seconds": 30,
    "claim_wait_max_seconds": 1800,
    "coordinator_max_suggestions_per_session": 10,
    "coordinator_max_tasks_per_digest": 3,
}


class CatalogError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("invalid catalog:\n  " + "\n  ".join(errors))
        self.errors = errors


@dataclass
class Catalog:
    root: Path
    mission: dict[str, Any]
    targets: dict[str, dict[str, Any]] = field(default_factory=dict)
    tasks: dict[str, dict[str, Any]] = field(default_factory=dict)
    artifacts: dict[str, dict[str, Any]] = field(default_factory=dict)
    reviews: dict[str, dict[str, Any]] = field(default_factory=dict)

    # -- configuration -----------------------------------------------------
    @property
    def config(self) -> dict[str, Any]:
        merged = dict(DEFAULT_CONFIG)
        merged.update(self.mission.get("config") or {})
        return merged

    @property
    def steward_ids(self) -> set[int]:
        return {s.get("id") for s in self.mission.get("stewards", []) if isinstance(s, dict)}

    @property
    def reviewer_ids(self) -> set[int]:
        extra = {r.get("id") for r in self.mission.get("reviewers", []) if isinstance(r, dict)}
        return self.steward_ids | extra

    # -- revision lookup ---------------------------------------------------
    @staticmethod
    def revision_of(record: dict[str, Any], revision: str) -> dict[str, Any] | None:
        for rev in record.get("revisions", []):
            if rev.get("revision") == revision:
                return rev
        return None

    def current_task_revision(self, task_id: str) -> dict[str, Any] | None:
        task = self.tasks.get(task_id)
        if task is None:
            return None
        return self.revision_of(task, task["current"])

    def active_task_revisions(self) -> dict[str, dict[str, Any]]:
        """``{"T-002@v1": revision}`` for every task whose current revision is active."""
        out = {}
        for task_id, task in sorted(self.tasks.items()):
            rev = self.revision_of(task, task["current"])
            if rev is not None and rev["status"] == "active":
                out[ref(task_id, rev["revision"])] = rev
        return out

    def task_threads(self) -> dict[int, str]:
        """Issue number -> task ID for every active task. These are the only polled threads."""
        return {
            rev["issue"]: split_ref(task_ref)[0] for task_ref, rev in self.active_task_revisions().items()
        }

    # -- mathematical status (derived, never stored) ------------------------
    def accepted_effects(self) -> dict[str, list[dict[str, Any]]]:
        """Target ref -> accepted reviews with an effect on the *current* artifact revision."""
        effects: dict[str, list[dict[str, Any]]] = {}
        for review_id, review in sorted(self.reviews.items()):
            if review["decision"] != "accept" or review.get("effect") is None:
                continue
            art_id, art_rev = split_ref(review["artifact"])
            artifact = self.artifacts.get(art_id)
            if artifact is None or artifact["current"] != art_rev:
                continue  # a changed artifact needs a review of its new revision
            rev = self.revision_of(artifact, art_rev)
            if rev is None:
                continue
            effects.setdefault(rev["target"], []).append(
                {"review": review_id, "artifact": review["artifact"], "effect": review["effect"]}
            )
        return effects

    def math_status(self, target_ref: str) -> dict[str, Any]:
        """Informal mathematical status of one target revision.

        Only accepted steward reviews on the default branch move a statement to
        ``refuted`` or ``proved-informal``. Claims, votes and finished tasks never do.
        """
        target_id, revision = split_ref(target_ref)
        target = self.targets[target_id]
        rev = self.revision_of(target, revision)
        found = self.accepted_effects().get(target_ref, [])
        refuting = [e for e in found if e["effect"] == "refutes"]
        proving = [e for e in found if e["effect"] == "establishes"]
        if refuting and proving:
            status = "conflict"
        elif refuting:
            status = "refuted"
        elif proving:
            status = "proved-informal"
        else:
            status = rev["standing"] if rev else "unknown"
        return {"target": target_ref, "status": status, "evidence": refuting + proving}

    def flagged_work(self) -> list[dict[str, str]]:
        """Artifacts and tasks whose premise changed after they were written."""
        flags = []
        for art_id, artifact in sorted(self.artifacts.items()):
            rev = self.revision_of(artifact, artifact["current"])
            if rev is None:
                continue
            target_id, target_rev = split_ref(rev["target"])
            target = self.targets.get(target_id)
            if target and target["current"] != target_rev:
                flags.append(
                    {
                        "record": ref(art_id, rev["revision"]),
                        "reason": f"target {target_id} is now at {target['current']}",
                    }
                )
            if rev.get("task"):
                task_id, task_rev = split_ref(rev["task"])
                task = self.tasks.get(task_id)
                task_rev_record = self.revision_of(task, task_rev) if task else None
                if task_rev_record and task_rev_record["status"] == "retired" and task["current"] != task_rev:
                    flags.append(
                        {
                            "record": ref(art_id, rev["revision"]),
                            "reason": f"task {task_id} {task_rev} was retired in favour of {task['current']}",
                        }
                    )
        return flags


# ---------------------------------------------------------------------------
# Loading.
# ---------------------------------------------------------------------------
def _load_dir(directory: Path, errors: list[str]) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not directory.is_dir():
        return records
    for path in sorted(directory.glob("*.json")):
        try:
            data = read_json(path)
        except (OSError, ValueError) as exc:
            errors.append(f"{path}: unreadable JSON ({exc})")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            errors.append(f"{path}: expected an object with a string 'id'")
            continue
        if path.stem != data["id"]:
            errors.append(f"{path}: file name must equal the record id {data['id']!r}")
            continue
        records[data["id"]] = data
    return records


def load_catalog(root: Path, validate: bool = True) -> Catalog:
    """Load the catalog under ``root`` (a checkout of the default branch)."""
    errors: list[str] = []
    mission_path = root / "mission" / "mission.json"
    try:
        mission = read_json(mission_path)
    except (OSError, ValueError) as exc:
        raise CatalogError([f"{mission_path}: {exc}"]) from exc
    catalog = Catalog(
        root=root,
        mission=mission,
        targets=_load_dir(root / "mission" / "targets", errors),
        tasks=_load_dir(root / "mission" / "tasks", errors),
        artifacts=_load_dir(root / "research" / "artifacts", errors),
        reviews=_load_dir(root / "research" / "reviews", errors),
    )
    if validate:
        errors.extend(validate_catalog(catalog))
    if errors:
        raise CatalogError(errors)
    return catalog


# ---------------------------------------------------------------------------
# Validation: field types and references. Run in CI on every pull request.
# ---------------------------------------------------------------------------
class _Checker:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def fail(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def str_field(self, where: str, obj: dict, key: str, optional: bool = False, limit: int = 5000) -> None:
        value = obj.get(key)
        if value is None and optional:
            return
        if not isinstance(value, str) or not value.strip():
            self.fail(where, f"'{key}' must be a non-empty string")
        elif len(value) > limit:
            self.fail(where, f"'{key}' is longer than {limit} characters")

    def str_list(self, where: str, obj: dict, key: str, optional: bool = False) -> None:
        value = obj.get(key)
        if value is None and optional:
            return
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            self.fail(where, f"'{key}' must be a list of non-empty strings")

    def account(self, where: str, obj: dict, key: str) -> None:
        value = obj.get(key)
        if not (
            isinstance(value, dict)
            and isinstance(value.get("login"), str)
            and LOGIN.match(value["login"])
            and isinstance(value.get("id"), int)
            and not isinstance(value.get("id"), bool)
            and value["id"] > 0
        ):
            self.fail(where, f"'{key}' must be {{'login': <GitHub login>, 'id': <numeric account id>}}")

    def time_field(self, where: str, obj: dict, key: str, optional: bool = False) -> None:
        value = obj.get(key)
        if value is None and optional:
            return
        try:
            parse_time(value)
        except (TypeError, ValueError):
            self.fail(where, f"'{key}' must be an ISO-8601 UTC time")

    def revisions(self, where: str, record: dict) -> list[dict]:
        revs = record.get("revisions")
        if not isinstance(revs, list) or not revs or not all(isinstance(r, dict) for r in revs):
            self.fail(where, "'revisions' must be a non-empty list of objects")
            return []
        names = [r.get("revision") for r in revs]
        for name in names:
            if not isinstance(name, str) or not REVISION.match(name):
                self.fail(where, f"bad revision name {name!r} (expected v1, v2, ...)")
        if len(set(names)) != len(names):
            self.fail(where, "duplicate revision names")
        if record.get("current") not in names:
            self.fail(where, f"'current' ({record.get('current')!r}) is not one of the revisions")
        return revs


def _is_ref(text: object, id_pattern) -> bool:
    if not isinstance(text, str):
        return False
    try:
        record_id, _ = split_ref(text)
    except ValueError:
        return False
    return bool(id_pattern.match(record_id))


def validate_catalog(catalog: Catalog) -> list[str]:
    c = _Checker()
    m = catalog.mission
    where = "mission/mission.json"
    if m.get("schema") != 1:
        c.fail(where, "'schema' must be 1")
    c.str_field(where, m, "id")
    c.str_field(where, m, "title")
    c.str_field(where, m, "summary")
    if m.get("kind") not in ("demonstration", "research"):
        c.fail(where, "'kind' must be 'demonstration' or 'research'")
    stewards = m.get("stewards")
    if not isinstance(stewards, list) or not stewards:
        c.fail(where, "'stewards' must name at least one human steward")
    else:
        for i, steward in enumerate(stewards):
            c.account(f"{where} stewards[{i}]", {"s": steward}, "s")
    for i, reviewer in enumerate(m.get("reviewers", [])):
        c.account(f"{where} reviewers[{i}]", {"r": reviewer}, "r")
    config = m.get("config", {})
    if not isinstance(config, dict):
        c.fail(where, "'config' must be an object")
    else:
        for key, value in config.items():
            if key not in DEFAULT_CONFIG:
                c.fail(where, f"unknown config key {key!r}")
            elif type(value) is not type(DEFAULT_CONFIG[key]):
                c.fail(where, f"config {key!r} must be {type(DEFAULT_CONFIG[key]).__name__}")
    for target_id in m.get("primary_targets", []):
        if target_id not in catalog.targets:
            c.fail(where, f"primary target {target_id!r} does not exist")

    # Targets -------------------------------------------------------------
    for target_id, target in catalog.targets.items():
        where = f"mission/targets/{target_id}.json"
        if not TARGET_ID.match(target_id):
            c.fail(where, "target id must be upper-case letters, digits and dashes")
        c.str_field(where, target, "title", limit=200)
        if target.get("role") not in TARGET_ROLES:
            c.fail(where, f"'role' must be one of {TARGET_ROLES}")
        parent = target.get("parent")
        if target.get("role") == "variant":
            if not _is_ref(parent, TARGET_ID):
                c.fail(where, "a variant needs 'parent' = 'TARGET@vN'")
            else:
                pid, prev = split_ref(parent)
                if pid not in catalog.targets or not catalog.revision_of(catalog.targets[pid], prev):
                    c.fail(where, f"parent {parent} does not exist")
        elif parent is not None:
            c.fail(where, "only variants have a parent")
        c.str_field(where, target, "proposal", optional=True)
        revs = c.revisions(where, target)
        names = [r.get("revision") for r in revs]
        for rev in revs:
            w = f"{where} {rev.get('revision')}"
            c.str_field(w, rev, "statement")
            if rev.get("standing") not in TARGET_STANDING:
                c.fail(w, f"'standing' must be one of {TARGET_STANDING}")
            defs = rev.get("definitions")
            if not isinstance(defs, list) or not all(
                isinstance(d, dict) and isinstance(d.get("term"), str) and isinstance(d.get("meaning"), str)
                for d in defs
            ):
                c.fail(w, "'definitions' must be a list of {term, meaning}")
            c.str_list(w, rev, "assumptions")
            c.str_list(w, rev, "sources")
            prev = rev.get("previous")
            if prev is not None and prev not in names:
                c.fail(w, f"'previous' {prev!r} is not a revision of this target")

    # Tasks ----------------------------------------------------------------
    issues_seen: dict[int, str] = {}
    for task_id, task in catalog.tasks.items():
        where = f"mission/tasks/{task_id}.json"
        if not TASK_ID.match(task_id):
            c.fail(where, "task id must look like T-001")
        c.str_field(where, task, "title", limit=200)
        revs = c.revisions(where, task)
        for rev in revs:
            w = f"{where} {rev.get('revision')}"
            status = rev.get("status")
            if status not in ("active", "retired"):
                c.fail(w, "'status' must be 'active' or 'retired'")
            if status == "active" and rev.get("revision") != task.get("current"):
                c.fail(w, "only the current revision may be active (keep one current revision per task)")
            if status == "retired":
                c.str_field(w, rev, "retired_reason")
            if not _is_ref(rev.get("target"), TARGET_ID):
                c.fail(w, "'target' must be 'TARGET@vN'")
            else:
                tid, trev = split_ref(rev["target"])
                target = catalog.targets.get(tid)
                if target is None or catalog.revision_of(target, trev) is None:
                    c.fail(w, f"target {rev['target']} does not exist")
                elif status == "active" and target["current"] != trev:
                    c.fail(
                        w,
                        f"active task pins {rev['target']} but {tid} is now at {target['current']}: "
                        "retire this task revision or add a new one",
                    )
            issue = rev.get("issue")
            if not isinstance(issue, int) or isinstance(issue, bool) or issue <= 0:
                c.fail(w, "'issue' must be the positive number of the task's discussion issue")
            elif status == "active":
                if issue in issues_seen and issues_seen[issue] != task_id:
                    c.fail(
                        w,
                        f"issue #{issue} is already the thread of {issues_seen[issue]}; "
                        "give separate tasks separate threads",
                    )
                issues_seen[issue] = task_id
            c.str_field(w, rev, "proposal", optional=True)
            if rev.get("kind") not in TASK_KINDS:
                c.fail(w, f"'kind' must be one of {TASK_KINDS}")
            c.str_field(w, rev, "deliverable")
            related = rev.get("related", [])
            if not isinstance(related, list):
                c.fail(w, "'related' must be a list of task ids")
            else:
                for other in related:
                    if other not in catalog.tasks:
                        c.fail(w, f"related task {other!r} does not exist")
            c.time_field(w, rev, "activated_at", optional=True)

    # Artifacts -----------------------------------------------------------
    for art_id, artifact in catalog.artifacts.items():
        where = f"research/artifacts/{art_id}.json"
        if not ARTIFACT_ID.match(art_id):
            c.fail(where, "artifact id must look like A-0001")
        for rev in c.revisions(where, artifact):
            w = f"{where} {rev.get('revision')}"
            if not _is_ref(rev.get("target"), TARGET_ID):
                c.fail(w, "'target' must be 'TARGET@vN'")
            else:
                tid, trev = split_ref(rev["target"])
                if tid not in catalog.targets or not catalog.revision_of(catalog.targets[tid], trev):
                    c.fail(w, f"target {rev['target']} does not exist")
            if rev.get("task") is not None:
                if not _is_ref(rev.get("task"), TASK_ID):
                    c.fail(w, "'task' must be 'T-NNN@vN' or null")
                else:
                    task_id, task_rev = split_ref(rev["task"])
                    task = catalog.tasks.get(task_id)
                    if task is None or not catalog.revision_of(task, task_rev):
                        c.fail(w, f"task {rev['task']} does not exist")
            c.account(w, rev, "contributor")
            c.str_field(w, rev, "agent", optional=True, limit=100)
            if rev.get("kind") not in ARTIFACT_KINDS:
                c.fail(w, f"'kind' must be one of {ARTIFACT_KINDS}")
            c.str_field(w, rev, "claim")
            c.str_list(w, rev, "assumptions")
            c.str_list(w, rev, "evidence")
            c.str_field(w, rev, "gaps")
            c.str_field(w, rev, "source")
            c.time_field(w, rev, "submitted_at")
            body = rev.get("body")
            if body is not None:
                if not isinstance(body, str) or ".." in body or body.startswith("/"):
                    c.fail(w, "'body' must be a relative path inside research/")
                elif not (catalog.root / "research" / body).is_file():
                    c.fail(w, f"body file research/{body} is missing")

    # Reviews -------------------------------------------------------------
    for review_id, review in catalog.reviews.items():
        where = f"research/reviews/{review_id}.json"
        if not REVIEW_ID.match(review_id):
            c.fail(where, "review id must look like R-0001")
        c.account(where, review, "reviewer")
        if review.get("decision") not in REVIEW_DECISIONS:
            c.fail(where, f"'decision' must be one of {REVIEW_DECISIONS}")
        effect = review.get("effect")
        if effect not in REVIEW_EFFECTS:
            c.fail(where, "'effect' must be null, 'refutes' or 'establishes'")
        c.str_field(where, review, "rationale")
        c.time_field(where, review, "date")
        if not _is_ref(review.get("artifact"), ARTIFACT_ID):
            c.fail(where, "'artifact' must be 'A-NNNN@vN'")
            continue
        art_id, art_rev = split_ref(review["artifact"])
        artifact = catalog.artifacts.get(art_id)
        rev = catalog.revision_of(artifact, art_rev) if artifact else None
        if rev is None:
            c.fail(where, f"reviewed artifact {review['artifact']} does not exist")
            continue
        reviewer_id = (review.get("reviewer") or {}).get("id")
        if reviewer_id not in catalog.reviewer_ids:
            c.fail(where, "the reviewer is not a steward or listed reviewer of this mission")
        if effect is not None:
            if review.get("decision") != "accept":
                c.fail(where, "an effect is only recorded by an 'accept' decision")
            needed = {"refutes": "counterexample", "establishes": "proof"}[effect]
            if rev.get("kind") != needed:
                c.fail(where, f"effect {effect!r} requires a {needed!r} artifact")
            if reviewer_id == (rev.get("contributor") or {}).get("id"):
                c.fail(where, "a status-changing review needs an independent reviewer (not the contributor)")
    return c.errors

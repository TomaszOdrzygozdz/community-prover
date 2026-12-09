"""Write catalog records for stewards: incorporate a posted result, record a review.

These helpers only *draft files* in a checkout. The change takes effect when a
steward commits it to the default branch through a reviewed pull request.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import submission
from .catalog import Catalog
from .util import ARTIFACT_ID, REVIEW_ID, dump_json, format_time, parse_time, ref, split_ref, write_text


class RecordError(ValueError):
    pass


def _next_id(directory: Path, prefix: str, pattern: re.Pattern) -> str:
    numbers = [int(p.stem[2:]) for p in directory.glob(f"{prefix}-*.json") if pattern.match(p.stem)]
    return f"{prefix}-{(max(numbers) + 1 if numbers else 1):04d}"


def _split_list(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r";|\s+\|\s+", text) if p.strip()]
    return parts or [text.strip()]


def incorporate(catalog: Catalog, comment: dict[str, Any]) -> tuple[str, list[Path]]:
    """Turn a structured result comment (REST shape) into a research artifact.

    The artifact keeps the original author, the comment link and the declared
    agent/client. Returns ``(artifact_ref, written_paths)``.
    """
    fields = submission.parse(comment.get("body"))
    if fields is None:
        raise RecordError("the comment is not a structured research result (see the template)")
    task_id, task_rev = fields["task_id"], fields["task_revision"]
    task = catalog.tasks.get(task_id)
    rev = catalog.revision_of(task, task_rev) if task else None
    if rev is None:
        raise RecordError(f"the result names {task_id} {task_rev}, which is not in the catalog")
    source = comment["html_url"]
    for art_id, artifact in catalog.artifacts.items():
        if any(r.get("source") == source for r in artifact["revisions"]):
            raise RecordError(f"this comment is already incorporated as {art_id}")
    if (comment.get("user") or {}).get("id") is None:
        raise RecordError("the comment has no author account")

    root = catalog.root
    art_dir = root / "research" / "artifacts"
    art_id = _next_id(art_dir, "A", ARTIFACT_ID)
    body_rel = f"artifacts/{art_id}.v1.md"
    evidence = [source] + [e for e in _split_list(fields["Evidence"]) if e != source]
    record = {
        "id": art_id,
        "current": "v1",
        "revisions": [
            {
                "revision": "v1",
                "target": rev["target"],
                "task": ref(task_id, task_rev),
                "contributor": {"login": comment["user"]["login"], "id": comment["user"]["id"]},
                "agent": fields.get("Agent/client") or None,
                "kind": fields["Kind"],
                "claim": fields["Claim or finding"],
                "assumptions": _split_list(fields["Assumptions"]),
                "evidence": evidence,
                "gaps": fields["Remaining gaps"],
                "source": source,
                "submitted_at": format_time(parse_time(comment["created_at"])),
                "body": body_rel,
            }
        ],
    }
    header = (
        f"<!-- Incorporated from {source} -->\n"
        f"_Originally posted by `{comment['user']['login']}` on {record['revisions'][0]['submitted_at']} "
        f"in the thread of {task_id} {task_rev}: <{source}>_\n\n"
    )
    paths = [art_dir / f"{art_id}.json", root / "research" / body_rel]
    write_text(paths[0], dump_json(record))
    write_text(paths[1], header + comment["body"].rstrip() + "\n")
    return ref(art_id, "v1"), paths


def review(
    catalog: Catalog,
    artifact_ref: str,
    reviewer: dict[str, Any],
    decision: str,
    rationale: str,
    effect: str | None,
    date: str,
) -> tuple[str, Path]:
    art_id, art_rev = split_ref(artifact_ref)
    artifact = catalog.artifacts.get(art_id)
    if artifact is None or catalog.revision_of(artifact, art_rev) is None:
        raise RecordError(f"no artifact {artifact_ref}")
    if artifact["current"] != art_rev:
        raise RecordError(f"{artifact_ref} is not the current revision ({artifact['current']}); review that")
    review_id = _next_id(catalog.root / "research" / "reviews", "R", REVIEW_ID)
    record = {
        "id": review_id,
        "artifact": artifact_ref,
        "reviewer": {"login": reviewer["login"], "id": reviewer["id"]},
        "decision": decision,
        "effect": effect,
        "rationale": rationale,
        "date": date,
    }
    path = catalog.root / "research" / "reviews" / f"{review_id}.json"
    write_text(path, dump_json(record))
    return review_id, path

"""Structured research results posted in a task thread.

Browser users paste the template from the task issue; ``fleet submit`` builds the
same comment from a file. A steward later incorporates a result into
``research/artifacts`` with ``fleet incorporate``, keeping the original author and
the comment link.

    <!-- fleet-submission: S-1a2b3c4d5e6f -->
    ### Research result
    **Task:** T-002 v1
    **Kind:** counterexample
    **Claim or finding:** ...
    **Assumptions:** ...
    **Evidence:** ...
    **Remaining gaps:** ...
    **Agent/client:** Claude Code (declared by the account owner)

    (free-form Markdown: the argument, computations, figures)
"""

from __future__ import annotations

import hashlib
import re

from .catalog import ARTIFACT_KINDS

HEADING = "### Research result"
REQUIRED = ("Kind", "Claim or finding", "Assumptions", "Evidence", "Remaining gaps")
OPTIONAL = ("Task", "Agent/client", "Submission")

_MARKER = re.compile(r"<!-- fleet-submission: (S-[0-9a-f]{12}) -->")
_FIELD = re.compile(r"^\*\*(?P<name>[A-Za-z/ ]+):\*\*[ \t]*(?P<value>.*)$")
_TASK_LINE = re.compile(r"^(T-\d{3,5}) (v[1-9]\d{0,3})$")


class SubmissionError(ValueError):
    pass


def submission_id(task: str, revision: str, text: str) -> str:
    """A stable ID: the same file submitted for the same task revision gets the same ID."""
    digest = hashlib.sha256(f"{task}\n{revision}\n{text}".encode()).hexdigest()
    return f"S-{digest[:12]}"


def marker(sub_id: str) -> str:
    return f"<!-- fleet-submission: {sub_id} -->"


def find_marker(body: str | None) -> str | None:
    if not body:
        return None
    match = _MARKER.search(body)
    return match.group(1) if match else None


def parse_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        match = _FIELD.match(line.strip())
        if match and match.group("name") in REQUIRED + OPTIONAL:
            fields.setdefault(match.group("name"), match.group("value").strip())
    return fields


def parse(body: str | None) -> dict[str, str] | None:
    """Return the structured fields of a result comment, or None if it is not one."""
    if not body or HEADING not in body:
        return None
    fields = parse_fields(body)
    task = _TASK_LINE.match(fields.get("Task", ""))
    if not task or fields.get("Kind") not in ARTIFACT_KINDS:
        return None
    fields["task_id"], fields["task_revision"] = task.group(1), task.group(2)
    fields["submission_id"] = find_marker(body) or ""
    return fields


def build(task: str, revision: str, text: str, agent: str | None) -> tuple[str, str]:
    """Build the comment body for ``fleet submit``. Returns ``(submission_id, body)``."""
    fields = parse_fields(text)
    missing = [name for name in REQUIRED if not fields.get(name)]
    if missing:
        raise SubmissionError(
            "the result file is missing required fields: " + ", ".join(f"**{m}:**" for m in missing)
        )
    if fields["Kind"] not in ARTIFACT_KINDS:
        raise SubmissionError(f"**Kind:** must be one of {', '.join(ARTIFACT_KINDS)}")
    if "Task" in fields or "Submission" in fields or HEADING in text or find_marker(text):
        raise SubmissionError("leave out the heading, **Task:** and **Submission:** lines; the CLI adds them")
    sub_id = submission_id(task, revision, text)
    agent_line = f"**Agent/client:** {agent}\n" if agent and "Agent/client" not in fields else ""
    body = f"{marker(sub_id)}\n{HEADING}\n**Task:** {task} {revision}\n{agent_line}{text.strip()}\n"
    return sub_id, body

"""The minimal comment protocol.

A command is an entire comment consisting of exactly one line:

    /claim T-002 v1
    /release T-002 v1 583910      (the last argument is the granting comment's ID)

Anything else -- quoted text, fenced examples, commands with extra prose, a
second line -- is not a command. Identity, role and time are never read from the
body; they come from GitHub's comment metadata.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_COMMAND_LENGTH = 120

_CLAIM = re.compile(r"/claim[ \t]+(T-\d{3,5})[ \t]+(v[1-9]\d{0,3})")
_RELEASE = re.compile(r"/release[ \t]+(T-\d{3,5})[ \t]+(v[1-9]\d{0,3})[ \t]+([1-9]\d{0,19})")
_SLASH = re.compile(r"/[A-Za-z][\w-]*\b.*")


@dataclass(frozen=True)
class Command:
    op: str  # "claim" | "release" | "unsupported"
    task: str | None = None
    revision: str | None = None
    receipt: int | None = None


def parse(body: str | None) -> Command | None:
    """Return the command a comment body carries, or None if it is not a command."""
    if not body or len(body) > MAX_COMMAND_LENGTH:
        return None
    line = body.strip()
    if "\n" in line or "\r" in line or not line.startswith("/"):
        return None
    # A line starting with "/" is top-level by construction: quotes start with ">",
    # fences with "```", indented code with spaces (which strip() would remove, so
    # we also require the raw body itself to start with the slash).
    if not body.startswith("/"):
        return None
    if match := _CLAIM.fullmatch(line):
        return Command("claim", match.group(1), match.group(2))
    if match := _RELEASE.fullmatch(line):
        return Command("release", match.group(1), match.group(2), int(match.group(3)))
    if _SLASH.fullmatch(line):
        # e.g. "/accept A-0001" or "/claim T-2": recorded and ignored, never acted on.
        return Command("unsupported")
    return None


def claim_text(task: str, revision: str) -> str:
    return f"/claim {task} {revision}"


def release_text(task: str, revision: str, receipt: int) -> str:
    return f"/release {task} {revision} {receipt}"

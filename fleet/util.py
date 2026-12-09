"""Small shared helpers: UTC time, identifier patterns, JSON I/O and Markdown escaping."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Identifier patterns. Everything that reaches a generated Markdown file or a
# Mermaid diagram as an identifier must match one of these.
# ---------------------------------------------------------------------------
TASK_ID = re.compile(r"^T-\d{3,5}$")
TARGET_ID = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*$")
ARTIFACT_ID = re.compile(r"^A-\d{4}$")
REVIEW_ID = re.compile(r"^R-\d{4}$")
DIGEST_ID = re.compile(r"^D-\d{4}$")
REVISION = re.compile(r"^v[1-9]\d{0,3}$")
LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
SLUG = re.compile(r"^[a-z][a-z0-9-]{0,40}$")


def ref(record_id: str, revision: str) -> str:
    """Canonical `ID@revision` reference, e.g. ``T-002@v1``."""
    return f"{record_id}@{revision}"


def split_ref(text: str) -> tuple[str, str]:
    record_id, sep, revision = text.partition("@")
    if not sep or not record_id or not REVISION.match(revision):
        raise ValueError(f"not an ID@revision reference: {text!r}")
    return record_id, revision


# ---------------------------------------------------------------------------
# Time. All stored times are UTC ISO-8601 strings with a trailing Z and whole
# seconds, so string order equals time order.
# ---------------------------------------------------------------------------
def parse_time(text: str) -> datetime:
    if not isinstance(text, str):
        raise ValueError(f"time must be a string, got {type(text).__name__}")
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError(f"time without timezone: {text!r}")
    return value.astimezone(UTC)


def format_time(value: datetime) -> str:
    return value.astimezone(UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def add_minutes(text: str, minutes: int) -> str:
    return format_time(parse_time(text) + timedelta(minutes=minutes))


# ---------------------------------------------------------------------------
# JSON.
# ---------------------------------------------------------------------------
def dump_json(data: Any) -> str:
    """Stable JSON: sorted keys, two-space indent, trailing newline (diff-friendly)."""
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def write_text(path: Path, text: str) -> bool:
    """Write only when the content changes. Returns True if the file changed."""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
# Untrusted text in generated Markdown.
# ---------------------------------------------------------------------------
_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>|~])")
_MENTION = re.compile(r"(?<![A-Za-z0-9])@(?=[A-Za-z0-9])")


def md_inline(text: object, limit: int = 300) -> str:
    """Render untrusted text as one inert Markdown line.

    Collapses whitespace, truncates, escapes the Markdown/HTML metacharacters that
    could create links, images, tags, emphasis or table breaks, and defuses
    @mentions so text copied into a comment never pings anyone.
    """
    value = " ".join(str(text).split())
    if len(value) > limit:
        value = value[: limit - 1] + "…"
    value = _MD_SPECIAL.sub(r"\\\1", value)
    value = value.replace("&", "&amp;")
    # A zero-width joiner after @ stops GitHub from turning it into a mention.
    value = value.replace("@", "@‍")
    return value


def safe_login(login: object) -> str:
    """A GitHub login rendered as code (no mention), or a placeholder if invalid."""
    if isinstance(login, str) and LOGIN.match(login):
        return f"`{login}`"
    return "`(invalid login)`"

"""Render BOARD.md from a snapshot. Every untrusted value is escaped; logins never ping."""

from __future__ import annotations

from typing import Any

from .snapshot import comment_url
from .util import md_inline, safe_login

STATUS_WORDS = {
    "known-result": "known result (cited)",
    "conjecture": "conjecture (open)",
    "question": "open question",
    "refuted": "**refuted** (informal, reviewed)",
    "proved-informal": "**proved** (informal, reviewed)",
    "conflict": "**conflicting reviews**",
    "unknown": "unknown",
}


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(header: list[str], rows: list[list[str]], empty: str) -> list[str]:
    if not rows:
        return [f"_{empty}_", ""]
    out = [_row(header), _row(["---"] * len(header))]
    out.extend(_row(r) for r in rows)
    out.append("")
    return out


def render(snapshot: dict[str, Any]) -> str:
    repo = snapshot["repo"]
    branch = snapshot["default_branch"]
    blob = f"https://github.com/{repo}/blob/{branch}"
    tree = f"https://github.com/{repo}/tree/{branch}"
    mission = snapshot["mission"]
    lines = [f"# Work board: {md_inline(mission['title'])}", ""]
    if mission["kind"] == "demonstration":
        lines += [
            "> **Demonstration.** This mission replays a known theorem so newcomers can check every step. "
            "It is not an open problem.",
            "",
        ]
    lines += [
        f"**Last confirmed reconciliation:** {snapshot['reconciled_at'] or 'never'} (UTC). "
        "A `/claim` is *pending* until it appears below; the reconcile job runs about every 15 minutes "
        "and GitHub may delay scheduled runs.",
        "",
        f"[Suggest an idea](https://github.com/{repo}/issues/new?template=proposal.yml) · "
        f"[Read progress]({blob}/research/PROGRESS.md) · "
        f"[Curated digests]({tree}/research/digests) · "
        f"[Raw proposal inbox](https://github.com/{repo}/issues?q=is%3Aissue+is%3Aopen+label%3Aproposal) · "
        f"[Figures]({tree}/research/figures) · "
        "[Snapshot (JSON)](state.json)",
        "",
    ]

    tasks = snapshot["tasks"]
    available = [t for t in tasks if t["work_status"] == "available"]
    claimed = [t for t in tasks if t["work_status"] == "claimed"]

    lines += ["## Available tasks", ""]
    lines += _table(
        ["Task", "Kind", "Target", "Deliverable", "Thread"],
        [
            [
                f"**{t['id']} {t['revision']}**",
                t["kind"],
                f"`{t['target']}`",
                md_inline(t["deliverable"], 240),
                f"[#{t['issue']}]({t['issue_url']})",
            ]
            for t in available
        ],
        "No task is available right now.",
    )
    lines += ["## Claimed tasks", ""]
    lines += _table(
        ["Task", "Holder", "Expires (UTC)", "Receipt", "Thread"],
        [
            [
                f"**{t['id']} {t['revision']}**",
                safe_login(t["lease"]["holder_login"]),
                t["lease"]["expires_at"],
                f"[{t['lease']['receipt']}]({comment_url(repo, t['issue'], t['lease']['receipt'])})",
                f"[#{t['issue']}]({t['issue_url']})",
            ]
            for t in claimed
        ],
        "Nobody holds a lease.",
    )
    lines += ["## Results awaiting review", ""]
    lines += _table(
        ["Result", "Task", "Kind", "Author", "Posted (UTC)"],
        [
            [
                f"[comment {s['comment_id']}]({s['url']})",
                f"{s['task']} {s['revision']}",
                s["kind"],
                safe_login(s["author_login"]),
                s["created_at"],
            ]
            for s in snapshot["awaiting_review"]
        ],
        "Nothing is waiting for a steward.",
    )
    lines += ["## Reviewed outcomes", ""]
    lines += _table(
        ["Review", "Artifact", "Kind", "Decision", "Effect", "Contributor", "Reviewer"],
        [
            [
                f"[{r['id']}]({blob}/research/reviews/{r['id']}.json)",
                f"[{r['artifact']}]({blob}/research/artifacts/{r['artifact'].split('@')[0]}.json)"
                + ("" if r["current_revision"] else " (superseded revision)"),
                r["artifact_kind"],
                r["decision"],
                (f"{r['effect']} `{r['artifact_target']}`" if r["effect"] else "none"),
                safe_login(r["contributor"]),
                safe_login(r["reviewer"]),
            ]
            for r in snapshot["reviews"]
        ],
        "No reviews yet.",
    )
    lines += ["## Statements and their informal status", ""]
    lines += _table(
        ["Statement", "Role", "Status", "Assumptions"],
        [
            [
                f"`{t['ref']}`" + ("" if t["current"] else " (older revision)"),
                t["role"],
                STATUS_WORDS.get(t["math_status"], "unknown"),
                md_inline("; ".join(t["assumptions"]), 200),
            ]
            for t in snapshot["targets"]
        ],
        "No statements.",
    )
    if snapshot["flags"]:
        lines += ["## Flagged for re-review", ""]
        lines += [f"- `{f['record']}`: {md_inline(f['reason'])}" for f in snapshot["flags"]] + [""]

    requests = sorted(snapshot["state"].get("requests", {}).items(), key=lambda kv: kv[1]["decided_at"])[-15:]
    lines += ["## Recent decisions", ""]
    lines += _table(
        ["Comment", "Command", "Account", "Decision", "Reason"],
        [
            [
                f"[{cid}]({comment_url(repo, r['issue'], cid)})",
                f"{r['op']} {r['task'] or ''} {r['revision'] or ''}".strip(),
                safe_login(r["author_login"]),
                r["decision"],
                md_inline(r["reason"], 160),
            ]
            for cid, r in reversed(requests)
        ],
        "No commands processed yet.",
    )
    lease = snapshot["config"]["lease_minutes"]
    quota = snapshot["config"]["max_active_claims_per_account"]
    lines += [
        "## How to take part",
        "",
        "- **Claim** a task: comment exactly `/claim T-001 v1` (one line, nothing else) on the task's thread. "
        f"A lease lasts {lease} minutes; each account holds at most {quota} at a time, shared by all its agents.",
        "- **Release** it: `/release T-001 v1 <receipt>`, where the receipt is the ID of your granting comment "
        "(shown above).",
        "- **Post results** with the template in the task thread. You do not need a lease to contribute evidence.",
        f"- Full guide: [CONTRIBUTING.md]({blob}/CONTRIBUTING.md).",
        "",
        "<sub>Generated by `fleet reconcile` from the reviewed catalog at commit "
        f"`{(snapshot.get('catalog_commit') or 'local')[:12]}`. Do not edit by hand.</sub>",
        "",
    ]
    return "\n".join(lines)

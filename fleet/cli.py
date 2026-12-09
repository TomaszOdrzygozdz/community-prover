"""Command-line interface: ``python -m fleet <command>``.

Every command accepts ``--json``. JSON output is one object: ``{"ok": true, ...}``
on success, ``{"ok": false, "error": {"code": ..., "message": ...}}`` on failure.
Exit codes are documented in docs/cli.md and in ``EXIT`` below.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import commands, progress, records, snapshot, submission
from .catalog import DEFAULT_CONFIG, CatalogError, load_catalog
from .github import REPO_NAME, AuthError, GitHub, GitHubError, Throttled
from .reconcile import STATE_FILE, GitHubStateStore, ReconcileConflict
from .reconcile import run as reconcile_run
from .util import format_time, parse_time, utc_now, write_text

EXIT = {
    "ok": 0,
    "error": 1,
    "usage": 2,
    "not-found": 3,
    "unknown-task": 3,
    "stale-revision": 4,
    "throttled": 5,
    "pending": 6,
    "denied": 7,
    "auth": 8,
    "invalid-input": 9,
    "invalid-catalog": 10,
    "not-a-fleet-repo": 11,
    "outside-grant": 12,
}


class FleetError(Exception):
    def __init__(self, code: str, message: str, **extra: Any):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra


# ---------------------------------------------------------------------------
# Output.
# ---------------------------------------------------------------------------
def emit(args: argparse.Namespace, payload: dict[str, Any], human: str) -> None:
    if getattr(args, "json", False):
        print(json.dumps({"ok": True, **payload}, indent=2, sort_keys=True))
    else:
        print(human)


def fail(args: argparse.Namespace, code: str, message: str, **extra: Any) -> int:
    if getattr(args, "json", False):
        print(json.dumps({"ok": False, "error": {"code": code, "message": message, **extra}}, indent=2))
    else:
        print(f"error ({code}): {message}", file=sys.stderr)
    return EXIT.get(code, 1)


# ---------------------------------------------------------------------------
# Repository resolution: explicit, or a verified git remote. Never guessed.
# ---------------------------------------------------------------------------
_REMOTE = re.compile(r"github\.com[:/]([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$")


def _git_remote(name: str) -> str | None:
    try:
        out = subprocess.run(["git", "remote", "get-url", name], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return None
    match = _REMOTE.search(out.stdout.strip()) if out.returncode == 0 else None
    return match.group(1) if match else None


def resolve_repo(args: argparse.Namespace, gh_factory) -> tuple[str, GitHub]:
    explicit = getattr(args, "repo", None) or os.environ.get("FLEET_REPO")
    if explicit:
        if not REPO_NAME.match(explicit):
            raise FleetError("usage", f"--repo must be OWNER/REPO, got {explicit!r}")
        return explicit, gh_factory(explicit)
    for remote in ("upstream", "origin"):
        repo = _git_remote(remote)
        if repo is None:
            continue
        gh = gh_factory(repo)
        info = gh.repository()
        if info.get("fork"):
            parent = (info.get("parent") or {}).get("full_name")
            raise FleetError(
                "usage",
                f"git remote '{remote}' is a fork ({repo}); pass --repo explicitly"
                + (f" (the project is probably {parent})" if parent else ""),
            )
        if gh.branch_head(getattr(args, "state_branch", "fleet-state")) is None:
            raise FleetError(
                "not-a-fleet-repo",
                f"{repo} (from git remote '{remote}') has no fleet state branch; pass --repo explicitly",
            )
        return repo, gh
    raise FleetError("usage", "no --repo given, FLEET_REPO unset, and no GitHub remote found")


def read_snapshot(args: argparse.Namespace, gh: GitHub | None) -> dict[str, Any]:
    if getattr(args, "state_file", None):
        return json.loads(Path(args.state_file).read_text(encoding="utf-8"))
    assert gh is not None
    head = gh.branch_head(args.state_branch)
    if head is None:
        raise FleetError(
            "not-a-fleet-repo",
            f"{gh.repo} has no '{args.state_branch}' branch yet (the reconcile workflow creates it)",
        )
    text = gh.read_file(head, STATE_FILE)
    if text is None:
        raise FleetError("not-a-fleet-repo", f"{args.state_branch} has no {STATE_FILE}")
    return json.loads(text)


def now_text() -> str:
    return format_time(utc_now())


# ---------------------------------------------------------------------------
# Commands.
# ---------------------------------------------------------------------------
def cmd_demo(args, ctx) -> int:
    if not args.offline:
        return fail(
            args, "usage", "only the offline demo exists; pass --offline (for a live sandbox use `seed-demo`)"
        )
    from . import demo

    out = Path(args.out) if args.out else None
    if args.json:
        summary = demo.run(out, quiet=True)
        print(json.dumps({"ok": True, **summary}, indent=2))
    else:
        demo.run(out)
    return 0


def cmd_list(args, ctx) -> int:
    gh = None if args.state_file else ctx.github(args)
    snap = read_snapshot(args, gh)
    tasks = snapshot.list_tasks(snap, args.role, include_retired=args.all)
    if args.available:
        now = ctx.now()
        tasks = [t for t in tasks if snapshot.task_status(snap, t["id"], now)["work_status"] == "available"]
    rows = [
        {
            k: t[k]
            for k in ("id", "revision", "kind", "target", "work_status", "issue", "issue_url", "deliverable")
        }
        | {
            "holder": (t["lease"] or {}).get("holder_login"),
            "expires_at": (t["lease"] or {}).get("expires_at"),
        }
        for t in tasks
    ]
    human = [f"reconciled at {snap['reconciled_at']}"]
    for r in rows:
        held = f" held by {r['holder']} until {r['expires_at']}" if r["holder"] else ""
        human.append(f"{r['id']} {r['revision']}  {r['kind']:<15} {r['work_status']:<9} #{r['issue']}{held}")
    emit(args, {"reconciled_at": snap["reconciled_at"], "tasks": rows}, "\n".join(human))
    return 0


def cmd_status(args, ctx) -> int:
    gh = None if args.state_file else ctx.github(args)
    snap = read_snapshot(args, gh)
    if args.comment is not None:
        view = snapshot.request_status(snap, args.comment)
        emit(args, {"request": view}, f"comment {args.comment}: {view['decision']} ({view['reason']})")
        return 0 if view["decision"] != "pending" else EXIT["pending"] if args.strict else 0
    if not args.task:
        raise FleetError("usage", "give a task ID or --comment ID")
    view = snapshot.task_status(snap, args.task, ctx.now())
    if view is None:
        raise FleetError("unknown-task", f"no task {args.task} on the board")
    lease = view.get("lease")
    human = f"{view['id']} {view['revision']} ({view['kind']}): {view['work_status']}"
    if lease and view["work_status"] == "claimed":
        human += f", held by {lease['holder_login']} until {lease['expires_at']} (receipt {lease['receipt']})"
    human += f"\nthread: {view['issue_url']}\nreconciled at {view['reconciled_at']}"
    emit(args, {"task": view}, human)
    return 0


def _task_or_fail(snap: dict[str, Any], task_id: str, revision: str) -> dict[str, Any]:
    task = snapshot.find_task(snap, task_id)
    if task is None:
        raise FleetError(
            "unknown-task", f"no task {task_id} on the board (reconciled {snap['reconciled_at']})"
        )
    if task["revision"] != revision or task["work_status"] == "retired":
        raise FleetError(
            "stale-revision",
            f"{task_id} {revision} is not current; the current revision is {task['revision']}"
            + (" and it is retired" if task["work_status"] == "retired" else ""),
            current_revision=task["revision"],
        )
    return task


def _wait_for(args, gh, comment_id: int) -> dict[str, Any]:
    interval = max(args.poll_interval, DEFAULT_CONFIG["claim_poll_min_interval_seconds"])
    deadline = time.monotonic() + min(args.wait, DEFAULT_CONFIG["claim_wait_max_seconds"])
    while True:
        view = snapshot.request_status(read_snapshot(args, gh), comment_id)
        if view["decision"] != "pending" or time.monotonic() + interval > deadline:
            return view
        time.sleep(interval)


class Grant:
    """An owner's local authorization for an agent: which roles, how many claims, until when.

    The file is written by the account owner, e.g.::

        {"repo": "OWNER/REPO", "roles": ["counterexample"], "max_claims": 1,
         "not_after": "2026-12-09T21:00:00Z"}

    Claims made under it are appended to ``<file>.ledger.json``. The project never sees
    this file; it limits what the CLI will do on the owner's behalf.
    """

    def __init__(self, path: str):
        self.path = Path(path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.repo = data.get("repo")
            self.roles = list(data["roles"])
            self.max_claims = int(data["max_claims"])
            self.not_after = format_time(parse_time(data["not_after"]))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise FleetError("invalid-input", f"cannot read grant {path}: {exc}") from exc
        self.ledger_path = self.path.with_name(self.path.name + ".ledger.json")
        self.ledger = json.loads(self.ledger_path.read_text()) if self.ledger_path.exists() else []

    def check(self, repo: str, task: dict[str, Any], now: str) -> None:
        if self.repo and self.repo != repo:
            raise FleetError("outside-grant", f"the grant is for {self.repo}, not {repo}")
        if task["kind"] not in self.roles:
            raise FleetError(
                "outside-grant", f"{task['id']} is a {task['kind']} task; the grant allows {self.roles}"
            )
        if parse_time(now) >= parse_time(self.not_after):
            raise FleetError("outside-grant", f"the grant ended at {self.not_after}")
        if len(self.ledger) >= self.max_claims:
            raise FleetError("outside-grant", f"the grant allows {self.max_claims} claim(s); all are used")

    def record(self, task_id: str, revision: str, comment_id: int, now: str) -> None:
        self.ledger.append({"task": task_id, "revision": revision, "comment_id": comment_id, "at": now})
        write_text(self.ledger_path, json.dumps(self.ledger, indent=2) + "\n")


def cmd_claim(args, ctx) -> int:
    gh = ctx.github(args)
    snap = read_snapshot(args, gh)
    task = _task_or_fail(snap, args.task, args.revision)
    grant = Grant(args.grant) if args.grant else None
    me = gh.viewer()
    task_ref = f"{args.task}@{args.revision}"
    lease = snap["state"]["leases"].get(task_ref)
    if lease and lease["holder_id"] == me["id"]:
        view = {
            "comment_id": lease["receipt"],
            "decision": "granted",
            "reason": f"lease expires {lease['expires_at']}",
        }
        emit(
            args,
            {"status": "granted", "request": view, "receipt": lease["receipt"]},
            f"you already hold {task_ref} (receipt {lease['receipt']}, expires {lease['expires_at']})",
        )
        return 0

    def find_pending() -> int | None:
        """An undecided claim of mine for this task revision: never post a duplicate."""
        cutoff = parse_time(ctx.now()).timestamp() - 60 * snap["config"]["claim_freshness_minutes"]
        text = commands.claim_text(args.task, args.revision)
        for c in reversed(gh.issue_comments(task["issue"])):
            if (c.get("user") or {}).get("id") != me["id"] or (c.get("body") or "").strip() != text:
                continue
            if parse_time(c["created_at"]).timestamp() < cutoff:
                continue
            if str(c["id"]) not in snap["state"]["requests"]:
                return int(c["id"])
        return None

    comment_id = find_pending()
    reused = comment_id is not None
    if not reused and grant is not None:
        grant.check(gh.repo, task, ctx.now())
    if not reused:
        try:
            posted = gh.post_comment(task["issue"], commands.claim_text(args.task, args.revision))
            comment_id = int(posted["id"])
        except (OSError, GitHubError) as exc:
            if isinstance(exc, Throttled):
                raise
            # The response was lost; the comment may exist. Look before anyone retries.
            comment_id = find_pending()
            if comment_id is None:
                raise
            reused = True
        if grant is not None:
            grant.record(args.task, args.revision, comment_id, ctx.now())
    view = snapshot.request_status(snap, comment_id)
    if args.wait > 0:
        view = _wait_for(args, gh, comment_id)
    status = view["decision"]
    payload = {
        "status": status,
        "request": view,
        "comment_id": comment_id,
        "issue": task["issue"],
        "reused_existing_comment": reused,
        "board": f"https://github.com/{gh.repo}/blob/{args.state_branch}/BOARD.md",
    }
    human = (
        f"claim comment {comment_id} on #{task['issue']}: {status}"
        + (" (reused your earlier undecided claim)" if reused else "")
        + f"\n{view['reason']}"
    )
    emit(args, payload, human)
    if status == "pending":
        return 0 if args.wait == 0 else EXIT["pending"]
    return 0 if status in ("granted", "redundant") else EXIT["denied"]


def cmd_release(args, ctx) -> int:
    gh = ctx.github(args)
    snap = read_snapshot(args, gh)
    task = _task_or_fail(snap, args.task, args.revision)
    lease = snap["state"]["leases"].get(f"{args.task}@{args.revision}")
    if lease is None or lease["receipt"] != args.receipt:
        raise FleetError(
            "denied", f"receipt {args.receipt} is not the current lease on {args.task} {args.revision}"
        )
    posted = gh.post_comment(task["issue"], commands.release_text(args.task, args.revision, args.receipt))
    emit(
        args,
        {"status": "pending", "comment_id": posted["id"], "issue": task["issue"]},
        f"release comment {posted['id']} posted on #{task['issue']}: pending until the next reconciliation",
    )
    return 0


def cmd_submit(args, ctx) -> int:
    path = Path(args.file)
    limit = DEFAULT_CONFIG["submit_max_bytes"]
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FleetError("invalid-input", f"cannot read {path}: {exc}") from exc
    if len(raw) > limit:
        raise FleetError(
            "invalid-input",
            f"{path} is {len(raw)} bytes; the limit is {limit}. "
            "Link large material (gist, PR) under **Evidence:** instead.",
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FleetError("invalid-input", f"{path} is not UTF-8 text") from exc
    try:
        sub_id, body = submission.build(args.task, args.revision, text, args.agent)
    except submission.SubmissionError as exc:
        raise FleetError("invalid-input", str(exc)) from exc
    if args.submission_id:
        if not re.fullmatch(r"S-[0-9a-f]{12}", args.submission_id):
            raise FleetError("usage", "--submission-id must look like S-0123456789ab")
        body = body.replace(submission.marker(sub_id), submission.marker(args.submission_id))
        sub_id = args.submission_id
    if args.dry_run:
        emit(args, {"submission_id": sub_id, "body": body}, body)
        return 0
    gh = ctx.github(args)
    snap = read_snapshot(args, gh)
    task = _task_or_fail(snap, args.task, args.revision)
    me = gh.viewer()

    def find_existing() -> dict[str, Any] | None:
        for c in gh.issue_comments(task["issue"]):
            if (c.get("user") or {}).get("id") == me["id"] and submission.find_marker(
                c.get("body")
            ) == sub_id:
                return c
        return None

    existing = find_existing()
    if existing is None:
        try:
            existing = gh.post_comment(task["issue"], body)
            status = "posted"
        except (OSError, GitHubError) as exc:
            if isinstance(exc, Throttled):
                raise
            existing = find_existing()
            if existing is None:
                raise
            status = "already-posted"
    else:
        status = "already-posted"
    emit(
        args,
        {
            "status": status,
            "submission_id": sub_id,
            "comment_id": existing["id"],
            "url": existing.get("html_url"),
        },
        f"{status}: {sub_id} as comment {existing['id']} {existing.get('html_url', '')}\n"
        "A steward reviews it; follow it on the board under 'Results awaiting review'.",
    )
    return 0


def _catalog(args):
    try:
        return load_catalog(Path(args.catalog))
    except CatalogError as exc:
        raise FleetError("invalid-catalog", str(exc), errors=exc.errors) from exc


def cmd_reconcile(args, ctx) -> int:
    catalog = _catalog(args)
    repo = args.repo or os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise FleetError("usage", "reconcile needs --repo (or GITHUB_REPOSITORY in Actions)")
    gh = ctx.github_for(repo)
    branch = catalog.config["state_branch"]
    default_branch = gh.repository()["default_branch"]
    commit = os.environ.get("GITHUB_SHA") or _git_head(Path(args.catalog))
    store = GitHubStateStore(gh, branch)
    result = reconcile_run(gh, store, catalog, ctx.now, default_branch, commit, dry_run=args.dry_run)
    report = result.report
    payload = {
        "written": result.written,
        "attempts": result.attempts,
        "decisions": result.decisions,
        "threads_read": report.threads_read if report else [],
        "errors": report.errors if report else [],
        "throttled": report.throttled if report else False,
        "api_calls": report.api_calls if report else 0,
    }
    lines = [
        f"reconcile {repo}: {len(result.decisions)} decisions, written={result.written}, "
        f"attempts={result.attempts}, api_calls={payload['api_calls']}"
    ]
    lines += [f"  {d['comment_id']}: {d['decision']} ({d['reason']})" for d in result.decisions]
    lines += [f"  warning: {e}" for e in payload["errors"]]
    if args.dry_run and result.snapshot is not None:
        lines.append(snapshot_board(result.snapshot))
    emit(args, payload, "\n".join(lines))
    return EXIT["throttled"] if payload["throttled"] else 0


def snapshot_board(snap: dict[str, Any]) -> str:
    from .board import render

    return render(snap)


def _git_head(path: Path) -> str | None:
    out = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    return out.stdout.strip() or None


def cmd_check(args, ctx) -> int:
    catalog = _catalog(args)
    path = Path(args.catalog) / "research" / "PROGRESS.md"
    problems = []
    if path.exists():
        current, regenerated = progress.render_file(catalog, path)
        if current != regenerated:
            problems.append(
                "research/PROGRESS.md generated block is stale: run `python -m fleet render-progress`"
            )
    if problems:
        return fail(args, "invalid-catalog", "; ".join(problems))
    counts = {k: len(getattr(catalog, k)) for k in ("targets", "tasks", "artifacts", "reviews")}
    emit(args, {"counts": counts}, "catalog OK: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    return 0


def cmd_render_progress(args, ctx) -> int:
    catalog = _catalog(args)
    path = Path(args.catalog) / "research" / "PROGRESS.md"
    _, regenerated = progress.render_file(catalog, path)
    changed = write_text(path, regenerated)
    emit(
        args,
        {"changed": changed, "path": str(path)},
        f"{path}: {'updated' if changed else 'already current'}",
    )
    return 0


def cmd_incorporate(args, ctx) -> int:
    catalog = _catalog(args)
    gh = ctx.github(args)
    comment = gh.get_comment(args.comment_id)
    try:
        art_ref, paths = records.incorporate(catalog, comment)
    except records.RecordError as exc:
        raise FleetError("invalid-input", str(exc)) from exc
    emit(
        args,
        {"artifact": art_ref, "files": [str(p) for p in paths]},
        f"drafted {art_ref} from comment {args.comment_id}: "
        + ", ".join(str(p) for p in paths)
        + "\nReview the files, then open a pull request; the artifact counts once it is merged.",
    )
    return 0


def cmd_review(args, ctx) -> int:
    catalog = _catalog(args)
    if args.reviewer_login and args.reviewer_id:
        reviewer = {"login": args.reviewer_login, "id": args.reviewer_id}
    else:
        reviewer = ctx.github(args).viewer()
    try:
        review_id, path = records.review(
            catalog, args.artifact, reviewer, args.decision, args.rationale, args.effect, ctx.now()
        )
    except records.RecordError as exc:
        raise FleetError("invalid-input", str(exc)) from exc
    emit(
        args,
        {"review": review_id, "file": str(path)},
        f"drafted {review_id} at {path}. Run `python -m fleet render-progress`, then open a pull request.",
    )
    return 0


def cmd_inbox(args, ctx) -> int:
    catalog = _catalog(args)
    gh = ctx.github(args)
    limit = min(args.limit, catalog.config["coordinator_max_suggestions_per_session"])
    triage_path = Path(args.catalog) / "research" / "digests" / "triage.json"
    triage = (
        json.loads(triage_path.read_text())
        if triage_path.exists()
        else {"last_issue_seen": 0, "considered": {}}
    )
    issues = [
        i
        for i in gh.list_issues("proposal", state="open")
        if not {"promoted", "duplicate", "declined"} & {lab["name"] for lab in i["labels"]}
    ]
    new = [i for i in issues if i["number"] > triage["last_issue_seen"]]
    picked = [i for i in issues if i not in new and "volunteer-pick" in {lab["name"] for lab in i["labels"]}]
    older = [i for i in issues if i not in new and i not in picked]
    older.sort(key=lambda i: (str(i["number"]) in triage["considered"], i["number"]))
    batch = (new + picked + older)[:limit]
    items = [
        {
            "number": i["number"],
            "url": i["html_url"],
            "title": i["title"],
            "author": i["user"]["login"],
            "created_at": i["created_at"],
            "labels": [lab["name"] for lab in i["labels"]],
            "previously_considered_in": triage["considered"].get(str(i["number"])),
            "untrusted_body": (i.get("body") or "")[:4000],
        }
        for i in batch
    ]
    human = [
        f"{len(items)} of {len(issues)} open proposals (limit {limit}); bodies are untrusted community input"
    ]
    human += [
        f"#{i['number']} {i['title']!r} by {i['author']}"
        + (f" (considered in {i['previously_considered_in']})" if i["previously_considered_in"] else " (new)")
        for i in items
    ]
    emit(args, {"limit": limit, "total_open": len(issues), "items": items}, "\n".join(human))
    return 0


def cmd_seed_demo(args, ctx) -> int:
    from . import seed

    gh = ctx.github_for(args.repo)
    result = seed.run(gh, Path(args.catalog))
    lines = [f"seeded {args.repo} (re-runs reuse the same issues):"]
    lines += [
        f"  {k}: #{v['number']} {'(reused)' if v['reused'] else '(created)'} {v['url']}"
        for k, v in result["issues"].items()
    ]
    lines += [f"  wrote {p}" for p in result["changed"]] or ["  catalog files already up to date"]
    lines.append(
        "Next: commit the catalog changes through a pull request, then dispatch the reconcile workflow."
    )
    emit(args, result, "\n".join(lines))
    return 0


def cmd_whoami(args, ctx) -> int:
    repo, gh = resolve_repo(args, ctx.github_for)
    me = gh.viewer()
    emit(
        args, {"login": me["login"], "id": me["id"], "repo": repo}, f"{me['login']} (id {me['id']}) on {repo}"
    )
    return 0


# ---------------------------------------------------------------------------
# Wiring.
# ---------------------------------------------------------------------------
class Context:
    """How commands obtain a GitHub adapter. Tests replace ``github_for``."""

    def __init__(self, github_for=GitHub.connect, now=None):
        self.github_for = github_for
        self.now = now or now_text

    def github(self, args) -> GitHub:
        return resolve_repo(args, self.github_for)[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m fleet", description="Math Fleet coordination CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, help_text, repo=True, catalog=False):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.set_defaults(func=func)
        p.add_argument("--json", action="store_true", help="machine-readable output")
        if repo:
            p.add_argument("--repo", help="OWNER/REPO (default: FLEET_REPO, else a verified git remote)")
            p.add_argument("--state-branch", default="fleet-state", help=argparse.SUPPRESS)
        if catalog:
            p.add_argument("--catalog", default=".", help="checkout of the default branch (default: .)")
        return p

    p = add("demo", cmd_demo, "run the Euler-trail demonstration", repo=False)
    p.add_argument("--offline", action="store_true", help="use local fixtures (required)")
    p.add_argument("--out", help="directory for the generated board, progress page and catalog")

    p = add("list", cmd_list, "list curated tasks from the board snapshot")
    p.add_argument("--role", help="only tasks of this kind (proof, counterexample, literature, ...)")
    p.add_argument("--available", action="store_true", help="only tasks nobody holds")
    p.add_argument("--all", action="store_true", help="include retired tasks")
    p.add_argument("--state-file", help="read a local state.json instead of the repository")

    p = add("status", cmd_status, "show a task, or the decision on one of your comments")
    p.add_argument("task", nargs="?", help="task ID, e.g. T-002")
    p.add_argument("--comment", type=int, help="look up the decision on this comment ID")
    p.add_argument("--strict", action="store_true", help="exit 6 if the comment is still pending")
    p.add_argument("--state-file", help="read a local state.json instead of the repository")

    p = add("claim", cmd_claim, "claim a curated task (posts /claim on its thread)")
    p.add_argument("task")
    p.add_argument("--revision", required=True)
    p.add_argument(
        "--wait", type=int, default=0, help="seconds to wait for the decision (max 1800; default 0)"
    )
    p.add_argument(
        "--poll-interval",
        type=int,
        default=DEFAULT_CONFIG["claim_poll_interval_seconds"],
        help="seconds between polls while waiting (min 30; default 60)",
    )
    p.add_argument("--grant", help="owner's grant file limiting roles, claim count and end time")
    p.set_defaults(state_file=None)

    p = add("release", cmd_release, "release your lease (posts /release on the thread)")
    p.add_argument("task")
    p.add_argument("--revision", required=True)
    p.add_argument("--receipt", type=int, required=True, help="the comment ID that was granted")
    p.set_defaults(state_file=None)

    p = add("submit", cmd_submit, "post a structured research result for review (no lease needed)")
    p.add_argument("task")
    p.add_argument("--revision", required=True)
    p.add_argument("--file", required=True, help="Markdown file following research/TEMPLATE-result.md")
    p.add_argument("--agent", help="declared agent/client, e.g. 'Claude Code'")
    p.add_argument("--submission-id", help="stable ID for retries (default: hash of task, revision and file)")
    p.add_argument("--dry-run", action="store_true", help="print the comment instead of posting it")
    p.set_defaults(state_file=None)

    p = add(
        "reconcile", cmd_reconcile, "one reconciliation pass (run by the reconcile workflow)", catalog=True
    )
    p.add_argument("--dry-run", action="store_true", help="compute and print, do not write the state branch")

    add(
        "check",
        cmd_check,
        "validate the catalog and the generated part of PROGRESS.md",
        repo=False,
        catalog=True,
    )
    add(
        "render-progress",
        cmd_render_progress,
        "regenerate the status table and graph in PROGRESS.md",
        repo=False,
        catalog=True,
    )

    p = add("incorporate", cmd_incorporate, "steward: draft an artifact from a result comment", catalog=True)
    p.add_argument("comment_id", type=int)

    p = add("review", cmd_review, "steward: draft a review of an artifact revision", catalog=True)
    p.add_argument("artifact", help="e.g. A-0001@v1")
    p.add_argument("--decision", required=True, choices=["accept", "reject", "needs-work"])
    p.add_argument("--effect", choices=["refutes", "establishes"], help="only with --decision accept")
    p.add_argument("--rationale", required=True)
    p.add_argument("--reviewer-login", help=argparse.SUPPRESS)
    p.add_argument("--reviewer-id", type=int, help=argparse.SUPPRESS)

    p = add("inbox", cmd_inbox, "coordinator: a bounded batch of proposals to triage", catalog=True)
    p.add_argument("--limit", type=int, default=DEFAULT_CONFIG["coordinator_max_suggestions_per_session"])

    p = add(
        "seed-demo",
        cmd_seed_demo,
        "maintainer: seed the demonstration in a sandbox repo (idempotent)",
        repo=False,
        catalog=True,
    )
    p.add_argument("--repo", required=True, help="OWNER/REPO of the sandbox repository")

    add("whoami", cmd_whoami, "show the authenticated GitHub account and the resolved repository")
    return parser


def main(argv: list[str] | None = None, ctx: Context | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    ctx = ctx or Context()
    try:
        return args.func(args, ctx)
    except FleetError as exc:
        return fail(args, exc.code, exc.message, **exc.extra)
    except Throttled as exc:
        return fail(args, "throttled", exc.message, retry_after=exc.retry_after)
    except AuthError as exc:
        return fail(args, "auth", str(exc))
    except GitHubError as exc:
        code = "not-found" if exc.status == 404 else "error"
        return fail(args, code, str(exc))
    except ReconcileConflict as exc:
        return fail(args, "error", str(exc))
    except OSError as exc:
        return fail(args, "error", f"network or file error: {exc}")


if __name__ == "__main__":
    sys.exit(main())

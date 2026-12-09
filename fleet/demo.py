"""``python -m fleet demo --offline``: the whole Euler-trail story, locally, with fixtures.

No network, no model calls, no credentials. Fixture identities (``*-fixture``,
``carol-steward``), a fixture clock and recorded (labelled) coordinator and
exposition outputs drive the same code paths the live pilot uses: the reducer,
the ingest pagination, the fast-forward state store, the board renderer, the
incorporate/review helpers and the progress generator.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from . import commands, progress, reconcile, records, scenario, submission
from .catalog import load_catalog
from .fake import FakeGitHub
from .reconcile import GitHubStateStore
from .util import dump_json, read_json, write_text

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "demo"
REPO = "example-org/math-fleet-demo"
DAY = "2026-01-05"


def _t(hhmm: str) -> str:
    return f"{DAY}T{hhmm}:00Z"


class Story:
    def __init__(self, out: Path, quiet: bool = False):
        self.out = out
        self.quiet = quiet
        self.log: list[str] = []
        self.gh = FakeGitHub(REPO)
        self.store = GitHubStateStore(self.gh, "fleet-state")
        ids = read_json(FIXTURES / "identities.json")
        self.who = {k: (v["login"], v["id"]) for k, v in ids.items() if not k.startswith("_")}

    def say(self, when: str, text: str) -> None:
        line = f"[{when[11:16]}] {text}"
        self.log.append(line)
        if not self.quiet:
            print(line)

    def reconcile(self, when: str) -> reconcile.Result:
        catalog = load_catalog(self.out)
        result = reconcile.run(self.gh, self.store, catalog, lambda: when, "main", "fixture-catalog")
        summary = (
            ", ".join(
                f"{d['decision']} {d['op']} {d.get('task') or ''} for {d.get('author_login')}".replace(
                    "  ", " "
                )
                for d in result.decisions
            )
            or "no new commands"
        )
        self.say(when, f"reconcile: {summary}")
        return result

    def comment(self, who: str, issue: int, body: str, when: str, note: str = "") -> int:
        c = self.gh.add_comment(issue, body, self.who[who], created_at=when)
        lines = [ln for ln in body.splitlines() if ln.strip() and not ln.startswith("<!--")]
        shown = lines[0] + (" ..." if len(lines) > 1 else "")
        self.say(when, f"{self.who[who][0]} comments on #{issue}: {shown!r} (comment {c.id}){note}")
        return c.id


def run(out: Path | None = None, quiet: bool = False) -> dict[str, Any]:
    out = Path(tempfile.mkdtemp(prefix="fleet-demo-")) if out is None else out
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("mission", "research", "BOARD.md", "state.json"):
        target = out / sub
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    s = Story(out, quiet)
    if not quiet:
        print(
            "Math Fleet offline demonstration: fixture identities, fixture clock, no network, no model calls.\n"
        )

    # Starting point: the mission and its primary target only.
    write_text(out / "mission" / "mission.json", (FIXTURES / "mission.json").read_text())
    write_text(out / "mission" / "targets" / "EULER.json", dump_json(scenario.primary_target()))
    write_text(out / "research" / "PROGRESS.md", (FIXTURES / "PROGRESS.start.md").read_text())
    s.reconcile(_t("08:52"))

    # 1. A fleet suggestion, visible immediately.
    proposal = s.gh.add_issue(
        scenario.PROPOSAL_TITLE.replace("[demonstration] ", ""),
        scenario.proposal_body(None),
        ["proposal"],
        s.who["alice"],
        created_at=_t("09:00"),
    )
    proposal_url = f"https://github.com/{REPO}/issues/{proposal.number}"
    s.say(_t("09:00"), f"alice-fixture opens proposal #{proposal.number}: 'Can we remove connectedness?'")

    # 2. Coordinator (recorded fixture output) -> steward merges digest, variant and two competing tasks.
    s.gh.act_as(*s.who["carol"])
    t1 = s.gh.create_issue("[task] T-001 v1: Try to prove the variant", "task thread", ["task"]).get("number")
    t2 = s.gh.create_issue("[task] T-002 v1: Look for a counterexample", "task thread", ["task"]).get(
        "number"
    )
    write_text(
        out / "mission" / "targets" / "EULER-NC.json", dump_json(scenario.variant_target(proposal_url))
    )
    for task_id, task in scenario.tasks(proposal_url, t1, t2).items():
        write_text(out / "mission" / "tasks" / f"{task_id}.json", dump_json(task))
    write_text(
        out / "research" / "digests" / "D-0001.md",
        scenario.digest(proposal_url, t1, t2, "carol-steward", DAY).replace(
            "with `python -m fleet seed-demo` (demonstration bootstrap, not a model\noutput)",
            "from the FIXTURE coordinator output in tests/fixtures/demo",
        ),
    )
    write_text(
        out / "research" / "digests" / "triage.json",
        dump_json(scenario.triage_state(proposal.number, "D-0001")),
    )
    s.say(
        _t("09:03"),
        f"coordinator (FIXTURE output) reads 1 suggestion and recommends 2 tasks on EULER-NC@v1; "
        f"steward carol-steward merges them: T-001 (proof) -> #{t1}, T-002 (counterexample) -> #{t2}",
    )
    s.reconcile(_t("09:07"))

    # 3. Claims, including a rival, a quoted command and an edited one.
    a = s.comment("alice", t1, commands.claim_text("T-001", "v1"), _t("09:10"))
    s.comment("bob", t2, commands.claim_text("T-002", "v1"), _t("09:11"))
    s.comment("dave", t2, "> /claim T-002 v1\nshould I take this too?", _t("09:12"), " -> not a command")
    s.comment("dave", t2, commands.claim_text("T-002", "v1"), _t("09:13"), " -> rival claim")
    s.reconcile(_t("09:22"))

    # 4. Evidence comes back; alice records her failed approach and releases.
    sub_id, body = submission.build(
        "T-002",
        "v1",
        (FIXTURES / "result-counterexample.md").read_text(),
        "Claude Code (FIXTURE: declared, no model was run)",
    )
    bob_result = s.comment("bob", t2, body, _t("09:40"), f" -> structured result {sub_id}")
    _, body = submission.build("T-001", "v1", (FIXTURES / "result-failed-approach.md").read_text(), None)
    alice_result = s.comment("alice", t1, body, _t("09:48"), " -> failed approach")
    s.comment("alice", t1, commands.release_text("T-001", "v1", a), _t("09:49"))
    s.reconcile(_t("09:52"))

    # 5. Steward incorporates both results and reviews the counterexample (a default-branch change).
    catalog = load_catalog(out)
    art1, _ = records.incorporate(catalog, s.gh.get_comment(bob_result))
    catalog = load_catalog(out)
    art2, _ = records.incorporate(catalog, s.gh.get_comment(alice_result))
    catalog = load_catalog(out)
    review_id, _ = records.review(
        catalog,
        art1,
        {"login": "carol-steward", "id": 1003},
        "accept",
        "Checked: every vertex has degree 2 and the edges of a trail lie in one component, so no trail uses "
        "both triangles. This refutes EULER-NC@v1 only; EULER@v1 assumes connectedness and is unaffected.",
        "refutes",
        _t("10:05"),
    )
    s.say(
        _t("10:05"),
        f"steward carol-steward incorporates {art1} (bob-fixture) and {art2} (alice-fixture), "
        f"and accepts {art1} in {review_id}: effect 'refutes EULER-NC@v1'",
    )

    # 6. Exposition (recorded fixture prose) + generated status table and research graph.
    shutil.copytree(FIXTURES / "figures", out / "research" / "figures", dirs_exist_ok=True)
    write_text(out / "research" / "PROGRESS.md", (FIXTURES / "PROGRESS.outcome.md").read_text())
    catalog = load_catalog(out)
    _, regenerated = progress.render_file(catalog, out / "research" / "PROGRESS.md")
    write_text(out / "research" / "PROGRESS.md", regenerated)
    s.say(_t("10:20"), "exposition (FIXTURE prose) updates research/PROGRESS.md; table and graph regenerated")
    final = s.reconcile(_t("10:22"))

    snap = final.snapshot
    write_text(out / "BOARD.md", reconcile.board.render(snap))
    write_text(out / "state.json", dump_json(snap))
    statuses = {t["ref"]: t["math_status"] for t in snap["targets"]}
    summary = {
        "out": str(out),
        "statuses": statuses,
        "tasks": {t["id"]: t["work_status"] for t in snap["tasks"]},
        "awaiting_review": [a["comment_id"] for a in snap["awaiting_review"]],
        "reviews": [r["id"] for r in snap["reviews"]],
        "artifacts": [art1, art2],
        "state_branch_commits": len(s.gh.history("fleet-state")),
        "log": s.log,
    }
    if not quiet:
        print("\nOutcome")
        for target_ref, status in statuses.items():
            print(f"  {target_ref:<12} {status}")
        print(
            f"\nWrote {out}/BOARD.md, {out}/research/PROGRESS.md, {out}/state.json and the catalog under {out}/."
        )
    return summary


def main_json(out: Path | None) -> str:
    return json.dumps(run(out, quiet=True), indent=2)

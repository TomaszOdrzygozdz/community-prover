"""CLI contract: JSON output, exit codes, idempotent retries, and human + agent parity."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from helpers import COUNTER_ISSUE, FIXTURES, IDS, PROOF_ISSUE, REPO, CatalogCase, at

from fleet import cli, reconcile
from fleet.fake import FakeGitHub
from fleet.reconcile import GitHubStateStore


class CliCase(CatalogCase):
    def setUp(self):
        super().setUp()
        self.gh = FakeGitHub(REPO)
        self.gh.add_issue("proposal", "", ["proposal"], IDS["alice"], created_at=at(-60))
        self.gh.add_issue("T-001 thread", "", ["task"], IDS["carol"], created_at=at(-60))
        self.gh.add_issue("T-002 thread", "", ["task"], IDS["carol"], created_at=at(-60))
        self.ctx = cli.Context(github_for=lambda repo: self.gh, now=lambda: self.gh.clock)
        self.reconcile(0)  # activates the tasks at minute 0
        # Comments posted through the CLI get the fake clock; keep it after task activation.
        self.gh.clock = at(1)

    def reconcile(self, minute=None):
        self.minute = minute if minute is not None else self.minute + 15
        return reconcile.run(
            self.gh,
            GitHubStateStore(self.gh, "fleet-state"),
            self.catalog(),
            lambda: at(self.minute),
            "main",
            "c0",
        )

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*argv, "--repo", REPO, "--json"], self.ctx)
        return code, json.loads(out.getvalue())

    def as_user(self, who):
        self.gh.act_as(*IDS[who])


class Claims(CliCase):
    def test_claim_is_pending_then_confirmed_and_retries_do_not_duplicate(self):
        self.as_user("bob")
        code, out = self.cli("claim", "T-002", "--revision", "v1")
        self.assertEqual((code, out["status"]), (0, "pending"))
        first = out["comment_id"]
        code, again = self.cli("claim", "T-002", "--revision", "v1")  # e.g. the agent retried
        self.assertEqual(again["comment_id"], first)
        self.assertTrue(again["reused_existing_comment"])
        self.assertEqual(len(self.gh.issues[COUNTER_ISSUE].comments), 1)
        self.gh.clock = at(14)
        self.reconcile()
        code, status = self.cli("status", "--comment", str(first))
        self.assertEqual(status["request"]["decision"], "granted")
        code, out = self.cli("claim", "T-002", "--revision", "v1")
        self.assertEqual((code, out["status"], out["receipt"]), (0, "granted", first))

    def test_lost_response_is_looked_up_before_reposting(self):
        self.as_user("bob")
        original = self.gh.post_comment

        def flaky(issue, body):
            original(issue, body)
            raise TimeoutError("response lost")

        self.gh.post_comment = flaky
        code, out = self.cli("claim", "T-002", "--revision", "v1")
        self.assertEqual((code, out["status"]), (0, "pending"))
        self.assertTrue(out["reused_existing_comment"])
        self.assertEqual(len(self.gh.issues[COUNTER_ISSUE].comments), 1)

    def test_machine_readable_errors(self):
        self.as_user("bob")
        code, out = self.cli("claim", "T-404", "--revision", "v1")
        self.assertEqual((code, out["error"]["code"]), (3, "unknown-task"))
        code, out = self.cli("claim", "T-002", "--revision", "v7")
        self.assertEqual(
            (code, out["error"]["code"], out["error"]["current_revision"]), (4, "stale-revision", "v1")
        )
        self.gh.throttle_after = self.gh.calls
        code, out = self.cli("list")
        self.assertEqual((code, out["error"]["code"]), (5, "throttled"))
        self.gh.throttle_after = None
        code, out = self.cli("release", "T-002", "--revision", "v1", "--receipt", "123")
        self.assertEqual((code, out["error"]["code"]), (7, "denied"))

    def test_list_by_role(self):
        code, out = self.cli("list", "--role", "counterexample")
        self.assertEqual([t["id"] for t in out["tasks"]], ["T-002"])
        self.assertEqual(out["tasks"][0]["work_status"], "available")


class OwnerGrant(CliCase):
    def test_grant_limits_role_count_and_time(self):
        self.as_user("bob")
        grant = Path(tempfile.mkdtemp()) / "grant.json"
        grant.write_text(
            json.dumps({"repo": REPO, "roles": ["counterexample"], "max_claims": 1, "not_after": at(30)})
        )
        code, out = self.cli("claim", "T-001", "--revision", "v1", "--grant", str(grant))
        self.assertEqual((code, out["error"]["code"]), (12, "outside-grant"))  # a proof task
        self.assertEqual(self.gh.issues[PROOF_ISSUE].comments, [])
        code, out = self.cli("claim", "T-002", "--revision", "v1", "--grant", str(grant))
        self.assertEqual((code, out["status"]), (0, "pending"))
        self.assertEqual(len(json.loads(Path(str(grant) + ".ledger.json").read_text())), 1)
        self.gh.clock = at(14)
        self.reconcile()
        self.cli("release", "T-002", "--revision", "v1", "--receipt", str(out["comment_id"]))
        self.reconcile()
        code, out = self.cli("claim", "T-002", "--revision", "v1", "--grant", str(grant))
        self.assertEqual(code, 12)
        self.assertIn("all are used", out["error"]["message"])
        grant.write_text(json.dumps({"roles": ["counterexample"], "max_claims": 5, "not_after": at(10)}))
        code, out = self.cli("claim", "T-002", "--revision", "v1", "--grant", str(grant))
        self.assertIn("the grant ended", out["error"]["message"])


class Submissions(CliCase):
    def write(self, text):
        path = Path(tempfile.mkdtemp()) / "finding.md"
        path.write_text(text)
        return str(path)

    def test_submit_without_lease_and_resubmit_is_idempotent(self):
        self.as_user("dave")
        path = self.write((FIXTURES / "result-counterexample.md").read_text())
        code, out = self.cli("submit", "T-002", "--revision", "v1", "--file", path, "--agent", "Codex")
        self.assertEqual((code, out["status"]), (0, "posted"))
        code, again = self.cli("submit", "T-002", "--revision", "v1", "--file", path)
        self.assertEqual((again["status"], again["comment_id"]), ("already-posted", out["comment_id"]))
        self.gh.clock = at(14)
        self.reconcile()
        snap = json.loads(self.gh.read_file("fleet-state", "state.json"))
        self.assertEqual(snap["awaiting_review"][0]["author_login"], "dave-fixture")
        self.assertEqual(snap["state"]["leases"], {})

    def test_file_checks(self):
        self.as_user("dave")
        code, out = self.cli("submit", "T-002", "--revision", "v1", "--file", self.write("x" * 70000))
        self.assertEqual((code, out["error"]["code"]), (9, "invalid-input"))
        code, out = self.cli("submit", "T-002", "--revision", "v1", "--file", self.write("**Kind:** proof\n"))
        self.assertEqual(code, 9)
        self.assertIn("missing required fields", out["error"]["message"])
        shell = self.write((FIXTURES / "result-counterexample.md").read_text() + "\n$(rm -rf /) `id` ; | &\n")
        code, out = self.cli("submit", "T-002", "--revision", "v1", "--file", shell)
        self.assertEqual(code, 0)  # posted verbatim as JSON; nothing is interpolated by a shell
        self.assertIn("$(rm -rf /)", self.gh.issues[COUNTER_ISSUE].comments[-1].body)


class Parity(CliCase):
    def test_browser_and_cli_contributors_without_write_access(self):
        # A browser contributor types the command in the T-001 thread.
        browser = self.gh.add_comment(PROOF_ISSUE, "/claim T-001 v1", IDS["alice"], created_at=at(2))
        # A separately authenticated CLI contributor reads the board, claims another task, submits evidence.
        self.as_user("bob")
        code, listing = self.cli("list", "--available")
        self.assertEqual({t["id"] for t in listing["tasks"]}, {"T-001", "T-002"})
        code, claim = self.cli("claim", "T-002", "--revision", "v1")
        path = Path(tempfile.mkdtemp()) / "finding.md"
        path.write_text((FIXTURES / "result-counterexample.md").read_text())
        code, sub = self.cli("submit", "T-002", "--revision", "v1", "--file", str(path))
        self.assertEqual(sub["status"], "posted")
        self.gh.clock = at(14)
        self.reconcile()
        code, status = self.cli("status", "T-002")
        self.assertEqual(status["task"]["lease"]["holder_login"], "bob-fixture")
        code, status = self.cli("status", "--comment", str(browser.id))
        self.assertEqual(status["request"]["decision"], "granted")
        self.assertEqual(set(self.gh.refs), {"fleet-state"})  # nobody touched the default branch


class Offline(unittest.TestCase):
    def test_demo_outcome_and_determinism(self):
        out1, out2 = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["demo", "--offline", "--out", str(out1)]), 0)
        from fleet import demo

        summary = demo.run(out2, quiet=True)
        self.assertEqual(summary["statuses"], {"EULER@v1": "known-result", "EULER-NC@v1": "refuted"})
        self.assertEqual(summary["reviews"], ["R-0001"])
        for name in ("BOARD.md", "state.json", "research/PROGRESS.md", "research/artifacts/A-0001.json"):
            self.assertEqual((out1 / name).read_text(), (out2 / name).read_text(), name)
        progress_text = (out1 / "research" / "PROGRESS.md").read_text()
        self.assertIn('==>|"refutes (R-0001)"| EULER_NC_v1', progress_text)  # established link
        self.assertIn('-.->|"evidence about (not established)"|', progress_text)  # candidate evidence
        self.assertIn("figures/two-triangles.svg", progress_text)
        self.assertIn("`bob-fixture`", progress_text)  # credit
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["check", "--catalog", str(out1)]), 0)
        artifact = json.loads((out1 / "research" / "artifacts" / "A-0001.json").read_text())
        rev = artifact["revisions"][0]
        self.assertEqual(rev["contributor"]["login"], "bob-fixture")
        self.assertTrue(rev["source"].endswith(f"#issuecomment-{rev['source'].rsplit('-', 1)[1]}"))
        self.assertEqual(rev["target"], "EULER-NC@v1")


if __name__ == "__main__":
    unittest.main()

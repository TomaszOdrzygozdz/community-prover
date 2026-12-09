"""Hostile or noisy input cannot acquire a lease, change the catalog, trigger work or starve a thread."""

import json
import unittest

from helpers import COUNTER_ISSUE, IDS, PROOF_ISSUE, REPO, CatalogCase, at, edit_json

from fleet import board, reconcile, snapshot
from fleet.fake import FakeGitHub
from fleet.reconcile import GitHubStateStore
from fleet.util import md_inline, safe_login


class Hostile(CatalogCase):
    config = {"page_size": 50, "max_comments_per_thread_per_run": 50, "max_api_calls_per_run": 4}

    def setUp(self):
        super().setUp()
        self.gh = FakeGitHub(REPO)
        self.gh.add_issue("proposal", "", ["proposal"], IDS["alice"], created_at=at(-60))
        self.gh.add_issue("T-001 thread", "", ["task"], IDS["carol"], created_at=at(-60))
        self.gh.add_issue("T-002 thread", "", ["task"], IDS["carol"], created_at=at(-60))
        self.store = GitHubStateStore(self.gh, "fleet-state")
        self.polled = []
        original = self.gh.comment_page

        def spy(issue, after, first):
            self.polled.append(issue)
            return original(issue, after, first)

        self.gh.comment_page = spy

    def run_pass(self, minute):
        return reconcile.run(self.gh, self.store, self.catalog(), lambda: at(minute), "main", "c0")

    def state(self):
        return json.loads(self.gh.read_file("fleet-state", "state.json"))["state"]

    def test_flood_of_proposals_reads_only_task_threads_and_calls_no_model(self):
        for i in range(300):
            issue = self.gh.add_issue(
                f"idea {i}", "/claim T-002 v1", ["proposal"], IDS["dave"], created_at=at(1)
            )
            self.gh.add_comment(issue.number, "/claim T-002 v1", IDS["dave"], created_at=at(1))
        self.gh.add_comment(
            1, "/claim T-002 v1", IDS["dave"], created_at=at(1)
        )  # command on an unrelated issue
        self.run_pass(5)
        self.assertEqual(set(self.polled), {PROOF_ISSUE, COUNTER_ISSUE})
        self.assertEqual(self.state()["leases"], {})
        self.assertEqual(self.state()["requests"], {})
        # The fleet package contains no model client at all; nothing to launch.
        from pathlib import Path

        import fleet

        source = "\n".join(p.read_text() for p in Path(fleet.__file__).parent.glob("*.py"))
        for needle in ("anthropic", "openai", "api_key", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
            self.assertNotIn(needle, source)

    def test_fake_steward_commands_cannot_change_the_catalog_or_status(self):
        self.run_pass(0)
        for body in [
            "/accept A-0001",
            "/review A-0001 accept refutes",
            "/retire T-002 v1",
            "/steward EULER-NC",
        ]:
            self.gh.add_comment(COUNTER_ISSUE, body, IDS["dave"], created_at=at(1))
        self.run_pass(5)
        self.assertEqual({r["decision"] for r in self.state()["requests"].values()}, {"ignored"})
        self.assertEqual(set(self.gh.refs), {"fleet-state"})  # the reconciler never writes the default branch
        snap = json.loads(self.gh.read_file("fleet-state", "state.json"))
        statuses = {t["ref"]: t["math_status"] for t in snap["targets"]}
        self.assertEqual(statuses, {"EULER@v1": "known-result", "EULER-NC@v1": "question"})

    def test_edited_command_never_acquires_a_lease(self):
        self.run_pass(0)
        c = self.gh.add_comment(COUNTER_ISSUE, "hello", IDS["dave"], created_at=at(1))
        self.gh.edit_comment(c.id, "/claim T-002 v1", at(2))
        self.run_pass(5)
        self.assertEqual(self.state()["leases"], {})
        self.assertEqual(self.state()["requests"][str(c.id)]["decision"], "ignored")

    def test_partial_graphql_response_defers_instead_of_guessing(self):
        self.run_pass(0)
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        self.gh.graphql_partial.add(COUNTER_ISSUE)
        result = self.run_pass(5)
        self.assertEqual([d["decision"] for d in result.decisions], ["deferred"])
        self.gh.graphql_partial.clear()
        self.run_pass(20)
        self.assertEqual(self.state()["leases"]["T-002@v1"]["holder_login"], "bob-fixture")

    def test_busy_thread_cannot_starve_another(self):
        self.run_pass(0)
        for i in range(1000):
            self.gh.add_comment(PROOF_ISSUE, f"spam {i}", IDS["dave"], created_at=at(1))
        claim = self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(2))
        for minute in (5, 20):
            self.run_pass(minute)
            if str(claim.id) in self.state()["requests"]:
                break
        self.assertEqual(self.state()["requests"][str(claim.id)]["decision"], "granted")

    def test_task_thread_that_is_a_pull_request_is_skipped(self):
        self.gh.issues[COUNTER_ISSUE].is_pr = True
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        result = self.run_pass(5)
        self.assertTrue(any("not an issue" in e for e in result.report.errors))
        self.assertEqual(self.state()["leases"], {})

    def test_unsafe_markup_in_reviewed_text_is_escaped_on_the_board(self):
        edit_json(
            self.root / "mission" / "tasks" / "T-002.json",
            lambda t: t["revisions"][0].update(
                deliverable="<script>alert(1)</script> [click](javascript:alert(1)) | @everyone ![x](http://e/x.png)"
            ),
        )
        self.run_pass(0)
        text = self.gh.read_file("fleet-state", "BOARD.md")
        self.assertNotIn("<script>", text)
        self.assertNotIn("[click](", text)
        self.assertNotIn("@everyone", text)
        self.assertNotIn("![x](", text)
        self.assertEqual(safe_login("<img src=x>"), "`(invalid login)`")
        self.assertEqual(md_inline("a|b"), "a\\|b")

    def test_board_and_status_share_one_snapshot(self):
        self.run_pass(0)
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        self.run_pass(5)
        snap = json.loads(self.gh.read_file("fleet-state", "state.json"))
        self.assertEqual(self.gh.read_file("fleet-state", "BOARD.md"), board.render(snap))
        view = snapshot.task_status(snap, "T-002", at(6))
        self.assertEqual(view["work_status"], "claimed")
        self.assertEqual(snapshot.task_status(snap, "T-002", at(5 + 121))["work_status"], "available")


if __name__ == "__main__":
    unittest.main()

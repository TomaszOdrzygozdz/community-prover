"""Recovery: broken pagination, rejected pushes, concurrent writers, crashes, throttling."""

import json
import unittest

from helpers import COUNTER_ISSUE, IDS, PROOF_ISSUE, REPO, CatalogCase, at

from fleet import reconcile
from fleet.fake import FakeGitHub
from fleet.github import GitHubError
from fleet.reconcile import GitHubStateStore


class Live(CatalogCase):
    config = {"page_size": 50, "max_comments_per_thread_per_run": 100}

    def setUp(self):
        super().setUp()
        self.gh = FakeGitHub(REPO)
        for title in ("proposal", "T-001 thread", "T-002 thread"):
            self.gh.add_issue(title, "", ["task"], IDS["carol"], created_at=at(-60))
        self.store = GitHubStateStore(self.gh, "fleet-state")

    def run_pass(self, minute, store=None):
        return reconcile.run(self.gh, store or self.store, self.catalog(), lambda: at(minute), "main", "c0")

    def state(self):
        return json.loads(self.gh.read_file("fleet-state", "state.json"))["state"]

    def grants(self):
        return [e for e in self.state()["events"] if e["type"] == "granted"]


class Pagination(Live):
    def test_failed_page_is_not_consumed_and_the_next_pass_catches_up(self):
        self.run_pass(0)  # activates the tasks
        for i in range(60):
            self.gh.add_comment(COUNTER_ISSUE, f"note {i}", IDS["carol"], created_at=at(1))
        early = self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["dave"], created_at=at(2))
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(3))
        # The second page of the counterexample thread fails.
        self.gh.page_counter.clear()
        self.gh.fail_comment_page[(COUNTER_ISSUE, 1)] = GitHubError(502, "Bad Gateway")
        result = self.run_pass(5)
        self.assertTrue(any("Bad Gateway" in e for e in result.report.errors))
        self.assertEqual(self.state()["leases"], {})  # neither claim was on a page that was read
        watermark = self.state()["threads"][str(COUNTER_ISSUE)]["watermark"]
        self.assertEqual(watermark[0], at(1))  # only the first, complete page is consumed
        self.run_pass(20)
        state = self.state()
        self.assertEqual(state["leases"]["T-002@v1"]["receipt"], early.id)  # earlier claim was not skipped
        self.assertEqual(state["requests"][str(early.id + 1)]["decision"], "denied")

    def test_deleted_cursor_comment_rereads_from_the_start(self):
        self.run_pass(0)
        note = self.gh.add_comment(COUNTER_ISSUE, "hello", IDS["carol"], created_at=at(1))
        self.run_pass(5)
        self.gh.delete_comment(note.id)
        claim = self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(6))
        result = self.run_pass(10)
        self.assertTrue(any("cursor rejected" in e for e in result.report.errors))
        self.assertEqual(self.state()["leases"]["T-002@v1"]["receipt"], claim.id)


class Pushes(Live):
    def test_rejected_push_is_recomputed_without_double_grant(self):
        self.run_pass(0)
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        self.gh.reject_next_push = 1
        result = self.run_pass(5)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(len(self.grants()), 1)

    def test_concurrent_writer_wins_race_and_loser_recomputes(self):
        self.run_pass(0)
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        test = self

        class RacingStore(GitHubStateStore):
            raced = False

            def write(self, files, parent, message):
                if not self.raced:
                    self.raced = True
                    test.run_pass(5)  # another run commits first, from the same inputs
                return super().write(files, parent, message)

        result = self.run_pass(6, store=RacingStore(self.gh, "fleet-state"))
        self.assertEqual(result.attempts, 2)
        self.assertEqual(len(self.grants()), 1)
        self.assertEqual(result.decisions, [])  # the winner already decided the claim
        history = self.gh.history("fleet-state")
        for newer, older in zip(history, history[1:], strict=False):  # linear, fast-forward only
            self.assertEqual(self.gh.objects[newer]["parent"], older)

    def test_crash_after_successful_push_does_not_duplicate(self):
        self.run_pass(0)
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        self.gh.crash_after_push = 1
        with self.assertRaises(ConnectionError):
            self.run_pass(5)
        result = self.run_pass(20)
        self.assertEqual(result.decisions, [])
        self.assertEqual(len(self.grants()), 1)

    def test_delayed_run_catches_up(self):
        self.run_pass(0)
        self.gh.add_comment(PROOF_ISSUE, "/claim T-001 v1", IDS["alice"], created_at=at(1))
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(2))
        result = self.run_pass(95)  # scheduled runs were skipped for an hour and a half
        self.assertEqual(sorted(d["decision"] for d in result.decisions), ["granted", "granted"])

    def test_throttling_stops_the_pass_without_losing_requests(self):
        self.run_pass(0)
        self.gh.add_comment(COUNTER_ISSUE, "/claim T-002 v1", IDS["bob"], created_at=at(1))
        self.gh.throttle_after = (
            self.gh.calls + 2
        )  # the state read (2 calls) succeeds, the first page is throttled
        result = self.run_pass(5)
        self.assertTrue(result.report.throttled)
        self.gh.throttle_after = None
        self.run_pass(20)
        self.assertEqual(len(self.grants()), 1)

    def test_unchanged_state_is_not_rewritten_within_the_heartbeat(self):
        self.run_pass(0)
        heads = len(self.gh.history("fleet-state"))
        self.assertFalse(self.run_pass(15).written)
        self.assertEqual(len(self.gh.history("fleet-state")), heads)
        self.assertTrue(self.run_pass(61).written)


if __name__ == "__main__":
    unittest.main()

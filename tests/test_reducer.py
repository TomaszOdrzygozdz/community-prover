"""Arbitration rules of the pure reducer, with fixture identities and a fixture clock."""

import unittest

from helpers import COUNTER_ISSUE, PROOF_ISSUE, CatalogCase, at, cmt

from fleet.reducer import Batch, empty_state, reduce


def batch(issue, *comments):
    return Batch(issue, list(comments))


class ReducerCase(CatalogCase):
    def activate(self, catalog=None):
        """First pass: tasks become active at at(0)."""
        state, _ = reduce(empty_state(), [], catalog or self.catalog(), at(0))
        return state

    def decisions_by_id(self, decisions):
        return {d["comment_id"]: d["decision"] for d in decisions}


class SimultaneousClaims(ReducerCase):
    def test_exactly_one_grant_in_creation_order_and_replay_is_a_no_op(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        same_second = at(5)
        b = batch(
            COUNTER_ISSUE,
            cmt(902, COUNTER_ISSUE, "bob", "/claim T-002 v1", same_second),
            cmt(901, COUNTER_ISSUE, "alice", "/claim T-002 v1", same_second),
        )
        state, decisions = reduce(state, [b], catalog, at(7))
        self.assertEqual(self.decisions_by_id(decisions), {901: "granted", 902: "denied"})
        self.assertEqual(state["leases"]["T-002@v1"]["holder_login"], "alice-fixture")
        self.assertEqual(state["leases"]["T-002@v1"]["granted_at"], at(7))  # lease starts at reconciliation
        self.assertIn("held until", state["requests"]["902"]["reason"])

        replayed, again = reduce(state, [b], catalog, at(8))
        self.assertEqual(again, [])
        self.assertEqual(replayed["leases"], state["leases"])
        self.assertEqual(replayed["requests"], state["requests"])

    def test_one_active_claim_per_account(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        state, decisions = reduce(
            state,
            [
                batch(PROOF_ISSUE, cmt(901, PROOF_ISSUE, "alice", "/claim T-001 v1", at(5))),
                batch(COUNTER_ISSUE, cmt(902, COUNTER_ISSUE, "alice", "/claim T-002 v1", at(6))),
            ],
            catalog,
            at(7),
        )
        self.assertEqual(self.decisions_by_id(decisions), {901: "granted", 902: "denied"})
        self.assertIn("maximum number", state["requests"]["902"]["reason"])

    def test_redundant_claim(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        state, decisions = reduce(
            state,
            [
                batch(
                    COUNTER_ISSUE,
                    cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5)),
                    cmt(902, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(6)),
                )
            ],
            catalog,
            at(7),
        )
        self.assertEqual(self.decisions_by_id(decisions), {901: "granted", 902: "redundant"})
        self.assertEqual(state["leases"]["T-002@v1"]["receipt"], 901)


class ExpiryRevisionsAndStaleReleases(ReducerCase):
    def test_expiry_then_new_claimant_then_stale_release_cannot_remove_it(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        state, _ = reduce(
            state,
            [
                batch(
                    COUNTER_ISSUE,
                    cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5)),
                    cmt(902, COUNTER_ISSUE, "dave", "/claim T-002 v1", at(6)),
                )
            ],
            catalog,
            at(7),
        )
        self.assertEqual(state["requests"]["902"]["decision"], "denied")
        # Two hours later the lease has expired on the server clock; dave's old denial does not revive.
        state, decisions = reduce(state, [], catalog, at(7 + 120))
        self.assertEqual(state["leases"], {})
        self.assertEqual(decisions, [])
        self.assertEqual([e["type"] for e in state["events"]], ["granted", "expired"])
        # alice claims anew; bob's delayed release of his old receipt arrives afterwards.
        state, decisions = reduce(
            state,
            [
                batch(
                    COUNTER_ISSUE,
                    cmt(903, COUNTER_ISSUE, "alice", "/claim T-002 v1", at(130)),
                    cmt(904, COUNTER_ISSUE, "bob", "/release T-002 v1 901", at(131)),
                )
            ],
            catalog,
            at(135),
        )
        self.assertEqual(self.decisions_by_id(decisions), {903: "granted", 904: "rejected"})
        self.assertEqual(state["leases"]["T-002@v1"]["receipt"], 903)

    def test_only_the_receipt_owner_releases(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        state, _ = reduce(
            state,
            [batch(COUNTER_ISSUE, cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5)))],
            catalog,
            at(7),
        )
        state, decisions = reduce(
            state,
            [
                batch(
                    COUNTER_ISSUE,
                    cmt(
                        902, COUNTER_ISSUE, "dave", "/release T-002 v1 901", at(8)
                    ),  # right receipt, wrong account
                    cmt(
                        903, COUNTER_ISSUE, "bob", "/release T-002 v1 999", at(9)
                    ),  # right account, wrong receipt
                    cmt(904, COUNTER_ISSUE, "bob", "/release T-002 v1 901", at(10)),
                )
            ],
            catalog,
            at(12),
        )
        self.assertEqual(self.decisions_by_id(decisions), {902: "rejected", 903: "rejected", 904: "released"})
        self.assertEqual(state["leases"], {})

    def test_revision_retires_lease_and_old_revision_claims_are_stale(self):
        state = self.activate()
        state, _ = reduce(
            state,
            [batch(COUNTER_ISSUE, cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5)))],
            self.catalog(),
            at(7),
        )
        self.revise_task("T-002")
        revised = self.catalog()
        state, decisions = reduce(
            state,
            [
                batch(
                    COUNTER_ISSUE,
                    cmt(902, COUNTER_ISSUE, "dave", "/claim T-002 v1", at(20)),
                    cmt(903, COUNTER_ISSUE, "dave", "/claim T-002 v2", at(21)),  # before v2 was published
                )
            ],
            revised,
            at(22),
        )
        self.assertNotIn("T-002@v1", state["leases"])
        self.assertEqual(state["events"][-1]["type"], "revoked")
        self.assertEqual(self.decisions_by_id(decisions), {902: "rejected", 903: "ignored"})
        self.assertIn("stale revision", state["requests"]["902"]["reason"])
        self.assertIn("before T-002@v2 was activated", state["requests"]["903"]["reason"])
        state, decisions = reduce(
            state,
            [batch(COUNTER_ISSUE, cmt(904, COUNTER_ISSUE, "bob", "/claim T-002 v2", at(30)))],
            revised,
            at(31),
        )
        self.assertEqual(self.decisions_by_id(decisions), {904: "granted"})

    def test_stale_claims_are_ignored(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        state, decisions = reduce(
            state,
            [batch(COUNTER_ISSUE, cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5)))],
            catalog,
            at(5 + 3 * 24 * 60),
        )  # recovered job, three days late
        self.assertEqual(self.decisions_by_id(decisions), {901: "ignored"})
        self.assertEqual(state["leases"], {})


class NoisyInput(ReducerCase):
    def test_edited_hidden_authorless_fake_and_misplaced_commands(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        state, decisions = reduce(
            state,
            [
                batch(
                    COUNTER_ISSUE,
                    cmt(901, COUNTER_ISSUE, "dave", "/claim T-002 v1", at(5), edit_check="edited"),
                    cmt(902, COUNTER_ISSUE, "dave", "/claim T-002 v1", at(6), minimized=True),
                    cmt(903, COUNTER_ISSUE, "nobody", "/claim T-002 v1", at(7)),
                    cmt(904, COUNTER_ISSUE, "dave", "/accept A-0001", at(8)),
                    cmt(905, COUNTER_ISSUE, "dave", "/claim T-001 v1", at(9)),
                    cmt(906, COUNTER_ISSUE, "dave", "/claim T-099 v1", at(10)),
                    cmt(907, COUNTER_ISSUE, "dave", "> /claim T-002 v1", at(11)),
                ),
            ],
            catalog,
            at(12),
        )
        self.assertEqual(
            self.decisions_by_id(decisions),
            {
                901: "ignored",
                902: "ignored",
                903: "ignored",
                904: "ignored",
                905: "rejected",
                906: "rejected",
            },
        )
        self.assertEqual(state["leases"], {})
        self.assertNotIn("907", state["requests"])  # quoted text is discussion, not a request
        self.assertEqual(state["threads"][str(COUNTER_ISSUE)]["watermark"], [at(11), 907])

    def test_unknown_edit_status_defers_the_thread(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        first = cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5), edit_check="unknown")
        rival = cmt(902, COUNTER_ISSUE, "dave", "/claim T-002 v1", at(6))
        state, decisions = reduce(state, [batch(COUNTER_ISSUE, first, rival)], catalog, at(7))
        self.assertEqual(self.decisions_by_id(decisions), {901: "deferred"})
        self.assertEqual(state["leases"], {})  # the later rival was not granted ahead of bob
        self.assertNotIn(str(COUNTER_ISSUE), state["threads"])  # nothing consumed
        known = cmt(901, COUNTER_ISSUE, "bob", "/claim T-002 v1", at(5))
        state, decisions = reduce(state, [batch(COUNTER_ISSUE, known, rival)], catalog, at(22))
        self.assertEqual(self.decisions_by_id(decisions), {901: "granted", 902: "denied"})

    def test_submissions_are_recorded_without_a_lease(self):
        catalog = self.catalog()
        state = self.activate(catalog)
        result = cmt(
            901,
            COUNTER_ISSUE,
            "dave",
            "### Research result",
            at(5),
            submission={"task_id": "T-002", "task_revision": "v1", "Kind": "counterexample"},
        )
        state, _ = reduce(state, [batch(COUNTER_ISSUE, result)], catalog, at(7))
        self.assertEqual(state["submissions"]["901"]["author_login"], "dave-fixture")
        self.assertNotIn("body", state["submissions"]["901"])


if __name__ == "__main__":
    unittest.main()

"""Catalog validation and mathematical-status authority."""

import unittest

from helpers import ROOT, CatalogCase, at, edit_json

from fleet import progress
from fleet.catalog import CatalogError, load_catalog
from fleet.util import dump_json, write_text


def artifact(art_id, kind, contributor, target="EULER-NC@v1", task="T-002@v1", revision="v1"):
    return {
        "id": art_id,
        "current": revision,
        "revisions": [
            {
                "revision": revision,
                "target": target,
                "task": task,
                "contributor": contributor,
                "agent": None,
                "kind": kind,
                "claim": "claim",
                "assumptions": ["a"],
                "evidence": ["https://example.org/e"],
                "gaps": "none known",
                "source": f"https://github.com/o/r/issues/3#issuecomment-{art_id[-1]}",
                "submitted_at": at(30),
                "body": None,
            }
        ],
    }


def review(review_id, art_ref, reviewer, decision="accept", effect="refutes"):
    return {
        "id": review_id,
        "artifact": art_ref,
        "reviewer": reviewer,
        "decision": decision,
        "effect": effect,
        "rationale": "checked",
        "date": at(60),
    }


BOB = {"login": "bob-fixture", "id": 1002}
CAROL = {"login": "carol-steward", "id": 1003}
DAVE = {"login": "dave-fixture", "id": 1004}


class Validation(CatalogCase):
    def put(self, folder, record):
        write_text(self.root / folder / f"{record['id']}.json", dump_json(record))

    def errors(self):
        with self.assertRaises(CatalogError) as ctx:
            load_catalog(self.root)
        return "\n".join(ctx.exception.errors)

    def test_starting_scenario_is_valid(self):
        catalog = self.catalog()
        self.assertEqual(sorted(catalog.tasks), ["T-001", "T-002"])
        self.assertEqual(catalog.task_threads(), {2: "T-001", 3: "T-002"})

    def test_repository_catalog_is_valid(self):
        if (ROOT / "mission" / "mission.json").exists():
            load_catalog(ROOT)

    def test_broken_references_and_types(self):
        edit_json(
            self.root / "mission" / "tasks" / "T-001.json",
            lambda t: t["revisions"][0].update(target="NOPE@v1", issue="2", kind="vote", related=["T-404"]),
        )
        text = self.errors()
        for fragment in (
            "target NOPE@v1 does not exist",
            "'issue' must be",
            "'kind' must be",
            "related task 'T-404'",
        ):
            self.assertIn(fragment, text)

    def test_one_current_revision_and_separate_threads(self):
        def two_active(t):
            second = dict(t["revisions"][0], revision="v2")
            t["revisions"].append(second)

        edit_json(self.root / "mission" / "tasks" / "T-001.json", two_active)
        edit_json(self.root / "mission" / "tasks" / "T-002.json", lambda t: t["revisions"][0].update(issue=2))
        text = self.errors()
        self.assertIn("only the current revision may be active", text)
        self.assertIn("give separate tasks separate threads", text)

    def test_target_revision_requires_tasks_to_follow(self):
        def revise(target):
            new = dict(target["revisions"][0], revision="v2", previous="v1", statement="changed statement")
            target["revisions"].append(new)
            target["current"] = "v2"

        edit_json(self.root / "mission" / "targets" / "EULER-NC.json", revise)
        self.assertIn("retire this task revision or add a new one", self.errors())

    def test_review_authority(self):
        self.put("research/artifacts", artifact("A-0001", "counterexample", BOB))
        self.put("research/artifacts", artifact("A-0002", "proof", CAROL))
        self.put("research/reviews", review("R-0001", "A-0001@v1", DAVE))  # not a steward
        self.put(
            "research/reviews", review("R-0002", "A-0002@v1", CAROL, effect="establishes")
        )  # self-review
        self.put("research/reviews", review("R-0003", "A-0002@v1", CAROL, effect="refutes"))  # wrong kind
        self.put("research/reviews", review("R-0004", "A-0001@v1", CAROL, decision="needs-work"))
        text = self.errors()
        self.assertIn("R-0001.json: the reviewer is not a steward", text)
        self.assertIn("R-0002.json: a status-changing review needs an independent reviewer", text)
        self.assertIn("R-0003.json: effect 'refutes' requires a 'counterexample' artifact", text)
        self.assertIn("R-0004.json: an effect is only recorded by an 'accept' decision", text)


class MathStatus(CatalogCase):
    def put(self, folder, record):
        write_text(self.root / folder / f"{record['id']}.json", dump_json(record))

    def test_only_an_accepted_review_of_the_current_revision_refutes(self):
        self.put("research/artifacts", artifact("A-0001", "counterexample", BOB))
        self.assertEqual(self.catalog().math_status("EULER-NC@v1")["status"], "question")  # candidate only
        self.put("research/reviews", review("R-0001", "A-0001@v1", CAROL))
        catalog = self.catalog()
        self.assertEqual(catalog.math_status("EULER-NC@v1")["status"], "refuted")
        self.assertEqual(catalog.math_status("EULER@v1")["status"], "known-result")  # original intact

        def revise(a):
            a["revisions"].append(dict(a["revisions"][0], revision="v2", claim="changed"))
            a["current"] = "v2"

        edit_json(self.root / "research" / "artifacts" / "A-0001.json", revise)
        self.assertEqual(
            self.catalog().math_status("EULER-NC@v1")["status"], "question"
        )  # needs a new review

    def test_finished_tasks_and_rejections_do_not_change_status(self):
        for task_id in ("T-001", "T-002"):
            edit_json(
                self.root / "mission" / "tasks" / f"{task_id}.json",
                lambda t: t["revisions"][0].update(
                    status="retired", retired_reason="all assigned work completed"
                ),
            )
        self.put("research/artifacts", artifact("A-0001", "proof", BOB, task="T-001@v1"))
        self.put("research/reviews", review("R-0001", "A-0001@v1", CAROL, decision="reject", effect=None))
        self.assertEqual(self.catalog().math_status("EULER-NC@v1")["status"], "question")

    def test_changed_premise_flags_dependent_work(self):
        self.put("research/artifacts", artifact("A-0001", "partial-result", BOB))
        self.revise_task("T-002")
        flags = self.catalog().flagged_work()
        self.assertEqual(flags[0]["record"], "A-0001@v1")
        self.assertIn("retired", flags[0]["reason"])


class ProgressBlock(CatalogCase):
    def test_hand_edited_graph_is_detected(self):
        path = self.root / "research" / "PROGRESS.md"
        _, fresh = progress.render_file(self.catalog(), path)
        path.write_text(fresh)
        self.assertEqual(progress.render_file(self.catalog(), path)[0], fresh)
        path.write_text(fresh.replace("open question", "REFUTED (reviewed)"))
        current, regenerated = progress.render_file(self.catalog(), path)
        self.assertNotEqual(current, regenerated)

    def test_graph_refuses_unvalidated_identifiers(self):
        with self.assertRaises(ValueError):
            progress._node('EULER"]; click X "javascript:alert(1)@v1')


if __name__ == "__main__":
    unittest.main()

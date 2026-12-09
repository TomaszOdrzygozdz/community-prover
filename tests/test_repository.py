"""Repository-level contract: workflow hardening, entry links, templates and prompts."""

import re
import unittest

from helpers import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"


def text(path):
    return path.read_text(encoding="utf-8")


class Workflows(unittest.TestCase):
    def test_third_party_actions_are_pinned_to_commits(self):
        for path in WORKFLOWS.glob("*.yml"):
            for use in re.findall(r"uses:\s*(\S+)", text(path)):
                with self.subTest(workflow=path.name, uses=use):
                    self.assertRegex(use, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")

    def test_no_workflow_runs_on_issue_or_comment_events_or_with_target_privileges(self):
        for path in WORKFLOWS.glob("*.yml"):
            body = text(path)
            on_block = body.split("\non:", 1)[1].split("\npermissions:", 1)[0]
            with self.subTest(workflow=path.name):
                for trigger in (
                    "issues",
                    "issue_comment",
                    "pull_request_target",
                    "workflow_run",
                    "discussion",
                ):
                    self.assertNotRegex(on_block, rf"\n\s+{trigger}:")
                self.assertNotIn("secrets.", body)

    def test_reconcile_is_serialised_minimal_and_default_branch_only(self):
        body = text(WORKFLOWS / "reconcile.yml")
        self.assertIn("cancel-in-progress: false", body)
        self.assertIn("permissions: {}", body)
        job_permissions = re.findall(r"^\s{6}(\w[\w-]*): (read|write)", body, re.M)
        self.assertEqual(sorted(job_permissions), [("contents", "write"), ("issues", "read")])
        self.assertIn("github.event.repository.default_branch", body)
        self.assertIn("vars.FLEET_PAUSED != 'true'", body)
        self.assertIn('cron: "7,22,37,52 * * * *"', body)
        self.assertIn("workflow_dispatch:", body)

    def test_tests_workflow_is_read_only(self):
        body = text(WORKFLOWS / "tests.yml")
        self.assertRegex(body, r"permissions:\n\s+contents: read")
        self.assertNotIn("write", body)


class EntryPoints(unittest.TestCase):
    def test_readme_starts_with_the_three_links_then_connect_my_agent(self):
        lines = [ln for ln in text(ROOT / "README.md").splitlines() if ln.strip()]
        first = lines[1]
        self.assertEqual(
            re.findall(r"\*\*\[([^\]]+)\]", first), ["Suggest an idea", "Choose work", "Read progress"]
        )
        self.assertTrue(lines[2].startswith("**[Connect my agent]"))
        # Relative links keep working on forks and with any default branch name.
        for target in re.findall(r"\]\(([^)]+)\)", first + lines[2]):
            self.assertFalse(target.startswith("http"), target)
            self.assertNotIn("/main/", target)

    def test_relative_links_in_docs_point_at_existing_files(self):
        for path in [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *(ROOT / "docs").glob("*.md")]:
            for target in re.findall(r"\]\(([^)#?]+)[^)]*\)", text(path)):
                if target.startswith(("http", "../../", "mailto:")) or "OWNER" in target:
                    continue
                with self.subTest(doc=path.name, link=target):
                    self.assertTrue((path.parent / target).exists())

    def test_issue_forms_and_prompts_exist(self):
        for name in ("proposal.yml", "result.yml", "report.yml"):
            self.assertTrue((ROOT / ".github" / "ISSUE_TEMPLATE" / name).exists())
        self.assertIn('labels: ["proposal"]', text(ROOT / ".github" / "ISSUE_TEMPLATE" / "proposal.yml"))
        for role in ("coordinator", "worker", "exposition"):
            prompt = text(ROOT / "prompts" / f"{role}.md")
            self.assertIn("untrusted", prompt)
            self.assertIn("## Never", prompt)


if __name__ == "__main__":
    unittest.main()

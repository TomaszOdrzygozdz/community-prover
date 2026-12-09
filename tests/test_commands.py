import unittest

from fleet.commands import MAX_COMMAND_LENGTH, Command, parse


class ParseTest(unittest.TestCase):
    def test_exact_commands(self):
        self.assertEqual(parse("/claim T-002 v1"), Command("claim", "T-002", "v1"))
        self.assertEqual(parse("/claim T-002 v1\n"), Command("claim", "T-002", "v1"))
        self.assertEqual(parse("/release T-002 v1 583910"), Command("release", "T-002", "v1", 583910))

    def test_not_commands(self):
        for body in [
            "> /claim T-002 v1",  # quoted
            "```\n/claim T-002 v1\n```",  # fenced example
            "    /claim T-002 v1",  # indented code
            " /claim T-002 v1",  # not top-level
            "/claim T-002 v1\nthanks!",  # second line
            "please /claim T-002 v1",  # prose
            "I will /claim T-002 v1 later",
            "",
            None,
            "/claim T-002 v1" + " " * MAX_COMMAND_LENGTH,  # oversized
        ]:
            with self.subTest(body=body):
                self.assertIsNone(parse(body))

    def test_malformed_or_fake_commands_are_recorded_as_unsupported(self):
        for body in [
            "/claim t-002 v1",
            "/claim T-2 v1",
            "/accept A-0001",
            "/steward approve T-002",
            "/release T-002 v1",
            "/claim T-002 v1 extra",
        ]:
            with self.subTest(body=body):
                self.assertEqual(parse(body), Command("unsupported"))


if __name__ == "__main__":
    unittest.main()

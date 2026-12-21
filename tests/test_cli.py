"""End-to-end tests: run the real command in a subprocess, as a user would."""

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "silver_lining", *args], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding="utf-8", timeout=60)


class CliTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.input = self.path("input.csv")
        self.content = b"symbol,zip\nTP53,02134\n"
        with open(self.input, "wb") as file:
            file.write(self.content)

    def path(self, name):
        return os.path.join(self.folder, name)

    def assert_fails(self, code, text, *args):
        """The command exits with `code` and prints exactly one error line."""
        result = run_cli(*args)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertRegex(result.stderr, r"\Aerror: [^\n]+\n\Z")
        self.assertIn(text, result.stderr)


class BasicTests(CliTestCase):
    def test_version_and_help_succeed(self):
        version = run_cli("--version")
        self.assertEqual(version.returncode, 0)
        self.assertRegex(version.stdout, r"^silver-lining \d+\.\d+\.\d+\n$")
        for args in (["--help"], ["scan", "--help"], ["fix", "--help"], ["damage", "--help"]):
            with self.subTest(args=args):
                self.assertEqual(run_cli(*args).returncode, 0)

    def test_scan_is_the_default_command(self):
        explicit, implied = run_cli("scan", self.input), run_cli(self.input)
        self.assertEqual((explicit.returncode, explicit.stdout, explicit.stderr),
                         (implied.returncode, implied.stdout, implied.stderr))

    def test_columns_too_short_to_judge_are_named(self):
        """Two values can't show what a column is, so 'no damage' would overclaim."""
        result = run_cli("scan", self.input)
        self.assertEqual(result.returncode, 0)
        self.assertIn("2 columns had fewer than 8 values, too few to judge", result.stdout)
        self.assertIn("No damage found in the columns that were checked.", result.stdout)

    def test_debug_adds_a_traceback(self):
        missing = self.path("missing.csv")
        self.assertNotIn("Traceback", run_cli("scan", missing).stderr)
        self.assertIn("Traceback", run_cli("scan", missing, "--debug").stderr)

    def test_missing_input_exits_2(self):
        self.assert_fails(2, "file not found", "scan", self.path("missing.csv"))


class UsageErrorTests(CliTestCase):
    def test_bad_arguments_exit_3(self):
        cases = {
            "no arguments": ([], "no command"),
            "unknown option": (["scan", self.input, "--nope"], "--nope"),
            "abbreviated option": (["scan", self.input, "--rep", "r.json"], "--rep"),
            "fix without output": (["fix", self.input], "--output"),
            "confidence too high": (["scan", self.input, "--min-confidence", "1.1"], "1.1"),
            "confidence nan": (["scan", self.input, "--min-confidence", "nan"], "nan"),
            "confidence text": (["scan", self.input, "--min-confidence", "high"], "high"),
            "long delimiter": (["scan", self.input, "--delimiter", "::"], "::"),
            "quote delimiter": (["scan", self.input, "--delimiter", '"'], "delimiter"),
            "both header options": (["scan", self.input, "--header", "--no-header"], "--header"),
        }
        for name, (args, text) in cases.items():
            with self.subTest(name):
                self.assert_fails(3, text, *args)


class OverwriteTests(CliTestCase):
    """No path given by the user may ever replace the input file."""

    def tearDown(self):
        with open(self.input, "rb") as file:
            self.assertEqual(file.read(), self.content, "the input file was modified")

    def test_output_equal_to_input_exits_3(self):
        for command in ("fix", "damage"):
            with self.subTest(command):
                self.assert_fails(3, "output path is the input", command, self.input,
                                  "-o", self.input)

    def test_report_equal_to_input_exits_3(self):
        self.assert_fails(3, "report path is the input", "scan", self.input,
                          "--report", self.input)

    def test_output_spelled_differently_exits_3(self):
        detour = os.path.join(self.folder, ".", "input.csv")
        self.assert_fails(3, "output path is the input", "fix", self.input, "-o", detour)

    def test_output_linked_to_input_exits_3(self):
        for name, link in (("symlink", os.symlink), ("hard link", os.link)):
            with self.subTest(name):
                path = self.path(name)
                try:
                    link(self.input, path)
                except OSError as error:  # for example, Windows without privileges
                    self.skipTest(f"cannot create a {name} here: {error}")
                self.assert_fails(3, "output path is the input", "fix", self.input, "-o", path)

    def test_output_equal_to_report_exits_3(self):
        out = self.path("out")
        self.assert_fails(3, "same file", "fix", self.input, "-o", out, "--report", out)


if __name__ == "__main__":
    unittest.main()

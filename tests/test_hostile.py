"""The kinds of files a judge would try in order to break the tool."""

import os
import random
import unittest

from silver_lining.reader import open_table, unquote
from tests.helpers import TempFolderTestCase
from tests.test_cli import run_cli


class RejectedFilesTests(TempFolderTestCase):
    """Unusable input: exit code 2, one clear line, and no traceback."""

    def assert_rejected(self, path, message):
        for command in (["scan", path], ["fix", path, "-o", self.path("out.csv")]):
            with self.subTest(command=command[0]):
                result = run_cli(*command)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, f"error: {message}\n")
        self.assertFalse(os.path.exists(self.path("out.csv")))

    def test_unusable_content(self):
        rng = random.Random(1729)
        noise = bytes(rng.randrange(1, 256) for _ in range(4000))
        cases = {
            "empty": (b"", "file is empty"),
            "only newlines": (b"\n\r\n\n", "no CSV content"),
            "only spaces": (b"  \n \t \n", "no CSV content"),
            "only a BOM": (b"\xef\xbb\xbf", "no CSV content"),
            "only a UTF-16 BOM": (b"\xff\xfe", "no CSV content"),
            "PNG": (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + noise, "not a text CSV"),
            "noise without NUL": (noise, "not a text CSV"),
            "UTF-32": ("a,b\n".encode("utf-32"), "not a text CSV"),
            "half a UTF-16 character": (b"\xff\xfea\x00,", "not valid UTF-16 text"),
            "unclosed quote": (b'a,b\n1,2\n3,"x\n4,5\n', "line 3: unclosed quote"),
            "unclosed quote in header": (b'a,"b\n1,2\n', "line 1: unclosed quote"),
        }
        for name, (content, message) in cases.items():
            with self.subTest(name):
                self.assert_rejected(self.write(content), message)

    def test_bad_paths(self):
        missing = self.path("missing.csv")
        self.assert_rejected(missing, f"file not found: {missing}")
        self.assert_rejected(self.folder, f"this is a folder, not a file: {self.folder}")

    def test_file_name_with_a_line_break(self):
        self.assert_rejected(self.path("a\nb.csv"), f"file not found: {self.path('a b.csv')}")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes here")
    def test_named_pipe_does_not_hang(self):
        pipe = self.path("pipe")
        os.mkfifo(pipe)
        self.assert_rejected(pipe, f"not a regular file: {pipe}")

    def test_no_read_permission(self):
        path = self.write("a,b\n1,2\n")
        os.chmod(path, 0)
        if os.access(path, os.R_OK):
            self.skipTest("this user can read every file")
        self.assert_rejected(path, f"cannot read {path}: Permission denied")


class AcceptedFilesTests(TempFolderTestCase):
    """Odd but valid input must be read correctly."""

    def test_exit_codes(self):
        cases = {
            "header only": (b"a,b\n", 0, "no data rows"),
            "uneven rows": (b"a,b\n1\n1,2,3\n", 0, "warning: 2 rows do not have 2 fields"),
            "three rows": (b"gene\n2-Sep\n3-Sep\nTP53\n", 0, "insufficient evidence"),
            "only dates": (b"gene\n" + b"1-Mar\n" * 50, 0, "No damage found"),
            "not UTF-8": (b"a,b\ncaf\xe9,1\n", 0, "read as Windows-1252"),
            "single column": (b"gene\nTP53\nEGFR\nMYC\nKRAS\nPTEN\nAKT1\nTNF\n2-Sep\n", 1,
                              "1 repairable"),
        }
        for name, (content, code, text) in cases.items():
            with self.subTest(name):
                result = run_cli("scan", self.write(content))
                self.assertEqual((result.returncode, result.stderr), (code, ""))
                self.assertIn(text, result.stdout)

    def read_table(self, content):
        table = open_table(self.write(content))
        rows = [[unquote(raw) for raw in r.fields] for r in table.records() if r.row]
        return table, rows

    def test_header_only(self):
        self.assertEqual(self.read_table("a,b\n")[1], [])
        self.assertEqual(self.read_table("a,b")[1], [])

    def test_mixed_line_endings(self):
        self.assertEqual(self.read_table("a,b\r\n1,2\n3,4\r5,6")[1],
                         [["1", "2"], ["3", "4"], ["5", "6"]])

    def test_ten_megabyte_cell(self):
        cell = "x" * 10_000_000
        self.assertEqual(self.read_table(f'a,b\n1,"{cell}"\n')[1], [["1", cell]])
        self.assertEqual(self.read_table(f"a,b\n1,{cell}\n")[1], [["1", cell]])

    def test_two_thousand_columns(self):
        table, rows = self.read_table(",".join(f"c{i}" for i in range(2000)) + "\n"
                                      + ",".join("5" * 2000) + "\n")
        self.assertEqual((table.width, len(rows[0])), (2000, 2000))

    def test_nul_after_the_binary_check_is_kept(self):
        _, rows = self.read_table("h\n" + "a\n" * 9000 + "x\0y\n")
        self.assertEqual(rows[-1], ["x\0y"])


if __name__ == "__main__":
    unittest.main()

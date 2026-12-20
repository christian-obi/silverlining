"""The kinds of files a judge would try in order to break the tool."""

import contextlib
import io
import os
import random
import subprocess
import sys
import unittest
from unittest import mock

from silver_lining.cli import main
from silver_lining.reader import open_table, unquote
from tests.helpers import TempFolderTestCase
from tests.test_cli import ROOT, run_cli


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
            "zero byte in text": (b"a,b\n1,\x002\n", "not a text CSV"),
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


class FuzzTests(TempFolderTestCase):
    """Whatever the bytes, the tool ends with a documented exit code."""

    def run_main(self, content):
        out = self.path("out.csv")
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["fix", self.write(content), "-o", out, "--report", self.path("r.json"),
                         "--min-confidence", "0"])
        self.assertIn(code, (0, 1, 2), (content, stderr.getvalue()))
        self.assertEqual(stderr.getvalue().count("\n"), 1 if code == 2 else 0)
        return code

    def test_random_bytes_in_damaged_files(self):
        rng = random.Random(1729)
        rows = ["gene,zip,imei,code,due,text"]
        for i in range(12):
            rows.append(f"{rng.choice(['TP53', 'EGFR', 'MYC', 'KRAS', 'PTEN', 'AKT1'])},1000{i % 9},"
                        f"3.59877E+14,{i % 9}A{i % 7},2024-03-{i + 10},cafÃ©")
        rows.append('2-Sep,2134,359876543210123000,2.00E+05,45352,"don\u00e2\u20ac\u2122t"')
        original = "\n".join(rows).encode("utf-8")
        codes = set()
        for _ in range(1500):
            content = bytearray(original)
            for _ in range(rng.randrange(1, 12)):
                position = rng.randrange(len(content))
                action = rng.randrange(3)
                if action == 0:
                    content[position] = rng.randrange(256)
                elif action == 1:
                    del content[position:position + rng.randrange(1, 30)]
                else:
                    content[position:position] = rng.choice((b'"', b"\n", b",", b"\xff", b";" * 20))
            codes.add(self.run_main(bytes(content)))
        self.assertEqual(codes, {0, 1, 2})  # so the fuzzing reached every outcome

    def test_pure_noise(self):
        rng = random.Random(1729)
        for _ in range(500):
            self.run_main(bytes(rng.randrange(256) for _ in range(rng.randrange(60))))


class InterruptionTests(TempFolderTestCase):
    def test_closed_pipe(self):
        source = self.write("a,b\n" + "1,2\n" * 9)
        read_end, write_end = os.pipe()
        os.close(read_end)  # like `| head -1` after head has finished
        try:
            result = subprocess.run([sys.executable, "-m", "silver_lining", "scan", source],
                                    cwd=ROOT, stdout=write_end, stderr=subprocess.PIPE,
                                    timeout=60)
        finally:
            os.close(write_end)
        self.assertEqual((result.returncode, result.stderr), (0, b""))

    def test_unexpected_errors_and_ctrl_c(self):
        source = self.write("a,b\n1,2\n")
        for error, code, text in ((RuntimeError("x"), 4, "has a bug (RuntimeError)"),
                                  (KeyboardInterrupt(), 130, "stopped")):
            with self.subTest(code=code):
                stderr = io.StringIO()
                with mock.patch("silver_lining.cli.open_table", side_effect=error), \
                        contextlib.redirect_stderr(stderr):
                    self.assertEqual(main(["scan", source]), code)
                self.assertRegex(stderr.getvalue(), r"\Aerror: [^\n]+\n\Z")
                self.assertIn(text, stderr.getvalue())

    def test_output_that_cannot_be_written(self):
        source = self.write("a,b\n1,2\n")
        missing = os.path.join(self.folder, "missing", "file")
        for args in (["fix", source, "-o", missing], ["fix", source, "-o", self.folder],
                     ["damage", source, "-o", missing], ["scan", source, "--report", missing]):
            with self.subTest(args=args[0]):
                result = run_cli(*args)
                self.assertEqual(result.returncode, 2)
                self.assertRegex(result.stderr, r"\Aerror: cannot write [^\n]+\n\Z")
        self.assertEqual(os.listdir(self.folder), ["input.csv"])


if __name__ == "__main__":
    unittest.main()

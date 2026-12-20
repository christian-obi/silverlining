"""The second promise: nothing changes except the repaired cells."""

import os
import random
import stat
import unittest

from silver_lining.errors import InputError, OutputError
from silver_lining.reader import open_table, unquote
from silver_lining.repair import atomic_writer, write_copy
from tests.helpers import TempFolderTestCase


def no_repairs(record):
    return {}


class ByteExactTests(TempFolderTestCase):
    def copy(self, content, repairs=no_repairs, **options):
        out = self.path("out.csv")
        write_copy(open_table(self.write(content), **options), out, repairs)
        return self.read(out)

    def test_no_repairs_means_identical_bytes(self):
        text = 'a,"b ""q""",c\r\n\r\n1,"two\r\nlines",é\n ragged\rlast,"",x'
        contents = {
            "utf-8": text.encode("utf-8"),
            "utf-8 BOM": text.encode("utf-8-sig"),
            "utf-16 LE": b"\xff\xfe" + text.encode("utf-16-le"),
            "utf-16 BE": b"\xfe\xff" + text.encode("utf-16-be"),
            "cp1252": text.encode("cp1252"),
            "every high byte": b"h,i\n" + bytes(range(128, 256)) + b",x\n",
            "broken UTF-8": "h\ncafé é\n".encode() + b"\xff\n",
            "trailing blanks": b"a,b\n1,2\n\n\n",
            "text after quotes": b'a,b\n"x"y,"1" \n',
        }
        for name, content in contents.items():
            with self.subTest(name):
                self.assertEqual(self.copy(content), content)

    def test_no_repairs_on_random_bytes(self):
        rng = random.Random(1729)
        alphabet = [b"a", b"1", b",", b";", b'"', b'"', b"\n", b"\r\n", b"\r", b" ",
                    "é".encode(), b"\xe9", b"\x81", b"\t"]
        copied = 0
        for _ in range(1500):
            content = b"".join(rng.choice(alphabet) for _ in range(rng.randrange(1, 40)))
            try:
                result = self.copy(content)
            except InputError:
                continue
            copied += 1
            self.assertEqual(result, content)
        self.assertGreater(copied, 500)

    def test_only_the_repaired_cell_changes(self):
        content = b'\xef\xbb\xbfgene,"n"\r\n2-Sep, 1\n"2-Sep","x"\r\nTP53,3'

        def fix_genes(record):
            return {0: "SEPT2"} if unquote(record.fields[0]) == "2-Sep" else {}

        self.assertEqual(self.copy(content, fix_genes),
                         b'\xef\xbb\xbfgene,"n"\r\nSEPT2, 1\n"SEPT2","x"\r\nTP53,3')


class OutputSafetyTests(TempFolderTestCase):
    def test_failure_keeps_the_old_file_and_leaves_no_rubbish(self):
        # The unclosed quote is found after the first rows have been written.
        source = self.write('a,b\n' + '1,2\n' * 50 + '3,"x\n')
        out = self.write(b"old result", "out.csv")
        with self.assertRaisesRegex(InputError, "line 52: unclosed quote"):
            write_copy(open_table(source), out, no_repairs)
        self.assertEqual(self.read(out), b"old result")
        self.assertEqual(sorted(os.listdir(self.folder)), ["input.csv", "out.csv"])

    def test_ctrl_c_leaves_no_rubbish(self):
        with self.assertRaises(KeyboardInterrupt):
            with atomic_writer(self.path("out.csv"), "utf-8") as file:
                file.write("half")
                raise KeyboardInterrupt
        self.assertEqual(os.listdir(self.folder), [])

    def test_bad_output_paths(self):
        table = open_table(self.write("a,b\n1,2\n"))
        for path in (self.folder, os.path.join(self.folder, "missing", "out.csv")):
            with self.subTest(path=path), self.assertRaisesRegex(OutputError, "cannot write"):
                write_copy(table, path, no_repairs)

    @unittest.skipIf(os.name == "nt", "Windows has no POSIX permissions")
    def test_permissions(self):
        with atomic_writer(self.path("new"), "utf-8") as file:
            file.write("x")
        with open(self.path("ordinary"), "w"):
            pass
        self.assertEqual(os.stat(self.path("new")).st_mode,
                         os.stat(self.path("ordinary")).st_mode)
        os.chmod(self.path("new"), 0o640)
        with atomic_writer(self.path("new"), "utf-8") as file:
            file.write("y")
        self.assertEqual(stat.S_IMODE(os.stat(self.path("new")).st_mode), 0o640)


if __name__ == "__main__":
    unittest.main()

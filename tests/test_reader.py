"""Tests for format detection and for the raw record splitter."""

import csv
import io
import os
import random
import unittest
from unittest import mock

from silver_lining import reader
from silver_lining.errors import InputError
from silver_lining.reader import RaggedRows, open_table, quote_like, split_records, unquote
from tests.helpers import TempFolderTestCase


def split(text, delimiter=","):
    return list(split_records(io.StringIO(text, newline=""), delimiter))


def values(text, delimiter=","):
    return [[unquote(raw) for raw in fields] for _, fields, _ in split(text, delimiter)]


class SplitterTests(unittest.TestCase):
    def test_plain_and_quoted_fields(self):
        cases = {
            "a,b\n": [["a", "b"]],
            "a,,\n": [["a", "", ""]],
            '"a,b",c\n': [["a,b", "c"]],
            '"say ""hi""",x\n': [['say "hi"', "x"]],
            '"two\nlines",x\n': [["two\nlines", "x"]],
            '"ends with break\n",x\n': [["ends with break\n", "x"]],
            '"ends with break\n"\n': [["ends with break\n"]],
            '""\n': [[""]],
            '5" pipe,6" pipe\n': [['5" pipe', '6" pipe']],
            '"a"b,c\n': [["ab", "c"]],
            ' "a",b\n': [[' "a"', "b"]],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(values(text), expected)

    def test_reports_the_line_where_each_record_starts(self):
        records = split('a\n"b\nb\nb"\nc\n')
        self.assertEqual([line for line, _, _ in records], [1, 2, 5])

    def test_mixed_line_endings_are_kept(self):
        self.assertEqual([ending for _, _, ending in split("a\r\nb\nc\rd")],
                         ["\r\n", "\n", "\r", ""])

    def test_unclosed_quote_names_the_line_it_opened_on(self):
        with self.assertRaisesRegex(InputError, "^line 3: unclosed quote$"):
            split('a,b\n1,2\n3,"x\n4,5\n6,7\n')
        # The record starts on line 2, but the quote opens on line 3.
        with self.assertRaisesRegex(InputError, "^line 3: unclosed quote$"):
            split('a,b\n"1\n1","x\n4,5\n')

    def test_record_size_is_capped(self):
        with mock.patch.object(reader, "MAX_RECORD_CHARS", 20):
            self.assertEqual(len(split("a" * 19 + "\n")), 1)
            with self.assertRaisesRegex(InputError, "^line 2: record is too long"):
                split("a\n" + "b" * 30)
            with self.assertRaisesRegex(InputError, "^line 1: unclosed quote"):
                split('"' + "b\n" * 30)

    def test_agrees_with_the_csv_module_on_random_text(self):
        """The csv module is an independent check on values and record breaks."""
        rng = random.Random(1729)
        compared = 0
        for _ in range(20000):
            text = "".join(rng.choice('ab"",,\n\r ') for _ in range(rng.randrange(1, 25)))
            lines = list(io.StringIO(text, newline=""))
            try:
                records = split(text)
            except InputError:
                # We reject only unclosed quotes, which strict csv rejects too.
                with self.assertRaises(csv.Error, msg=repr(text)):
                    list(csv.reader(lines, strict=True))
                continue
            compared += 1
            self.assertEqual("".join(",".join(f) + end for _, f, end in records), text)
            ours = [[unquote(raw) for raw in f] if f != [""] else [] for _, f, _ in records]
            self.assertEqual(ours, list(csv.reader(lines)), repr(text))
        self.assertGreater(compared, 10000)

    def test_quote_like_keeps_the_style_and_the_value(self):
        self.assertEqual(quote_like("x", "SEPT2", ","), "SEPT2")
        self.assertEqual(quote_like('"x"', "SEPT2", ","), '"SEPT2"')
        for value in ("a,b", 'a"b', "a\nb", "a\rb", '"', ""):
            with self.subTest(value=value):
                self.assertEqual(values(quote_like("x", value, ",") + ",end")[0][0], value)


class EncodingTests(TempFolderTestCase):
    def open(self, content, **options):
        return open_table(self.write(content), **options)

    def first_value(self, table):
        return unquote(next(r for r in table.records() if r.row == 1).fields[0])

    def test_detected_encodings(self):
        text = "name,n\ncafé,1\n"
        cases = {
            "utf-8": text.encode("utf-8"),
            "utf-8 with BOM": text.encode("utf-8-sig"),
            "utf-16-le with BOM": b"\xff\xfe" + text.encode("utf-16-le"),
            "utf-16-be with BOM": b"\xfe\xff" + text.encode("utf-16-be"),
            "cp1252": text.encode("cp1252"),
        }
        for name, content in cases.items():
            with self.subTest(name):
                table = self.open(content)
                self.assertEqual(table.encoding.name, name)
                self.assertEqual(table.columns, ["name", "n"])  # no BOM in the header
                self.assertEqual(self.first_value(table), "café")
                self.assertEqual(table.encoding.warning is not None, name == "cp1252")

    def test_character_across_a_chunk_boundary(self):
        for shift in range(4):
            with self.subTest(shift=shift):
                content = "h\n" + "a" * (reader.CHUNK_BYTES - 2 - shift) + "🎉\n"
                self.assertEqual(self.open(content).encoding.codec, "utf-8")

    def test_invalid_byte_late_in_the_file_is_noticed(self):
        table = self.open(b"h\n" + b"a\n" * reader.CHUNK_BYTES + b"caf\xe9\n")
        self.assertEqual(table.encoding.codec, "cp1252")

    def test_one_broken_byte_does_not_turn_utf8_into_mojibake(self):
        table = self.open("h\ncafé\nnaïve\n".encode() + b"bad \xff\n")
        self.assertEqual(table.encoding.codec, "utf-8")
        self.assertEqual(self.first_value(table), "café")
        self.assertIn("1 bytes are not valid UTF-8", table.encoding.warning)

    def test_can_encode(self):
        self.assertFalse(self.open(b"h\ncaf\xe9\n").can_encode("日本"))
        self.assertTrue(self.open("h\ncafé\n").can_encode("日本"))


class DialectTests(TempFolderTestCase):
    def delimiter(self, text):
        return open_table(self.write(text)).delimiter

    def test_detected_delimiters(self):
        cases = {
            "comma": ("a,b\n1,2\n", ","),
            "semicolon with decimal commas": ("a;b\n1,5;2,5\n3,5;4,5\n", ";"),
            "tab": ("a\tb\n1\t2\n", "\t"),
            "pipe": ("a|b\n1|2\n", "|"),
            "single column": ("name\nbob\namy\n", ","),
            "commas in some text": ("note\nhello, you\nbye\nok\n", ","),
            "tabs with commas in the text": ("a\tb\tc\nx, y\t1\t2\nz, w\t3\t4\n", "\t"),
            "a tie": ("a,b;c\nd,e;f\n", ","),
            "quoted commas": ('a;b\n"x,y,z";1\n"x,y,z";2\n', ";"),
        }
        for name, (text, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.delimiter(text), expected)

    def test_sample_ending_inside_a_record(self):
        self.assertEqual(self.delimiter("a;b\n" + "1;2\n" * reader.SAMPLE_CHARS), ";")
        self.assertEqual(self.delimiter('a;b\n1;"' + "x," * reader.SAMPLE_CHARS + '"\n'), ";")

    def test_header_detection(self):
        cases = {
            "symbol,zip\nTP53,02134\n": True,
            "02134,Boston\n10001,New York\n": False,
            "Boston,2-Sep\nParis,3-Sep\n": False,
            "Sep-2,x\na,b\n": False,
            "2.00E+05,x\na,b\n": False,
            "2024-03-01,x\na,b\n": False,
            "col-1,col-2\n1,2\n": True,
            "2e,q1 2024\n1,2\n": True,
            # A header with a gene name that Excel turned into a date
            "sample,TP53,2-Sep\ns1,1,2\ns2,3,4\n": True,
            # Numbers as column names above text: not enough to tell; use --header
            "name,2019,2020\nx,a,b\n": False,
            # Text above text tells nothing, so the old rule decides
            "Boston,Paris\nLagos,Lima\n": True,
            "Boston,2-Sep\nParis,3-Sep\nLima,4-Sep\n": False,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(open_table(self.write(text)).has_header, expected)

    def test_options_override_detection(self):
        path = self.write("a,b;c\nd,e;f\n")
        table = open_table(path, delimiter=";", header=False)
        self.assertEqual((table.delimiter, table.columns), (";", ["col_1", "col_2"]))
        self.assertEqual([r.row for r in table.records()], [1, 2])

    def test_column_names(self):
        cases = {
            "a,a,a": ["a", "a#2", "a#3"],
            "a,a,a#2": ["a", "a#3", "a#2"],
            "a, ,c": ["a", "col_2", "c"],
            '"a b","x,y"': ["a b", "x,y"],
            "🎉,名前": ["🎉", "名前"],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(open_table(self.write(text + "\nx\n")).columns, expected)


class SepLineTests(TempFolderTestCase):
    """Excel's "sep=;" first line names the delimiter and is not data."""

    def test_sep_line(self):
        for content, delimiter in (("sep=;\r\nname;n\r\nbob;1\r\n", ";"),
                                   ("sep=,\nname,n\nbob,1\n", ","),
                                   ("sep=\t\nname\tn\nbob\t1\n", "\t"),
                                   ("\ufeffsep=|\nname|n\nbob|1\n", "|")):
            with self.subTest(content):
                table = open_table(self.write(content))
                self.assertEqual(table.delimiter, delimiter)
                self.assertTrue(table.has_header)
                self.assertEqual(table.columns, ["name", "n"])
                rows = [r.row for r in table.records()]
                self.assertEqual(rows, [None, 0, 1])

    def test_given_delimiter_wins(self):
        table = open_table(self.write("sep=;\na,b\n1,2\n"), delimiter=",")
        self.assertFalse(table.sep_line)
        self.assertEqual(table.columns, ["sep=;"])

    def test_only_a_whole_first_line_counts(self):
        for content in ("sep=;x\na;b\n", "name\nsep=;\n", "sep=\na,b\n"):
            with self.subTest(content):
                self.assertFalse(open_table(self.write(content)).sep_line)


class RowTests(TempFolderTestCase):
    def test_header_and_blank_lines_are_not_counted_as_rows(self):
        table = open_table(self.write("\nh,i\n\na,b\n\nc,d\n"))
        self.assertEqual([r.row for r in table.records()], [None, 0, None, 1, None, 2])

    def test_ragged_rows_are_described(self):
        table = open_table(self.write("a,b\nx,y\nx\nx,y,z\n"))
        ragged = RaggedRows(table.width)
        for record in table.records():
            ragged.see(record)
        self.assertEqual(ragged.warning(),
                         "2 rows do not have 2 fields: row 2 has 1, row 3 has 3")
        self.assertEqual(table.column_name(2), "col_3")

    def test_ragged_examples_are_limited(self):
        ragged = RaggedRows(2)
        for row in range(1, 100):
            ragged.see(reader.Record(row, row, ["x"], "\n"))
        self.assertTrue(ragged.warning().startswith("99 rows"))
        self.assertTrue(ragged.warning().endswith("row 5 has 1, ..."))


if __name__ == "__main__":
    unittest.main()
